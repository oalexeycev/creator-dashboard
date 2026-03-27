import json
import logging
from datetime import datetime, timezone

from googleapiclient.discovery import build
from sqlalchemy.orm import Session

from collector.base import BaseCollector
from config import settings
from db.models import Account, MetricsSnapshot, Comment

logger = logging.getLogger(__name__)


class YouTubeCollector(BaseCollector):
    def __init__(self, account: Account, db: Session):
        super().__init__(account, db)
        self.youtube = build(
            "youtube", "v3",
            developerKey=settings.youtube_api_key,
        )

    def _get_recent_videos(self, max_results: int = 10) -> list[dict]:
        """Fetch stats for the last N videos using the uploads playlist."""
        uploads_playlist_id = "UU" + self.account.channel_id[2:]

        playlist_resp = self.youtube.playlistItems().list(
            part="contentDetails",
            playlistId=uploads_playlist_id,
            maxResults=max_results,
        ).execute()

        video_ids = [
            item["contentDetails"]["videoId"]
            for item in playlist_resp.get("items", [])
        ]

        if not video_ids:
            return []

        videos_resp = self.youtube.videos().list(
            part="snippet,statistics",
            id=",".join(video_ids),
        ).execute()

        videos = []
        for item in videos_resp.get("items", []):
            stats = item["statistics"]
            comment_count = int(stats.get("commentCount", 0))

            comments = []
            if comment_count > 0:
                comments = self._get_comments(item["id"], item["snippet"]["title"], max_results=20)

            videos.append({
                "video_id": item["id"],
                "title": item["snippet"]["title"],
                "published_at": item["snippet"]["publishedAt"],
                "views": int(stats.get("viewCount", 0)),
                "likes": int(stats.get("likeCount", 0)),
                "comments": comment_count,
                "comment_list": comments,
            })

        return videos

    def _get_comments(self, video_id: str, video_title: str, max_results: int = 20) -> list[dict]:
        """Fetch top-level comments for a video and save new ones to DB."""
        try:
            resp = self.youtube.commentThreads().list(
                part="snippet",
                videoId=video_id,
                maxResults=max_results,
                order="time",
                textFormat="plainText",
            ).execute()
        except Exception as e:
            logger.warning("Cannot fetch comments for %s: %s", video_id, e)
            return []

        comments = []
        new_count = 0
        for item in resp.get("items", []):
            comment_id = item["snippet"]["topLevelComment"]["id"]
            snippet = item["snippet"]["topLevelComment"]["snippet"]

            published_str = snippet.get("publishedAt", "")
            try:
                published_dt = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                published_dt = datetime.now(timezone.utc)

            existing = self.db.query(Comment).filter(
                Comment.platform_comment_id == comment_id
            ).first()

            if not existing:
                db_comment = Comment(
                    account_id=self.account.id,
                    platform_comment_id=comment_id,
                    video_id=video_id,
                    video_title=video_title,
                    author=snippet.get("authorDisplayName", ""),
                    text=snippet.get("textDisplay", ""),
                    likes=snippet.get("likeCount", 0),
                    published_at=published_dt,
                )
                self.db.add(db_comment)
                new_count += 1

            comments.append({
                "author": snippet.get("authorDisplayName", ""),
                "text": snippet.get("textDisplay", ""),
                "likes": snippet.get("likeCount", 0),
                "published_at": published_str,
            })

        if new_count:
            self.db.flush()
            logger.info("Saved %d new comments for video %s", new_count, video_id)

        return comments

    def fetch_metrics(self) -> MetricsSnapshot:
        channel_resp = self.youtube.channels().list(
            part="snippet,statistics",
            id=self.account.channel_id,
        ).execute()

        if not channel_resp.get("items"):
            raise ValueError(
                f"No channel found for id={self.account.channel_id}"
            )

        stats = channel_resp["items"][0]["statistics"]
        snippet = channel_resp["items"][0]["snippet"]

        if not self.account.display_name:
            self.account.display_name = snippet.get("title", self.account.username)

        videos = self._get_recent_videos(10)

        avg_views = None
        likes_total = None
        if videos:
            avg_views = sum(v["views"] for v in videos) / len(videos)
            likes_total = sum(v["likes"] for v in videos)

        raw_data = {
            "channel": channel_resp,
            "recent_videos": videos,
        }

        return MetricsSnapshot(
            account_id=self.account.id,
            captured_at=datetime.now(timezone.utc),
            followers=int(stats.get("subscriberCount", 0)),
            views_total=int(stats.get("viewCount", 0)),
            posts_count=int(stats.get("videoCount", 0)),
            avg_views_last_10=avg_views,
            likes_total=likes_total,
            raw_json=json.dumps(raw_data, ensure_ascii=False),
        )

    @staticmethod
    def resolve_channel_id(username: str) -> str:
        """Resolve @handle or username → channel_id (UCxxxxxxx)."""
        yt = build("youtube", "v3", developerKey=settings.youtube_api_key)

        handle = username.lstrip("@")

        response = yt.channels().list(
            part="id",
            forHandle=f"@{handle}",
        ).execute()

        if response.get("items"):
            return response["items"][0]["id"]

        response = yt.channels().list(
            part="id",
            forUsername=handle,
        ).execute()

        if response.get("items"):
            return response["items"][0]["id"]

        raise ValueError(
            f"Cannot resolve channel_id for '{username}'. "
            "Try passing a channel_id (UCxxxxxxx) directly."
        )
