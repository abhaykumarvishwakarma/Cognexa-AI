from threading import Event
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.workers import document_deletion_worker as runner


def test_run_iteration_invokes_deletion_worker_and_closes_session(
    monkeypatch: Any,
) -> None:
    db = MagicMock()
    worker = MagicMock()
    worker.process_pending_deletions.return_value = (2, 0)

    monkeypatch.setattr(runner, "SessionLocal", lambda: db)
    monkeypatch.setattr(
        runner,
        "DocumentDeletionWorker",
        lambda session: worker,
    )

    successful, failed = runner.run_iteration()

    worker.process_pending_deletions.assert_called_once_with(limit=runner.BATCH_SIZE)
    db.close.assert_called_once()
    assert successful == 2
    assert failed == 0


def test_run_iteration_handles_empty_poll(monkeypatch: Any) -> None:
    db = MagicMock()
    worker = MagicMock()
    worker.process_pending_deletions.return_value = (0, 0)

    monkeypatch.setattr(runner, "SessionLocal", lambda: db)
    monkeypatch.setattr(
        runner,
        "DocumentDeletionWorker",
        lambda session: worker,
    )

    successful, failed = runner.run_iteration()

    assert successful == 0
    assert failed == 0
    db.close.assert_called_once()


def test_run_iteration_closes_session_on_failure(monkeypatch: Any) -> None:
    db = MagicMock()
    worker = MagicMock()
    worker.process_pending_deletions.side_effect = RuntimeError("deletion failed")

    monkeypatch.setattr(runner, "SessionLocal", lambda: db)
    monkeypatch.setattr(
        runner,
        "DocumentDeletionWorker",
        lambda session: worker,
    )

    with pytest.raises(RuntimeError, match="deletion failed"):
        runner.run_iteration()

    db.close.assert_called_once()


def test_run_continues_after_iteration_failure(monkeypatch: Any) -> None:
    stop_event = Event()
    calls: list[int] = []

    def fake_run_iteration() -> tuple[int, int]:
        calls.append(len(calls) + 1)

        if len(calls) == 1:
            raise RuntimeError("temporary failure")

        stop_event.set()
        return (0, 0)

    monkeypatch.setattr(runner, "run_iteration", fake_run_iteration)

    runner.run(stop_event=stop_event, poll_interval_seconds=0)

    assert len(calls) == 2


def test_run_stops_when_shutdown_event_is_set(monkeypatch: Any) -> None:
    stop_event = Event()
    calls: list[int] = []

    def fake_run_iteration() -> tuple[int, int]:
        calls.append(1)
        stop_event.set()
        return (1, 0)

    monkeypatch.setattr(runner, "run_iteration", fake_run_iteration)

    runner.run(stop_event=stop_event, poll_interval_seconds=0)

    assert len(calls) == 1


def test_run_waits_when_no_work(monkeypatch: Any) -> None:
    stop_event = MagicMock()
    stop_event.is_set.side_effect = [False, True]

    monkeypatch.setattr(runner, "run_iteration", lambda: (0, 0))

    runner.run(stop_event=stop_event, poll_interval_seconds=7)

    stop_event.wait.assert_called_once_with(7)
