import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from db.models import Account, MetricsSnapshot, CollectorRun

logger = logging.getLogger(__name__)


class BaseCollector(ABC):
    def __init__(self, account: Account, db: Session):
        self.account = account
        self.db = db

    @abstractmethod
    def fetch_metrics(self) -> MetricsSnapshot:
        """Platform-specific: build a MetricsSnapshot (don't commit)."""
        ...

    def collect(self) -> MetricsSnapshot:
        run = CollectorRun(
            account_id=self.account.id,
            started_at=datetime.now(timezone.utc),
        )
        try:
            snapshot = self.fetch_metrics()
            self.db.add(snapshot)

            run.success = True
            run.finished_at = datetime.now(timezone.utc)
            self.db.add(run)
            self.db.commit()
            self.db.refresh(snapshot)

            logger.info(
                "Collected %s:%s — followers=%s",
                self.account.platform,
                self.account.username,
                snapshot.followers,
            )
            return snapshot

        except Exception as e:
            run.success = False
            run.error_message = str(e)[:500]
            run.finished_at = datetime.now(timezone.utc)
            self.db.add(run)
            self.db.commit()

            logger.error(
                "Failed %s:%s — %s",
                self.account.platform,
                self.account.username,
                e,
            )
            raise
