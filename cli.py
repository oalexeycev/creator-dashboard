"""
CLI для работы с метриками из терминала.

Использование:
    python cli.py add youtube <username>           — добавить YouTube-канал
    python cli.py add youtube <username> --channel-id UCxxxxxxx  — если handle не резолвится
    python cli.py collect [account_id]             — собрать метрики (все или один)
    python cli.py show                             — показать последние метрики
    python cli.py delta [days]                     — показать дельту (по умолчанию 30 дней)
    python cli.py accounts                         — список аккаунтов
    python cli.py videos [account_id]              — статистика по видео
"""

import argparse
import json
import logging
import sys
from datetime import datetime, timezone, timedelta

from db.database import SessionLocal, engine, Base
from db.models import Account, MetricsSnapshot
from db import crud

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def _format_number(n: int | None) -> str:
    if n is None:
        return "—"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _time_ago(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    delta = datetime.now(timezone.utc) - dt
    minutes = int(delta.total_seconds() / 60)
    if minutes < 60:
        return f"{minutes}м назад"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}ч назад"
    return f"{delta.days}д назад"


def cmd_add(args):
    db = SessionLocal()
    platform = args.platform.lower()

    existing = crud.get_account_by_platform(db, platform, args.username)
    if existing:
        print(f"  Аккаунт {platform}:{args.username} уже существует (id={existing.id})")
        db.close()
        return

    channel_id = None

    if platform == "youtube":
        if args.channel_id:
            channel_id = args.channel_id
        else:
            print(f"  Резолвлю channel_id для @{args.username} ...")
            from collector.youtube import YouTubeCollector
            try:
                channel_id = YouTubeCollector.resolve_channel_id(args.username)
                print(f"  channel_id: {channel_id}")
            except Exception as e:
                print(f"  Ошибка: {e}")
                db.close()
                return

    account = crud.create_account(
        db,
        platform=platform,
        username=args.username,
        display_name=args.display_name,
        channel_id=channel_id,
    )
    print(f"  Добавлен: [{account.id}] {account.platform}:{account.username}")
    db.close()


def cmd_collect(args):
    db = SessionLocal()

    if args.account_id:
        accounts = [crud.get_account(db, args.account_id)]
        if accounts[0] is None:
            print(f"  Аккаунт id={args.account_id} не найден")
            db.close()
            return
    else:
        accounts = crud.get_active_accounts(db)

    if not accounts:
        print("  Нет активных аккаунтов. Добавь через: python cli.py add youtube <username>")
        db.close()
        return

    for acc in accounts:
        try:
            collector = _get_collector(acc, db)
            snapshot = collector.collect()
            print(
                f"  {acc.platform}:{acc.username}  "
                f"followers={_format_number(snapshot.followers)}  "
                f"views={_format_number(snapshot.views_total)}  "
                f"likes={_format_number(snapshot.likes_total)}  "
                f"posts={snapshot.posts_count}  "
                f"avg_views={_format_number(int(snapshot.avg_views_last_10)) if snapshot.avg_views_last_10 else '—'}"
            )
        except Exception as e:
            print(f"  {acc.platform}:{acc.username}  ОШИБКА: {e}")

    db.close()


def cmd_show(args):
    db = SessionLocal()
    accounts = crud.get_active_accounts(db)

    if not accounts:
        print("  Нет аккаунтов.")
        db.close()
        return

    print()
    print(f"  {'Платформа':<12} {'Аккаунт':<25} {'Подписчики':>12} {'Просмотры':>12} {'Посты':>8} {'Обновлено'}")
    print("  " + "—" * 85)

    for acc in accounts:
        snap = crud.get_latest_snapshot(db, acc.id)
        if snap:
            print(
                f"  {acc.platform:<12} {acc.display_name or acc.username:<25} "
                f"{_format_number(snap.followers):>12} "
                f"{_format_number(snap.views_total):>12} "
                f"{snap.posts_count or '—':>8} "
                f"{_time_ago(snap.captured_at)}"
            )
        else:
            print(
                f"  {acc.platform:<12} {acc.display_name or acc.username:<25} "
                f"{'— нет данных —':>40}"
            )
    print()
    db.close()


def cmd_delta(args):
    db = SessionLocal()
    days = args.days
    accounts = crud.get_active_accounts(db)

    if not accounts:
        print("  Нет аккаунтов.")
        db.close()
        return

    now = datetime.now(timezone.utc)
    past = now - timedelta(days=days)

    print(f"\n  Дельта за {days} дней:")
    print(f"  {'Платформа':<12} {'Аккаунт':<25} {'Было':>10} {'Стало':>10} {'Дельта':>10} {'%':>8}")
    print("  " + "—" * 80)

    for acc in accounts:
        snap_now = crud.get_latest_snapshot(db, acc.id)
        snap_then = crud.get_snapshot_at(db, acc.id, past)

        if not snap_now:
            print(f"  {acc.platform:<12} {acc.display_name or acc.username:<25} {'нет данных':>10}")
            continue

        if not snap_then:
            print(
                f"  {acc.platform:<12} {acc.display_name or acc.username:<25} "
                f"{'—':>10} {_format_number(snap_now.followers):>10} {'н/д':>10} {'н/д':>8}"
            )
            continue

        f_start = snap_then.followers or 0
        f_end = snap_now.followers or 0
        delta = f_end - f_start
        pct = (delta / f_start * 100) if f_start > 0 else 0

        sign = "+" if delta >= 0 else ""
        color_start = "\033[32m" if delta >= 0 else "\033[31m"
        color_end = "\033[0m"

        print(
            f"  {acc.platform:<12} {acc.display_name or acc.username:<25} "
            f"{_format_number(f_start):>10} {_format_number(f_end):>10} "
            f"{color_start}{sign}{_format_number(delta):>9}{color_end} "
            f"{color_start}{sign}{pct:.1f}%{color_end}"
        )

    print()
    db.close()


