from datetime import datetime
from pydantic import BaseModel


class AccountOut(BaseModel):
    id: int
    platform: str
    username: str
    display_name: str | None
    channel_id: str | None
    is_active: bool

    class Config:
        from_attributes = True


class MetricsLatestItem(BaseModel):
    account_id: int
    platform: str
    display_name: str | None
    username: str
    captured_at: datetime | None
    followers: int | None
    views_total: int | None
    likes_total: int | None
    posts_count: int | None
    avg_views_last_10: float | None


class MetricsDeltaItem(BaseModel):
    account_id: int
    platform: str
    display_name: str | None
    period_days: int
    period_start: datetime | None
    period_end: datetime | None
    followers_start: int | None
    followers_end: int | None
    followers_delta: int | None
    followers_delta_pct: float | None
    views_start: int | None
    views_end: int | None
    views_delta: int | None
    snapshot_count: int


class CollectorStatusItem(BaseModel):
    account_id: int
    platform: str
    display_name: str | None
    last_success_at: datetime | None
    last_error: str | None
    is_healthy: bool


class VideoItem(BaseModel):
    video_id: str
    title: str
    published_at: str
    views: int
    likes: int
    comments: int
    comment_list: list[dict] = []


class SnapshotHistoryItem(BaseModel):
    captured_at: datetime
    followers: int | None
    views_total: int | None
    likes_total: int | None
    posts_count: int | None


class CommentFeedItem(BaseModel):
    id: int
    account_id: int
    platform: str
    display_name: str | None
    video_id: str | None
    video_title: str | None
    author: str
    text: str
    likes: int
    published_at: datetime
    collected_at: datetime
