from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select

from app.db.models.document import (
    Document,
    DocumentPermission,
    DocumentStatus,
)
from app.db.models.outbox_event import OutboxEvent, OutboxEventStatus
from app.db.models.user import User
from app.db.repositories.outbox_repository import OutboxEventRepository
from app.db.session import SessionLocal
from app.workers.document_reconciliation import (
    INGESTION_EVENT_TYPE,
    DocumentReconciliationWorker,
)


@pytest.fixture
def prevent_live_publisher_claiming_test_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep test events out of the running outbox publisher's poll window."""
    original_create = OutboxEventRepository.create

    def create_with_future_availability(
        self: OutboxEventRepository,
        event_type: str,
        aggregate_id: UUID,
        payload: dict[str, object],
    ) -> OutboxEvent:
        event = original_create(self, event_type, aggregate_id, payload)
        event.available_at = datetime.now(UTC) + timedelta(hours=1)
        return event

    monkeypatch.setattr(
        OutboxEventRepository,
        "create",
        create_with_future_availability,
    )


def create_test_user() -> UUID:
    user_id = uuid4()

    with SessionLocal() as db:
        db.add(
            User(
                id=user_id,
                email=f"{uuid4().hex}@example.com",
                full_name="Reconciliation Test",
                hashed_password="test-password-hash",
            )
        )
        db.commit()

    return user_id


def create_test_document(
    user_id: UUID,
    *,
    status: DocumentStatus,
    updated_at: datetime | None = None,
    deletion_requested_at: datetime | None = None,
) -> UUID:
    document_id = uuid4()

    with SessionLocal() as db:
        document = Document(
            id=document_id,
            original_filename="reconciliation-test.pdf",
            storage_key=f"integration-tests/{uuid4().hex}.pdf",
            content_type="application/pdf",
            file_size=1024,
            checksum="a" * 64,
            uploaded_by=user_id,
            status=status,
            deletion_requested_at=deletion_requested_at,
        )

        if updated_at is not None:
            document.updated_at = updated_at

        db.add(document)
        db.commit()

    return document_id


def create_test_event(
    document_id: UUID,
    status: OutboxEventStatus,
) -> UUID:
    event_id = uuid4()

    with SessionLocal() as db:
        db.add(
            OutboxEvent(
                id=event_id,
                event_type=INGESTION_EVENT_TYPE,
                aggregate_id=document_id,
                payload={"document_id": str(document_id)},
                status=status.value,
                available_at=datetime.now(UTC) + timedelta(hours=1),
                published_at=(
                    datetime.now(UTC)
                    if status == OutboxEventStatus.PUBLISHED
                    else None
                ),
            )
        )
        db.commit()

    return event_id


def count_events(document_id: UUID) -> int:
    with SessionLocal() as db:
        count = db.scalar(
            select(func.count(OutboxEvent.id)).where(
                OutboxEvent.aggregate_id == document_id
            )
        )

    return count or 0


def cleanup_test_records(user_id: UUID, document_ids: list[UUID]) -> None:
    with SessionLocal() as db:
        db.execute(
            delete(OutboxEvent).where(
                OutboxEvent.aggregate_id.in_(document_ids)
            )
        )
        db.execute(
            delete(DocumentPermission).where(
                DocumentPermission.document_id.in_(document_ids)
            )
        )
        db.execute(delete(Document).where(Document.id.in_(document_ids)))
        db.execute(delete(User).where(User.id == user_id))
        db.commit()


