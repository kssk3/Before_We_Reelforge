"""관리자가 기다리는 TIL 채택 요청에 답하는 API."""

import logging
from concurrent.futures import Future
from threading import Thread
from typing import Annotated, Literal, TypedDict

from fastapi import APIRouter, Depends, HTTPException
from langgraph.types import StateSnapshot
from pydantic import BaseModel, Field, field_validator

from adapters import run_views
from ports.notifier import Notifier

from . import waiting
from .auth import Token, current_admin, recheck_admin
from .graph import RunStatus, run_status
from .runs import Build, RunNotFoundError, StaleAnswerError, answer

logger = logging.getLogger(__name__)


class AdoptionResult(TypedDict):
    run_status: RunStatus
    working: bool


class AdoptionReply(BaseModel, extra="forbid"):
    request_id: Annotated[str, Field(min_length=1, pattern=r"^\S+$")]
    decision: Literal["approve", "reject"]
    feedback: Annotated[str, Field(max_length=2000)] = ""

    @field_validator("feedback")
    @classmethod
    def reject_nul(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("NUL 문자는 사용할 수 없습니다.")
        return value


def adoption_router(build: Build, notifier: Notifier) -> APIRouter:
    """같은 실행 잠금에서 H00과 요청 번호를 확인한 뒤에만 재개한다."""
    router = APIRouter(prefix="/admin/til-adoptions")

    @router.post("/{run_id}")
    def decide(
        run_id: Annotated[str, Field(pattern=r"^[a-z0-9_-]+$")],
        body: AdoptionReply,
        admin_id: Annotated[str, Depends(current_admin)],
        token: Token = None,
    ) -> AdoptionResult:
        if body.decision == "reject" and not body.feedback.strip():
            raise HTTPException(422, "반려 이유가 필요합니다.")
        result: Future[StateSnapshot] = Future()

        def resume() -> None:
            try:
                snapshot = answer(
                    run_id,
                    {
                        "request_id": body.request_id,
                        "decision": body.decision,
                        "feedback": body.feedback,
                        "reviewer_id": admin_id,
                        "role": "ADMIN",
                    },
                    build,
                    notifier,
                    expected_stage="H00",
                    check=lambda: recheck_admin(token),
                )
            except (StaleAnswerError, RunNotFoundError, HTTPException) as error:
                result.set_exception(error)
            except Exception as error:
                # Logs must also be safe when the request already returned working=True.
                logger.error("TIL 확인 작업 중 오류: %s", type(error).__name__)
                result.set_exception(error)
            else:
                result.set_result(snapshot)

        worker = Thread(target=resume, daemon=False)
        worker.start()
        while True:
            worker.join(waiting.WAIT_SECONDS)
            if result.done():
                try:
                    snapshot = result.result()
                except StaleAnswerError:
                    raise HTTPException(409, "지금 기다리는 요청이 아닙니다.") from None
                except RunNotFoundError:
                    raise HTTPException(404, "실행을 찾을 수 없습니다.") from None
                except HTTPException:
                    raise
                except Exception:
                    saved = _saved_reply(build, run_id, body, admin_id)
                    if saved is None:
                        raise
                    snapshot = saved
                return {"run_status": run_status(snapshot), "working": False}

            saved = _saved_reply(build, run_id, body, admin_id)
            if saved is not None and not result.done():
                return {"run_status": run_status(saved), "working": True}

    return router


def _saved_reply(
    build: Build, run_id: str, body: AdoptionReply, admin_id: str
) -> StateSnapshot | None:
    with run_views.open_to_read() as saver:
        graph = build(saver)
        latest = graph.get_state({"configurable": {"thread_id": run_id}})
        # Pin to the persisted checkpoint, following Waiting._read.
        saved = graph.get_state(latest.config) if latest.values else latest

    if saved.values.get("run_id") == run_id and any(
        entry["stage"] == "H00"
        and entry["target"] == body.request_id
        and entry["answered_by"] == admin_id
        and entry["decision"] == body.decision
        and entry["feedback"] == body.feedback
        for entry in saved.values.get("answers", [])
    ):
        return saved
    return None
