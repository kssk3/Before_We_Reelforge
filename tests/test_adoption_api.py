"""관리자 TIL 채택 답은 로그인 ID를 쓰고 H00 요청에만 전달한다."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Event, current_thread
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from adapters import run_views
from common.exception_handlers import register_exception_handlers
from common.exceptions import RetryableError
from reelforge import adoption_api, waiting
from reelforge.adoption_ids import request_id
from reelforge.auth import current_admin
from reelforge.runs import RunNotFoundError, StaleAnswerError


def test_adoption_reply_uses_session_admin_and_rejects_invalid_requests(monkeypatch: Any) -> None:
    calls: list[tuple[Any, ...]] = []

    def answer(*args: Any, **kwargs: Any) -> Any:
        calls.append((args, kwargs))
        return object()

    monkeypatch.setattr(adoption_api, "answer", answer)
    monkeypatch.setattr(adoption_api, "run_status", lambda _: "HELD")
    app = FastAPI()
    app.include_router(adoption_api.adoption_router(Mock(), Mock()))
    client = TestClient(app)
    body = {"request_id": "request-1", "decision": "approve"}
    path = "/admin/til-adoptions/run-1"

    assert client.post(path, json=body).status_code == 401
    app.dependency_overrides[current_admin] = lambda: (_ for _ in ()).throw(HTTPException(403))
    assert client.post(path, json=body).status_code == 403
    app.dependency_overrides[current_admin] = lambda: "admin-1"
    assert client.post(path, json=body | {"reviewer_id": "fake"}).status_code == 422
    assert client.post(path, json=body | {"decision": "reject"}).status_code == 422
    assert client.post(path, json=body | {"feedback": "bad\x00text"}).status_code == 422
    assert (
        client.post(path, json=body | {"decision": "reject", "feedback": "bad\x00text"}).status_code
        == 422
    )
    assert not calls
    assert client.post(path, json=body).json() == {"run_status": "HELD", "working": False}
    args, kwargs = calls.pop()
    assert args[0] == "run-1"
    assert args[1] == {
        "request_id": "request-1",
        "decision": "approve",
        "feedback": "",
        "reviewer_id": "admin-1",
        "role": "ADMIN",
    }
    assert kwargs.pop("check") and kwargs == {"expected_stage": "H00"}
    assert not calls
    monkeypatch.setattr(adoption_api, "answer", Mock(side_effect=StaleAnswerError("private")))
    conflict = client.post(path, json=body)
    assert conflict.status_code == 409
    assert "private" not in conflict.text
    monkeypatch.setattr(adoption_api, "answer", Mock(side_effect=RunNotFoundError("private")))
    missing = client.post(path, json=body)
    assert missing.status_code == 404
    assert "private" not in missing.text


def test_generated_h00_request_and_long_run_id_are_accepted(monkeypatch: Any) -> None:
    reply = Mock(return_value=object())
    monkeypatch.setattr(adoption_api, "answer", reply)
    monkeypatch.setattr(adoption_api, "run_status", lambda _: "HELD")
    app = FastAPI()
    app.include_router(adoption_api.adoption_router(Mock(), Mock()))
    app.dependency_overrides[current_admin] = lambda: "admin-1"
    run_id = "r" * 129
    generated = request_id(
        run_id=run_id,
        normalized_ref="TIL-DOC-001@2",
        evaluation_id="evaluation-1",
        sha256="a" * 64,
        basis_sha256="b" * 64,
        review_round=1,
    )
    assert len(generated) > 256
    response = TestClient(app).post(
        f"/admin/til-adoptions/{run_id}",
        json={"request_id": generated, "decision": "approve"},
    )
    assert response.status_code == 200
    assert reply.call_args.args[0] == run_id
    assert reply.call_args.args[1]["request_id"] == generated


_PATH = "/admin/til-adoptions/run-1"
_BODY = {"request_id": "request-1", "decision": "approve", "feedback": "괜찮아요"}


@pytest.fixture
def checkpoint_api(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, Event, Event, Mock]:
    stored = Event()
    read = Event()
    checkpoint = {"configurable": {"thread_id": "run-1", "checkpoint_id": "saved"}}
    accepted = {
        "stage": "H00",
        "target": "request-1",
        "decision": "approve",
        "answered_by": "admin-1",
        "feedback": "괜찮아요",
    }

    def snapshot(config: dict[str, Any]) -> Mock:
        pinned = config == checkpoint
        if pinned:
            read.set()
        values: dict[str, Any] = {"run_id": "run-1"}
        # An unpinned snapshot can include answers pending a checkpoint write.
        values["answers"] = [accepted] if stored.is_set() or not pinned else []
        return Mock(config=checkpoint, values=values)

    saver = object()
    build = Mock(return_value=Mock(get_state=snapshot))
    monkeypatch.setattr(run_views, "open_to_read", lambda: nullcontext(saver))
    monkeypatch.setattr(waiting, "WAIT_SECONDS", 0.01)
    worker = Mock()
    monkeypatch.setattr(adoption_api, "answer", worker)
    monkeypatch.setattr(adoption_api, "run_status", lambda _: "DRAFT")
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(adoption_api.adoption_router(build, Mock()))
    app.dependency_overrides[current_admin] = lambda: "admin-1"
    return TestClient(app), stored, read, worker


@pytest.mark.parametrize("save_before_wait", [True, False], ids=["saved", "save_later"])
def test_slow_work_answers_once_the_reply_is_saved(
    checkpoint_api: tuple[TestClient, Event, Event, Mock], save_before_wait: bool
) -> None:
    client, stored, read, worker = checkpoint_api
    release = Event()
    finished = Event()

    def resume(*args: Any, **kwargs: Any) -> object:
        try:
            assert not current_thread().daemon
            assert release.wait(5)
            return object()
        finally:
            finished.set()

    worker.side_effect = resume
    if save_before_wait:
        stored.set()
    with ThreadPoolExecutor(max_workers=1) as caller:
        pending = caller.submit(client.post, _PATH, json=_BODY)
        try:
            if not save_before_wait:
                assert read.wait(1)
                assert not pending.done()
                stored.set()
            response = pending.result(timeout=1)
            assert response.status_code == 200
            assert response.json() == {"run_status": "DRAFT", "working": True}
            assert not finished.is_set()
        finally:
            release.set()
    assert finished.wait(1)


def test_failure_after_saving_reports_the_saved_status(
    checkpoint_api: tuple[TestClient, Event, Event, Mock],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, stored, _, worker = checkpoint_api
    stored.set()
    worker.side_effect = RetryableError("private")
    monkeypatch.setattr(adoption_api, "run_status", lambda _: "FAILED")
    response = client.post(_PATH, json=_BODY)
    assert response.status_code == 200
    assert response.json() == {"run_status": "FAILED", "working": False}
    assert "RetryableError" in caplog.text
    assert "private" not in caplog.text + response.text


def test_failure_before_saving_is_still_an_error(
    checkpoint_api: tuple[TestClient, Event, Event, Mock],
) -> None:
    client, _, _, worker = checkpoint_api
    worker.side_effect = RetryableError("private")

    assert client.post(_PATH, json=_BODY).status_code == 503


def test_second_approval_is_a_conflict(
    checkpoint_api: tuple[TestClient, Event, Event, Mock],
) -> None:
    client, stored, _, worker = checkpoint_api
    stored.set()
    worker.side_effect = StaleAnswerError("private")
    response = client.post(_PATH, json=_BODY)
    assert response.status_code == 409
    assert "private" not in response.text
