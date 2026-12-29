import json
from pathlib import Path
from typing import Any

import pytest
from check import problems

RUN = "sample-run"


def _write(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def fixtures(tmp_path: Path) -> Path:
    scenes = [
        {
            "scene_id": f"s{n}",
            "narration": f"장면 {n}입니다.",
            "evidence_refs": ["sample#1"],
        }
        for n in range(1, 6)
    ]
    for name in ("suseong", "ieum", "doldori"):
        _write(
            tmp_path / "graph-data-2" / "storyboards" / f"{RUN}-{name}@1.json",
            {
                "storyboard": {
                    "hook_type": "question",
                    "title": "예시",
                    "caption": "짧은 예시",
                    "scenes": scenes,
                }
            },
        )
    _write(tmp_path / "graph-data-2" / "til" / f"{RUN}.json", {"written": {"content": "학습 기록"}})
    _write(
        tmp_path / "graph-data-2" / "til" / f"{RUN}.1.review.json",
        {"verdict": {"claims": []}},
    )
    (tmp_path / "upload").mkdir()
    (tmp_path / "upload" / "til.md").write_text("학습 기록 예시", encoding="utf-8")
    (tmp_path / "suseong-video.mp4").write_bytes(b"placeholder")
    voice_dir = tmp_path / "video-demo" / RUN / "voice-v001"
    for n in range(1, 6):
        stem = voice_dir / f"{n:03d}"
        _write(
            stem.with_suffix(".json"),
            {
                "duration": 2,
                "words": [
                    {"text": "장면", "start": 0, "end": 1},
                    {"text": f"{n}입니다.", "start": 1, "end": 2},
                ],
            },
        )
        stem.with_suffix(".wav").write_bytes(b"placeholder")
    return tmp_path


def test_complete_fixtures_have_no_problem(fixtures: Path) -> None:
    assert problems(fixtures) == []


def test_missing_voice_is_named(fixtures: Path) -> None:
    (fixtures / "video-demo" / RUN / "voice-v001" / "005.wav").unlink()
    [message] = problems(fixtures)
    assert "005.wav" in message


def test_every_narration_has_a_voice(fixtures: Path) -> None:
    board = fixtures / "graph-data-2" / "storyboards" / f"{RUN}-suseong@1.json"
    content = json.loads(board.read_text(encoding="utf-8"))
    narration = "이 말은 음성 파일에 없습니다."
    content["storyboard"]["scenes"][1]["narration"] = narration
    _write(board, content)

    [message] = problems(fixtures)
    assert "s2" in message
    assert narration not in message


def test_replay_mail_is_limited_to_demo_accounts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import HTTPException
    from serve import deliver

    mail = tmp_path / "mail"
    mail.mkdir()
    monkeypatch.setattr("serve.OUT", tmp_path)
    with pytest.raises(HTTPException, match="시연 계정") as error:
        deliver("other@example.com", "made-up-code")
    assert error.value.status_code == 422
    assert list(mail.iterdir()) == []

    deliver("leader@example.com", "made-up-code")
    assert (mail / "leader@example.com").read_text(encoding="utf-8") == "made-up-code"


def test_replay_requires_the_prepared_question_and_category() -> None:
    from fastapi import HTTPException
    from serve import check_topics

    question = "토스 사일로에서는 누가 어떻게 결정을 내리나요?"
    topic = {"question": question, "category": "agent-design"}
    check_topics(json.dumps([topic]))
    for invalid in ([dict(topic, question=question[:-1])], [dict(topic, category="wrong")], []):
        with pytest.raises(HTTPException, match="새 질문") as error:
            check_topics(json.dumps(invalid))
        assert error.value.status_code == 422
