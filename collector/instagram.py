import json
import logging
from datetime import datetime, timezone

from instagrapi import Client
from sqlalchemy.orm import Session

from collector.base import BaseCollector
from config import settings
from db.models import Account, MetricsSnapshot, Comment

logger = logging.getLogger(__name__)


def _get_instagram_client() -> Client:
    cl = Client()
    cl.login_by_sessionid(settings.instagram_session_id)
    return cl


class InstagramCollector(BaseCollector):
    def __init__(self, account: Account, db: Session):
        super().__init__(account, db)
        self.cl = _get_instagram_client()

    def _get_recent_media(self, max_count: int = 10) -> list[dict]:
        """Fetch recent posts with stats and comments."""
        user_id = self.cl.user_id_from_username(self.account.username)
        medias = self.cl.user_medias(user_id, amount=max_count)

        posts = []
        for m in medias:
            comments = []
            try:
                raw_comments = self.cl.media_comments(m.pk, amount=20)
                for c in raw_comments:
                    comment_id = f"ig_{c.pk}"
                    comments.append({
                        "comment_id": comment_id,
                        "author": c.user.username,
                        "text": c.text,
                        "likes": c.like_count or 0,
                        "published_at": c.created_at_utc.isoformat() if c.created_at_utc else "",
                    })

                    existing = self.db.query(Comment).filter(
                        Comment.platform_comment_id == comment_id
                    ).first()

                    if not existing:
                        published_dt = c.created_at_utc if c.created_at_utc else datetime.now(timezone.utc)
                        if published_dt.tzinfo is None:
                            published_dt = published_dt.replace(tzinfo=timezone.utc)

                        db_comment = Comment(
                            account_id=self.account.id,
                            platform_comment_id=comment_id,
                            video_id=str(m.pk),
                            video_title=m.caption_text[:100] if m.caption_text else "",
                            author=c.user.username,
                            text=c.text,
                            likes=c.like_count or 0,
                            published_at=published_dt,
                        )
                        self.db.add(db_comment)

            except Exception as e:
                logger.warning("Cannot fetch comments for media %s: %s", m.pk, e)

            posts.append({
                "media_id": str(m.pk),
                "media_type": str(m.media_type),
                "caption": m.caption_text[:200] if m.caption_text else "",
                "published_at": m.taken_at.isoformat() if m.taken_at else "",
                "likes": m.like_count or 0,
                "comments_count": m.comment_count or 0,
                "views": m.view_count or 0,
                "comment_list": comments,
            })

        self.db.flush()
        return posts

    def fetch_metrics(self) -> MetricsSnapshot:
        user_info = self.cl.user_info_by_username(self.account.username)

        if not self.account.display_name:
            self.account.display_name = user_info.full_name or self.account.username

        posts = self._get_recent_media(10)

        likes_total = sum(p["likes"] for p in posts) if posts else None
        views_total = sum(p["views"] for p in posts) if posts else None
        avg_views = None
        posts_with_views = [p for p in posts if p["views"] > 0]
        if posts_with_views:
            avg_views = sum(p["views"] for p in posts_with_views) / len(posts_with_views)

        raw_data = {
            "user_info": {
                "username": user_info.username,
                "full_name": user_info.full_name,
                "biography": user_info.biography,
                "follower_count": user_info.follower_count,
                "following_count": user_info.following_count,
                "media_count": user_info.media_count,
            },
            "recent_posts": posts,
        }

        return MetricsSnapshot(
            account_id=self.account.id,
            captured_at=datetime.now(timezone.utc),
            followers=user_info.follower_count,
            views_total=views_total,
            likes_total=likes_total,
            posts_count=user_info.media_count,
            avg_views_last_10=avg_views,
            raw_json=json.dumps(raw_data, ensure_ascii=False, default=str),
        )