def test_reconciliation_creates_only_missing_events_for_eligible_states(
    prevent_live_publisher_claiming_test_events: None,
) -> None:
    user_id = create_test_user()
    now = datetime.now(UTC)

    uploaded_no_event = create_test_document(
        user_id,
        status=DocumentStatus.UPLOADED,
    )

    uploaded_pending = create_test_document(
        user_id,
        status=DocumentStatus.UPLOADED,
    )
    create_test_event(uploaded_pending, OutboxEventStatus.PENDING)

    uploaded_published = create_test_document(
        user_id,
        status=DocumentStatus.UPLOADED,
    )
    create_test_event(uploaded_published, OutboxEventStatus.PUBLISHED)

    failed_no_event = create_test_document(
        user_id,
        status=DocumentStatus.FAILED,
    )

    failed_published = create_test_document(
        user_id,
        status=DocumentStatus.FAILED,
    )
    create_test_event(failed_published, OutboxEventStatus.PUBLISHED)

    stale_processing_no_event = create_test_document(
        user_id,
        status=DocumentStatus.PROCESSING,
        updated_at=now - timedelta(minutes=31),
    )

    stale_processing_published = create_test_document(
        user_id,
        status=DocumentStatus.PROCESSING,
        updated_at=now - timedelta(minutes=31),
    )
    create_test_event(
        stale_processing_published,
        OutboxEventStatus.PUBLISHED,
    )

    non_stale_processing = create_test_document(
        user_id,
        status=DocumentStatus.PROCESSING,
        updated_at=now,
    )

    indexed = create_test_document(
        user_id,
        status=DocumentStatus.INDEXED,
    )

    pending_deletion = create_test_document(
        user_id,
        status=DocumentStatus.UPLOADED,
        deletion_requested_at=now,
    )

    document_ids = [
        uploaded_no_event,
        uploaded_pending,
        uploaded_published,
        failed_no_event,
        failed_published,
        stale_processing_no_event,
        stale_processing_published,
        non_stale_processing,
        indexed,
        pending_deletion,
    ]

    try:
        with SessionLocal() as db:
            worker = DocumentReconciliationWorker(db)
            result = worker.reconcile_pending_documents(
                limit=100,
                stale_after_minutes=30,
            )

        assert result == {
            "candidates": 7,
            "reconciled": 3,
            "skipped": 4,
            "failed": 0,
        }

        assert count_events(uploaded_no_event) == 1
        assert count_events(uploaded_pending) == 1
        assert count_events(uploaded_published) == 1
        assert count_events(failed_no_event) == 1
        assert count_events(failed_published) == 1
        assert count_events(stale_processing_no_event) == 1
        assert count_events(stale_processing_published) == 1
        assert count_events(non_stale_processing) == 0
        assert count_events(indexed) == 0
        assert count_events(pending_deletion) == 0

        with SessionLocal() as db:
            event = db.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.aggregate_id == uploaded_no_event
                )
            )

        assert event is not None
        assert event.event_type == INGESTION_EVENT_TYPE
        assert event.payload == {"document_id": str(uploaded_no_event)}
        assert event.status == OutboxEventStatus.PENDING.value

    finally:
        cleanup_test_records(user_id, document_ids)


def test_reconciliation_is_idempotent(
    prevent_live_publisher_claiming_test_events: None,
) -> None:
    user_id = create_test_user()
    document_id = create_test_document(
        user_id,
        status=DocumentStatus.UPLOADED,
    )

    try:
        with SessionLocal() as db:
            worker = DocumentReconciliationWorker(db)
            first_result = worker.reconcile_pending_documents(limit=100)
            second_result = worker.reconcile_pending_documents(limit=100)

        assert first_result == {
            "candidates": 1,
            "reconciled": 1,
            "skipped": 0,
            "failed": 0,
        }
        assert second_result == {
            "candidates": 1,
            "reconciled": 0,
            "skipped": 1,
            "failed": 0,
        }
        assert count_events(document_id) == 1

    finally:
        cleanup_test_records(user_id, [document_id])


def test_concurrent_reconciliation_attempts_do_not_create_duplicate_events(
    prevent_live_publisher_claiming_test_events: None,
) -> None:
    user_id = create_test_user()
    document_id = create_test_document(
        user_id,
        status=DocumentStatus.UPLOADED,
    )

    try:
        with SessionLocal() as first_db, SessionLocal() as second_db:
            first_worker = DocumentReconciliationWorker(first_db)
            second_worker = DocumentReconciliationWorker(second_db)

            first_document = (
                first_worker.document_repository.get_for_reconciliation_update(
                    document_id
                )
            )
            assert first_document is not None

            second_document = (
                second_worker.document_repository.get_for_reconciliation_update(
                    document_id
                )
            )
            assert second_document is None

            first_worker.outbox_repository.create(
                event_type=INGESTION_EVENT_TYPE,
                aggregate_id=first_document.id,
                payload={"document_id": str(first_document.id)},
            )
            first_db.commit()

            second_document = (
                second_worker.document_repository.get_for_reconciliation_update(
                    document_id
                )
            )
            assert second_document is not None
            assert (
                second_worker.outbox_repository.exists_for_aggregate(
                    INGESTION_EVENT_TYPE,
                    document_id,
                )
                is True
            )
            second_db.rollback()

        with SessionLocal() as third_db:
            third_worker = DocumentReconciliationWorker(third_db)
            result = third_worker.reconcile_pending_documents(limit=100)

        assert result == {
            "candidates": 1,
            "reconciled": 0,
            "skipped": 1,
            "failed": 0,
        }
        assert count_events(document_id) == 1

    finally:
        cleanup_test_records(user_id, [document_id])
