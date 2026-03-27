from datetime import datetime, timezone, timedelta

from sqlalchemy.orm import Session
from sqlalchemy import desc

from db.models import Account, MetricsSnapshot, CollectorRun


def create_account(db: Session, platform: str, username: str,
                   display_name: str | None = None,
                   channel_id: str | None = None) -> Account:
    account = Account(
        platform=platform,
        username=username,
        display_name=display_name,
        channel_id=channel_id,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def get_active_accounts(db: Session) -> list[Account]:
    return db.query(Account).filter(Account.is_active == True).all()


def get_account(db: Session, account_id: int) -> Account | None:
    return db.query(Account).filter(Account.id == account_id).first()


def get_account_by_platform(db: Session, platform: str, username: str) -> Account | None:
    return db.query(Account).filter(
        Account.platform == platform,
        Account.username == username,
    ).first()


def save_snapshot(db: Session, snapshot: MetricsSnapshot) -> MetricsSnapshot:
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def get_latest_snapshot(db: Session, account_id: int) -> MetricsSnapshot | None:
    return (
        db.query(MetricsSnapshot)
        .filter(MetricsSnapshot.account_id == account_id)
        .order_by(desc(MetricsSnapshot.captured_at))
        .first()
    )


def get_snapshot_at(db: Session, account_id: int, at: datetime) -> MetricsSnapshot | None:
    """Closest snapshot at or before `at`."""
    return (
        db.query(MetricsSnapshot)
        .filter(
            MetricsSnapshot.account_id == account_id,
            MetricsSnapshot.captured_at <= at,
        )
        .order_by(desc(MetricsSnapshot.captured_at))
        .first()
    )


def save_run(db: Session, run: CollectorRun) -> CollectorRun:
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
