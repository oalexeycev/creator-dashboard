"""
Import historical YouTube Analytics data into the dashboard DB.

Usage:
    python import_history.py

First run will open a browser window for Google OAuth2 authorization.
Subsequent runs reuse the saved token.
"""

import json
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

from db.database import SessionLocal
from db.models import MetricsSnapshot
from db import crud

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.readonly",
]
CLIENT_SECRET = Path("client_secret.json")
TOKEN_FILE = Path("youtube_oauth_token.json")


def get_credentials() -> Credentials:
    creds = None

    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json())
        return creds

    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
        creds = flow.run_local_server(port=9555, open_browser=True)
        TOKEN_FILE.write_text(creds.to_json())

    return creds


def fetch_daily_analytics(creds: Credentials, start_date: str, end_date: str) -> list[dict]:
    """Fetch daily channel stats from YouTube Analytics API."""
    analytics = build("youtubeAnalytics", "v2", credentials=creds)

    response = analytics.reports().query(
        ids="channel==MINE",
        startDate=start_date,
        endDate=end_date,
        metrics="views,estimatedMinutesWatched,averageViewDuration,likes,subscribersGained,subscribersLost",
        dimensions="day",
        sort="day",
    ).execute()

    headers = [col["name"] for col in response.get("columnHeaders", [])]
    rows = response.get("rows", [])

    result = []
    for row in rows:
        data = dict(zip(headers, row))
        result.append(data)

    return result


def fetch_cumulative_subscribers(creds: Credentials) -> int | None:
    """Get current subscriber count via Data API."""
    yt = build("youtube", "v3", credentials=creds)
    resp = yt.channels().list(part="statistics", mine=True).execute()
    if resp.get("items"):
        return int(resp["items"][0]["statistics"].get("subscriberCount", 0))
    return None


def import_history():
    db = SessionLocal()

    accounts = crud.get_active_accounts(db)
    yt_accounts = [a for a in accounts if a.platform == "youtube"]

    if not yt_accounts:
        print("  Нет YouTube-аккаунтов. Сначала добавь: python cli.py add youtube <username>")
        db.close()
        return

    account = yt_accounts[0]
    print(f"  Канал: {account.display_name or account.username} (id={account.id})")

    print("  Авторизация в Google...")
    creds = get_credentials()
    print("  Авторизация успешна!")

    current_subs = fetch_cumulative_subscribers(creds)
    print(f"  Текущие подписчики: {current_subs}")

    start_date = "2026-03-01"
    end_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    print(f"  Загружаю аналитику с {start_date} по {end_date}...")
    daily_data = fetch_daily_analytics(creds, start_date, end_date)

    if not daily_data:
        print("  Нет данных за этот период.")
        db.close()
        return

    print(f"  Получено {len(daily_data)} дней данных")

    subs_now = current_subs or 0

    # Reconstruct cumulative subscribers day-by-day (backwards from current)
    daily_data_reversed = list(reversed(daily_data))
    running_subs = subs_now
    for day in daily_data_reversed:
        gained = day.get("subscribersGained", 0)
        lost = day.get("subscribersLost", 0)
        day["_cumulative_subs"] = running_subs
        running_subs = running_subs - gained + lost

    # Reconstruct cumulative views (sum daily views forward)
    running_views = 0
    for day in daily_data:
        running_views += day.get("views", 0)
        day["_cumulative_views"] = running_views

    # Reconstruct cumulative likes
    running_likes = 0
    for day in daily_data:
        running_likes += day.get("likes", 0)
        day["_cumulative_likes"] = running_likes

    # Filter to only days with activity
    active_days = [d for d in daily_data if d.get("views", 0) > 0 or d.get("subscribersGained", 0) > 0]

    new_count = 0
    skipped = 0

    for day in daily_data:
        day_str = day["day"]
        day_dt = datetime.strptime(day_str, "%Y-%m-%d").replace(
            hour=12, minute=0, tzinfo=timezone.utc
        )

        existing = (
            db.query(MetricsSnapshot)
            .filter(
                MetricsSnapshot.account_id == account.id,
                MetricsSnapshot.captured_at >= day_dt.replace(hour=0),
                MetricsSnapshot.captured_at <= day_dt.replace(hour=23, minute=59, second=59),
            )
            .first()
        )

        if existing:
            skipped += 1
            continue

        snapshot = MetricsSnapshot(
            account_id=account.id,
            captured_at=day_dt,
            followers=day.get("_cumulative_subs"),
            views_total=day.get("_cumulative_views"),
            likes_total=day.get("_cumulative_likes"),
            raw_json=json.dumps(day, ensure_ascii=False),
        )
        db.add(snapshot)
        new_count += 1

    db.commit()
    db.close()

    print()
    print(f"  Импортировано: {new_count} снапшотов")
    if skipped:
        print(f"  Пропущено (уже были): {skipped}")
    print()

    print("  Данные по дням:")
    print(f"  {'Дата':<14} {'Подписчики':>12} {'Просм.(день)':>14} {'Просм.(всего)':>14} {'Лайки':>8} {'Новые подп.':>12}")
    print("  " + "—" * 80)
    for day in daily_data:
        subs_change = day.get("subscribersGained", 0) - day.get("subscribersLost", 0)
        print(
            f"  {day['day']:<14} "
            f"{day.get('_cumulative_subs', '—'):>12} "
            f"{day.get('views', 0):>14} "
            f"{day.get('_cumulative_views', 0):>14} "
            f"{day.get('likes', 0):>8} "
            f"{'+' + str(subs_change):>12}"
        )


if __name__ == "__main__":
    import_history()
