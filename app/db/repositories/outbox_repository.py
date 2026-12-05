from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models.outbox_event import OutboxEvent, OutboxEventStatus


class OutboxEventRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        event_type: str,
        aggregate_id: UUID,
        payload: dict[str, object],
    ) -> OutboxEvent:
        event = OutboxEvent(
            event_type=event_type,
            aggregate_id=aggregate_id,
            payload=payload,
        )
        self.db.add(event)
        return event

    def exists_for_aggregate(
        self,
        event_type: str,
        aggregate_id: UUID,
    ) -> bool:
        """Return whether an event of this type already exists for an aggregate."""
        statement = (
            select(OutboxEvent.id)
            .where(
                OutboxEvent.event_type == event_type,
                OutboxEvent.aggregate_id == aggregate_id,
            )
            .limit(1)
        )

        return self.db.scalar(statement) is not None

    def claim_pending(
        self,
        limit: int = 10,
        lock_seconds: int = 60,
    ) -> list[OutboxEvent]:
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100.")

        if lock_seconds < 1:
            raise ValueError("Lock duration must be positive.")

        now = datetime.now(UTC)

        statement = (
            select(OutboxEvent)
            .where(
                OutboxEvent.status == OutboxEventStatus.PENDING.value,
                OutboxEvent.available_at <= now,
                or_(
                    OutboxEvent.locked_until.is_(None),
                    OutboxEvent.locked_until <= now,
                ),
            )
            .order_by(OutboxEvent.available_at, OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )

        events = list(self.db.scalars(statement).all())

        for event in events:
            event.locked_until = now + timedelta(seconds=lock_seconds)
            event.attempts += 1

        self.db.commit()
        return events

    def mark_published(self, event_id: UUID) -> bool:
        event = self.db.get(OutboxEvent, event_id)

        if event is None:
            return False

        event.status = OutboxEventStatus.PUBLISHED.value
        event.published_at = datetime.now(UTC)
        event.locked_until = None
        event.last_error = None

        self.db.commit()
        return True

    def release_for_retry(
        self,
        event_id: UUID,
        error: str,
        retry_delay_seconds: int = 30,
    ) -> bool:
        if retry_delay_seconds < 1:
            raise ValueError("Retry delay must be positive.")

        event = self.db.get(OutboxEvent, event_id)

        if event is None:
            return False

        event.available_at = datetime.now(UTC) + timedelta(
            seconds=retry_delay_seconds
        )
        event.locked_until = None
        event.last_error = error[:2000]

        self.db.commit()
        return True

