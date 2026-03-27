import json
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc

from db.database import get_db
from db.models import Account, MetricsSnapshot, CollectorRun, Comment
from db import crud
from api.schemas import (
    AccountOut, MetricsLatestItem, MetricsDeltaItem,
    CollectorStatusItem, VideoItem, SnapshotHistoryItem,
    CommentFeedItem,
)

router = APIRouter(prefix="/api/v1", tags=["metrics"])


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    return db.query(Account).all()


@router.get("/metrics/latest", response_model=list[MetricsLatestItem])
def metrics_latest(db: Session = Depends(get_db)):
    accounts = crud.get_active_accounts(db)
    result = []
    for acc in accounts:
        snap = crud.get_latest_snapshot(db, acc.id)
        result.append(MetricsLatestItem(
            account_id=acc.id,
            platform=acc.platform,
            display_name=acc.display_name,
            username=acc.username,
            captured_at=snap.captured_at if snap else None,
            followers=snap.followers if snap else None,
            views_total=snap.views_total if snap else None,
            likes_total=snap.likes_total if snap else None,
            posts_count=snap.posts_count if snap else None,
            avg_views_last_10=snap.avg_views_last_10 if snap else None,
        ))
    return result


@router.get("/metrics/delta", response_model=list[MetricsDeltaItem])
def metrics_delta_all(
    days: int = Query(30, ge=1, le=365),
    date_from: str | None = Query(None, description="Start date YYYY-MM-DD"),
    date_to: str | None = Query(None, description="End date YYYY-MM-DD"),
    db: Session = Depends(get_db),
):
    period = _resolve_period(days, date_from, date_to)
    accounts = crud.get_active_accounts(db)
    return [_build_delta(acc, period, db) for acc in accounts]


@router.get("/metrics/{account_id}/delta", response_model=MetricsDeltaItem)
def metrics_delta_one(
    account_id: int,
    days: int = Query(30, ge=1, le=365),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: Session = Depends(get_db),
):
    acc = crud.get_account(db, account_id)
    if not acc:
        raise HTTPException(404, "Account not found")
    period = _resolve_period(days, date_from, date_to)
    return _build_delta(acc, period, db)


@router.get("/metrics/{account_id}/history", response_model=list[SnapshotHistoryItem])
def metrics_history(
    account_id: int,
    days: int = Query(90, ge=1, le=365),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: Session = Depends(get_db),
):
    period = _resolve_period(days, date_from, date_to)
    query = db.query(MetricsSnapshot).filter(
        MetricsSnapshot.account_id == account_id,
        MetricsSnapshot.captured_at >= period["start"],
        MetricsSnapshot.captured_at <= period["end"],
    ).order_by(MetricsSnapshot.captured_at)
    return [SnapshotHistoryItem(
        captured_at=s.captured_at,
        followers=s.followers,
        views_total=s.views_total,
        likes_total=s.likes_total,
        posts_count=s.posts_count,
    ) for s in query.all()]


@router.get("/metrics/{account_id}/videos", response_model=list[VideoItem])
def metrics_videos(account_id: int, db: Session = Depends(get_db)):
    snap = crud.get_latest_snapshot(db, account_id)
    if not snap or not snap.raw_json:
        return []
    raw = json.loads(snap.raw_json)

    videos = raw.get("recent_videos", [])
    if videos:
        return [VideoItem(**v) for v in videos]

    posts = raw.get("recent_posts", [])
    if posts:
        return [VideoItem(
            video_id=p.get("media_id", ""),
            title=p.get("caption", "")[:80] or "Пост",
            published_at=p.get("published_at", ""),
            views=p.get("views", 0),
            likes=p.get("likes", 0),
            comments=p.get("comments_count", 0),
            comment_list=p.get("comment_list", []),
        ) for p in posts]

    return []


@router.get("/metrics/status", response_model=list[CollectorStatusItem])
def metrics_status(db: Session = Depends(get_db)):
    accounts = crud.get_active_accounts(db)
    result = []
    for acc in accounts:
        last_run = (
            db.query(CollectorRun)
            .filter(CollectorRun.account_id == acc.id)
            .order_by(desc(CollectorRun.started_at))
            .first()
        )
        last_success = (
            db.query(CollectorRun)
            .filter(CollectorRun.account_id == acc.id, CollectorRun.success == True)
            .order_by(desc(CollectorRun.started_at))
            .first()
        )
        result.append(CollectorStatusItem(
            account_id=acc.id,
            platform=acc.platform,
            display_name=acc.display_name,
            last_success_at=last_success.finished_at if last_success else None,
            last_error=last_run.error_message if last_run and not last_run.success else None,
            is_healthy=last_run.success if last_run else False,
        ))
    return result


