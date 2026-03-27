from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, Text, Boolean, DateTime, Float, ForeignKey, UniqueConstraint, Index,
)
from sqlalchemy.orm import relationship

from db.database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(Text, nullable=False)
    username = Column(Text, nullable=False)
    channel_id = Column(Text, nullable=True)
    display_name = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    snapshots = relationship("MetricsSnapshot", back_populates="account", lazy="dynamic")
    runs = relationship("CollectorRun", back_populates="account", lazy="dynamic")
    comments = relationship("Comment", back_populates="account", lazy="dynamic")

    __table_args__ = (
        UniqueConstraint("platform", "username", name="uq_platform_username"),
        Index("ix_is_active", "is_active"),
    )

    def __repr__(self):
        return f"<Account {self.platform}:{self.username}>"


class MetricsSnapshot(Base):
    __tablename__ = "metrics_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    captured_at = Column(DateTime, nullable=False, default=_utcnow)
    followers = Column(Integer, nullable=True)
    views_total = Column(Integer, nullable=True)
    likes_total = Column(Integer, nullable=True)
    posts_count = Column(Integer, nullable=True)
    avg_views_last_10 = Column(Float, nullable=True)
    raw_json = Column(Text, nullable=True)

    account = relationship("Account", back_populates="snapshots")

    __table_args__ = (
        Index("ix_account_captured", "account_id", "captured_at"),
    )

    def __repr__(self):
        return f"<Snapshot account={self.account_id} at={self.captured_at}>"


class CollectorRun(Base):
    __tablename__ = "collector_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    started_at = Column(DateTime, nullable=False, default=_utcnow)
    finished_at = Column(DateTime, nullable=True)
    success = Column(Boolean, nullable=False, default=False)
    error_message = Column(Text, nullable=True)

    account = relationship("Account", back_populates="runs")

    def __repr__(self):
        return f"<Run account={self.account_id} success={self.success}>"


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    platform_comment_id = Column(Text, nullable=False)
    video_id = Column(Text, nullable=True)
    video_title = Column(Text, nullable=True)
    author = Column(Text, nullable=False)
    text = Column(Text, nullable=False)
    likes = Column(Integer, default=0)
    published_at = Column(DateTime, nullable=False)
    collected_at = Column(DateTime, default=_utcnow, nullable=False)

    account = relationship("Account", back_populates="comments")

    __table_args__ = (
        UniqueConstraint("platform_comment_id", name="uq_comment_id"),
        Index("ix_comment_published", "published_at"),
        Index("ix_comment_account", "account_id"),
    )