def cmd_accounts(args):
    db = SessionLocal()
    accounts = db.query(Account).all()

    if not accounts:
        print("  Нет аккаунтов.")
        db.close()
        return

    print(f"\n  {'ID':<5} {'Платформа':<12} {'Username':<25} {'Имя':<25} {'Активен'}")
    print("  " + "—" * 70)
    for acc in accounts:
        status = "да" if acc.is_active else "нет"
        print(
            f"  {acc.id:<5} {acc.platform:<12} {acc.username:<25} "
            f"{acc.display_name or '—':<25} {status}"
        )
    print()
    db.close()


def cmd_videos(args):
    db = SessionLocal()

    if args.account_id:
        accounts = [crud.get_account(db, args.account_id)]
        if accounts[0] is None:
            print(f"  Аккаунт id={args.account_id} не найден")
            db.close()
            return
    else:
        accounts = crud.get_active_accounts(db)

    for acc in accounts:
        snap = crud.get_latest_snapshot(db, acc.id)
        if not snap or not snap.raw_json:
            print(f"\n  {acc.platform}:{acc.display_name or acc.username} — нет данных")
            continue

        raw = json.loads(snap.raw_json)
        videos = raw.get("recent_videos", [])

        if not videos:
            posts = raw.get("recent_posts", [])
            videos = [{
                "title": p.get("caption", "")[:45] or "Пост",
                "views": p.get("views", 0),
                "likes": p.get("likes", 0),
                "comments": p.get("comments_count", 0),
                "comment_list": p.get("comment_list", []),
            } for p in posts]

        if not videos:
            print(f"\n  {acc.platform}:{acc.display_name or acc.username} — нет данных по видео")
            continue

        print(f"\n  {acc.platform}:{acc.display_name or acc.username} — последние {len(videos)} видео")
        print(f"  {'#':<4} {'Название':<45} {'Просм.':>10} {'Лайки':>8} {'Комм.':>8}")
        print("  " + "—" * 78)

        total_views = 0
        total_likes = 0
        total_comments = 0

        for i, v in enumerate(videos, 1):
            title = v["title"][:42] + "..." if len(v["title"]) > 45 else v["title"]
            print(
                f"  {i:<4} {title:<45} "
                f"{_format_number(v['views']):>10} "
                f"{_format_number(v['likes']):>8} "
                f"{_format_number(v['comments']):>8}"
            )

            for c in v.get("comment_list", []):
                text = c["text"].replace("\n", " ")
                if len(text) > 70:
                    text = text[:67] + "..."
                author = c["author"][:20]
                like_str = f" [{c['likes']} ♥]" if c.get("likes") else ""
                print(f"       \033[90m@{author}{like_str}: {text}\033[0m")

            if v.get("comment_list"):
                print()

            total_views += v["views"]
            total_likes += v["likes"]
            total_comments += v["comments"]

        print("  " + "—" * 78)
        print(
            f"  {'':4} {'ИТОГО':<45} "
            f"{_format_number(total_views):>10} "
            f"{_format_number(total_likes):>8} "
            f"{_format_number(total_comments):>8}"
        )
        avg = total_views // len(videos) if videos else 0
        print(f"  {'':4} {'Среднее просмотров на видео':<45} {_format_number(avg):>10}")

    print()
    db.close()


def _get_collector(account: Account, db):
    if account.platform == "youtube":
        from collector.youtube import YouTubeCollector
        return YouTubeCollector(account, db)
    elif account.platform == "instagram":
        from collector.instagram import InstagramCollector
        return InstagramCollector(account, db)
    elif account.platform == "tiktok":
        raise NotImplementedError("TikTok коллектор будет добавлен позже")
    else:
        raise ValueError(f"Unknown platform: {account.platform}")


def main():
    parser = argparse.ArgumentParser(description="Creator Dashboard — CLI")
    sub = parser.add_subparsers(dest="command")

    # add
    p_add = sub.add_parser("add", help="Добавить аккаунт")
    p_add.add_argument("platform", choices=["youtube", "tiktok", "instagram"])
    p_add.add_argument("username")
    p_add.add_argument("--display-name", default=None)
    p_add.add_argument("--channel-id", default=None, help="YouTube channel_id (UCxxxxxxx)")
    p_add.set_defaults(func=cmd_add)

    # collect
    p_collect = sub.add_parser("collect", help="Собрать метрики")
    p_collect.add_argument("account_id", nargs="?", type=int, default=None)
    p_collect.set_defaults(func=cmd_collect)

    # show
    p_show = sub.add_parser("show", help="Показать последние метрики")
    p_show.set_defaults(func=cmd_show)

    # delta
    p_delta = sub.add_parser("delta", help="Показать дельту")
    p_delta.add_argument("days", nargs="?", type=int, default=30)
    p_delta.set_defaults(func=cmd_delta)

    # accounts
    p_accounts = sub.add_parser("accounts", help="Список аккаунтов")
    p_accounts.set_defaults(func=cmd_accounts)

    # videos
    p_videos = sub.add_parser("videos", help="Статистика по видео")
    p_videos.add_argument("account_id", nargs="?", type=int, default=None)
    p_videos.set_defaults(func=cmd_videos)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return

    args.func(args)


if __name__ == "__main__":
    main()
