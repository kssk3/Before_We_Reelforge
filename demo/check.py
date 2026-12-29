"""Check the local replay files before starting the demo."""

import json
from pathlib import Path
from typing import Any

SPEAKERS = ("suseong", "ieum", "doldori")
BOARD_SUFFIX = "-suseong@1.json"


def run_key(fixtures: Path) -> str:
    boards = sorted((fixtures / "graph-data-2" / "storyboards").glob(f"*{BOARD_SUFFIX}"))
    if len(boards) != 1:
        raise ValueError("수성 콘티 JSON을 하나만 준비해 주세요.")
    return boards[0].name.removesuffix(BOARD_SUFFIX)


def read_object(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("JSON object required")
    return data


def voice_paths(fixtures: Path, run: str) -> list[Path]:
    folder = fixtures / "video-demo" / run / "voice-v001"
    return sorted(folder.glob("[0-9][0-9][0-9].json"))


def _needs_file(path: Path, fixtures: Path, errors: list[str]) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        errors.append(f"파일을 확인해 주세요. {path.relative_to(fixtures)}")


def _needs_object(path: Path, fixtures: Path, key: str, errors: list[str]) -> dict[str, Any]:
    try:
        data = read_object(path)[key]
        if isinstance(data, dict) and data:
            return data
    except (OSError, ValueError, KeyError):
        pass
    errors.append(f"JSON을 확인해 주세요. {path.relative_to(fixtures)}")
    return {}


def _recorded_lines(fixtures: Path, run: str, count: int, errors: list[str]) -> set[str]:
    folder = fixtures / "video-demo" / run / "voice-v001"
    for n in range(1, count + 1):
        path = folder / f"{n:03d}.json"
        if not path.is_file():
            errors.append(f"음성 타이밍 JSON이 없어요. {path.relative_to(fixtures)}")
    lines = set()
    for path in voice_paths(fixtures, run):
        _needs_file(path.with_suffix(".wav"), fixtures, errors)
        try:
            data = read_object(path)
            words = data["words"]
            if not words or data["duration"] <= 0:
                raise ValueError
            for word in words:
                if not isinstance(word["text"], str) or not word["text"]:
                    raise ValueError
                if not 0 <= word["start"] <= word["end"] <= data["duration"]:
                    raise ValueError
            lines.add(" ".join(word["text"] for word in words))
        except (OSError, ValueError, KeyError, TypeError):
            errors.append(f"음성 타이밍을 확인해 주세요. {path.relative_to(fixtures)}")
    return lines


def problems(fixtures: Path) -> list[str]:
    errors: list[str] = []
    _needs_file(fixtures / "upload" / "til.md", fixtures, errors)
    _needs_file(fixtures / "suseong-video.mp4", fixtures, errors)
    try:
        run = run_key(fixtures)
    except ValueError as error:
        return [*errors, str(error)]

    graph = fixtures / "graph-data-2"
    _needs_object(graph / "til" / f"{run}.json", fixtures, "written", errors)
    _needs_object(graph / "til" / f"{run}.1.review.json", fixtures, "verdict", errors)
    scenes = []
    for speaker in SPEAKERS:
        path = graph / "storyboards" / f"{run}-{speaker}@1.json"
        board = _needs_object(path, fixtures, "storyboard", errors)
        if board and (
            not {"hook_type", "title", "caption", "scenes"} <= board.keys()
            or not isinstance(board["scenes"], list)
            or not board["scenes"]
        ):
            errors.append(f"콘티 형식을 확인해 주세요. {path.relative_to(fixtures)}")
            continue
        if speaker == "suseong" and board:
            scenes = board["scenes"]

    lines = _recorded_lines(fixtures, run, len(scenes), errors)
    if errors:
        return errors
    for i, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict) or not isinstance(scene.get("narration"), str):
            errors.append(f"수성 s{i} 장면의 대사를 확인해 주세요.")
        elif " ".join(scene["narration"].split()) not in lines:
            errors.append(f"수성 s{i} 장면과 일치하는 음성이 없어요.")
    return errors


def main() -> int:
    errors = problems(Path(__file__).resolve().parent / "fixtures")
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