@router.get("/feed/comments", response_model=list[CommentFeedItem])
def feed_comments(
    limit: int = Query(50, ge=1, le=200),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Comment, Account)
        .join(Account, Comment.account_id == Account.id)
    )
    if date_from:
        query = query.filter(Comment.published_at >= _parse_date(date_from))
    if date_to:
        query = query.filter(Comment.published_at <= _parse_date(date_to, end_of_day=True))
    rows = query.order_by(desc(Comment.published_at)).limit(limit).all()
    return [
        CommentFeedItem(
            id=c.id,
            account_id=c.account_id,
            platform=a.platform,
            display_name=a.display_name,
            video_id=c.video_id,
            video_title=c.video_title,
            author=c.author,
            text=c.text,
            likes=c.likes,
            published_at=c.published_at,
            collected_at=c.collected_at,
        )
        for c, a in rows
    ]


@router.post("/metrics/collect")
def trigger_collect(db: Session = Depends(get_db)):
    accounts = crud.get_active_accounts(db)
    results = []
    for acc in accounts:
        try:
            collector = _get_collector(acc, db)
            snap = collector.collect()
            results.append({"account_id": acc.id, "status": "ok", "followers": snap.followers})
        except Exception as e:
            results.append({"account_id": acc.id, "status": "error", "error": str(e)})
    return results


def _parse_date(s: str, end_of_day: bool = False) -> datetime:
    try:
        dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(400, f"Invalid date format: '{s}', expected YYYY-MM-DD")
    if end_of_day:
        dt = dt.replace(hour=23, minute=59, second=59)
    return dt


def _resolve_period(days: int, date_from: str | None, date_to: str | None) -> dict:
    """Return {'start': datetime, 'end': datetime, 'days': int}."""
    if date_from and date_to:
        start = _parse_date(date_from)
        end = _parse_date(date_to, end_of_day=True)
        return {"start": start, "end": end, "days": (end - start).days}
    if date_from:
        start = _parse_date(date_from)
        end = datetime.now(timezone.utc)
        return {"start": start, "end": end, "days": (end - start).days}
    if date_to:
        end = _parse_date(date_to, end_of_day=True)
        start = end - timedelta(days=days)
        return {"start": start, "end": end, "days": days}
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    return {"start": start, "end": end, "days": days}


def _build_delta(acc: Account, period: dict, db: Session) -> MetricsDeltaItem:
    start = period["start"]
    end = period["end"]
    days = period["days"]

    snap_end = crud.get_snapshot_at(db, acc.id, end)
    snap_start = crud.get_snapshot_at(db, acc.id, start)

    snap_count = (
        db.query(MetricsSnapshot)
        .filter(MetricsSnapshot.account_id == acc.id, MetricsSnapshot.captured_at >= start)
        .count()
    )

    f_start = snap_start.followers if snap_start else None
    f_end = snap_end.followers if snap_end else None
    f_delta = (f_end - f_start) if (f_start is not None and f_end is not None) else None
    f_pct = round(f_delta / f_start * 100, 1) if (f_delta is not None and f_start) else None

    v_start = snap_start.views_total if snap_start else None
    v_end = snap_end.views_total if snap_end else None
    v_delta = (v_end - v_start) if (v_start is not None and v_end is not None) else None

    return MetricsDeltaItem(
        account_id=acc.id,
        platform=acc.platform,
        display_name=acc.display_name,
        period_days=days,
        period_start=snap_start.captured_at if snap_start else None,
        period_end=snap_end.captured_at if snap_end else None,
        followers_start=f_start,
        followers_end=f_end,
        followers_delta=f_delta,
        followers_delta_pct=f_pct,
        views_start=v_start,
        views_end=v_end,
        views_delta=v_delta,
        snapshot_count=snap_count,
    )


def _get_collector(account, db):
    if account.platform == "youtube":
        from collector.youtube import YouTubeCollector
        return YouTubeCollector(account, db)
    if account.platform == "instagram":
        from collector.instagram import InstagramCollector
        return InstagramCollector(account, db)
    raise ValueError(f"Unknown platform: {account.platform}")
