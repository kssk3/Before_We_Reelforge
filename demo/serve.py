"""Run the real graph and UI using local replay inputs and services."""

import json
import re
import socket
import sys
import time
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from threading import RLock
from typing import Annotated

from check import problems, read_object, run_key, voice_paths
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile

from common.exceptions import ManualRequiredError

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "demo" / "fixtures"
OUT = ROOT / "demo" / "run"
SCORES = {"suseong": 95, "ieum": 95, "doldori": 88}
MARK = "## 입력\n\n"
STORE = OUT / "notion.json"


def log(kind, text=""):
    with (OUT / "events.log").open("a", encoding="utf-8") as log_file:
        log_file.write(f"{datetime.now():%H:%M:%S} {kind} {text}\n")


def deliver(email: str, code: str) -> None:
    if email not in {"leader@example.com", "member@example.com"}:
        raise HTTPException(422, "시연 계정의 가입 코드만 만들 수 있어요.")
    (OUT / "mail" / email).write_text(code, encoding="utf-8")


def drive_path(file_id: str) -> Path:
    if re.fullmatch(r"[A-Za-z0-9_-]+", file_id) is None:
        raise ManualRequiredError("시연 파일 번호를 확인해 주세요.")
    return OUT / "drive" / file_id


def check_topics(raw: object) -> None:
    question = "토스 사일로에서는 누가 어떻게 결정을 내리나요?"
    try:
        topics = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        topics = None
    if topics != [{"question": question, "category": "agent-design"}]:
        raise HTTPException(
            422, f"새 질문에 ‘{question}’를 입력하고 대주제는 agent-design을 골라 주세요."
        )


def block_outbound():
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    getaddrinfo = socket.getaddrinfo
    local = ("127.0.0.1", "::1", "localhost")

    def allowed(host):
        if host not in (*local, None, ""):
            log("BLOCKED")
            raise OSError("시연에서는 외부 연결을 사용할 수 없어요.")

    def guarded(self, address):
        if self.family != socket.AF_UNIX:
            allowed(address[0])
        return connect(self, address)

    def guarded_ex(self, address):
        if self.family != socket.AF_UNIX:
            allowed(address[0])
        return connect_ex(self, address)

    def resolve(host, *args, **kwargs):
        allowed(host)
        return getaddrinfo(host, *args, **kwargs)

    socket.socket.connect = guarded
    socket.socket.connect_ex = guarded_ex
    socket.getaddrinfo = resolve


def main():
    if errors := problems(FIXTURES):
        raise SystemExit("\n".join(errors))
    run = run_key(FIXTURES)
    approved_upload = sha256((FIXTURES / "upload" / "til.md").read_bytes()).digest()
    records = {}
    for path in voice_paths(FIXTURES, run):
        data = read_object(path)
        key = " ".join(word["text"] for word in data["words"])
        records[key] = (path.with_suffix(".wav").read_bytes(), data)

    for sub in ("mail", "drive"):
        (OUT / sub).mkdir(mode=0o700, parents=True, exist_ok=True)
    block_outbound()
    sys.path.insert(0, str(ROOT / "tests"))

    from test_production_pipeline import Notion, Outside, PostResult, _services

    from adapters import signup_mail
    from adapters.llm import LangChainGenerator
    from ports.speech import Speech
    from reelforge import graph_server, server, video_node
    from reelforge.auth import current_user
    from reelforge.upload_api import MAX_BYTES

    def saved(path):
        return read_object(FIXTURES / "graph-data-2" / path)

    def generate(self, prompt):
        data = json.loads(prompt.split(MARK, 1)[1])
        if "storyboard" in data:
            speaker = data["storyboard"]["speaker_id"]
            log("AI E01", speaker)
            left, areas = SCORES[speaker], {}
            for name, limit in (
                ("facts", 35),
                ("flow", 25),
                ("visual", 20),
                ("persona", 10),
                ("common", 10),
            ):
                areas[name] = min(left, limit)
                left -= areas[name]
            gates = "Q1 Q2 Q3 Q4 Q5 speaker evidence template screen_match".split()
            return json.dumps(
                {
                    "areas": areas,
                    "gates": dict.fromkeys(gates, "YES"),
                    "evidence_points": 10,
                    "fabricated_experience": False,
                    "fact_reversal": False,
                    "evidence": [],
                    "findings": [],
                }
            )
        if "persona" in data:
            speaker = data["persona"]["speaker_id"]
            if (OUT / "fail_p04").exists():
                log("AI P04", f"{speaker} 형식이 틀린 답")
                return "{}"
            log("AI P04", speaker)
            board = saved(f"storyboards/{run}-{speaker}@1.json")["storyboard"]
            refs = [source["ref"] for source in data["sources"]]
            scenes = [
                {key: value for key, value in scene.items() if key != "scene_id"}
                for scene in board["scenes"]
            ]
            for scene in scenes:
                scene["evidence_refs"] = [
                    refs[int(ref.split("#")[1]) - 1] for ref in scene["evidence_refs"]
                ]
            return json.dumps(
                {
                    "status": "OK",
                    **{key: board[key] for key in ("hook_type", "title", "caption")},
                    "scenes": scenes,
                },
                ensure_ascii=False,
            )
        if "items" in data:
            log("AI P02")
            verdict = saved(f"til/{run}.1.review.json")["verdict"]
            for claim, item in zip(verdict["claims"], data["items"], strict=True):
                claim["item"] = item
            return json.dumps(verdict, ensure_ascii=False)
        log("AI P01")
        return json.dumps(saved(f"til/{run}.json")["written"], ensure_ascii=False)

    def video_path(file_id):
        return drive_path(file_id).with_suffix(".mp4")

    class World(Outside):
        def speak(self, text, voice_id):
            found = records.get(" ".join(text.split()))
            log("TTS", "재생" if found else "녹음 없음")
            if not found:
                raise ManualRequiredError("저장된 음성이 없는 대사입니다.")
            wav, data = found
            chars, starts, ends, last = [], [], [], 0.0
            for n, word in enumerate(data["words"]):
                if n:
                    chars.append(" ")
                    starts.append(last)
                    ends.append(word["start"])
                step = (word["end"] - word["start"]) / len(word["text"])
                for i, char in enumerate(word["text"]):
                    chars.append(char)
                    starts.append(word["start"] + i * step)
                    ends.append(word["start"] + (i + 1) * step)
                ends[-1] = word["end"]
                last = word["end"]
            return Speech(wav, data["duration"], chars, starts, ends)

        def save(self, path, video, *, before_write):
            before_write()
            file_id = f"video-{video.run_id}-{video.version}"
            video_path(file_id).write_bytes(path.read_bytes())
            log("DRIVE 영상 저장")
            return file_id

        def read(self, video):
            return video_path(video.drive_file_id).read_bytes()

        def schedule(self, *args, **kwargs):
            log("BUFFER 예약")
            return super().schedule(*args, **kwargs)

    class DiskFiles:
        """Keep replay documents in the local Drive directory."""

        def new_file_id(self):
            return f"local-{time.time_ns()}"

        def save_document(self, content, digest, *, kind, folder_id, name, file_id):
            assert sha256(content).hexdigest() == digest
            path = drive_path(file_id)
            path.write_bytes(content)
            meta = json.dumps([kind, folder_id, name], ensure_ascii=False)
            path.with_suffix(".meta").write_text(meta, encoding="utf-8")
            log("DRIVE 저장", kind)

        def read_document(self, *, kind, folder_id, name, file_id):
            path = drive_path(file_id)
            try:
                meta = json.loads(path.with_suffix(".meta").read_text(encoding="utf-8"))
                if meta == [kind, folder_id, name]:
                    return path.read_bytes()
            except FileNotFoundError:
                pass
            raise ManualRequiredError("문서를 찾을 수 없습니다.")

        def check_document(self, digest, **place):
            if sha256(self.read_document(**place)).hexdigest() != digest:
                raise ManualRequiredError("문서 내용이 다릅니다.")

        def read_til(self, file_id, digest, sharing):
            body = drive_path(file_id).read_bytes()
            assert sharing == "ALLOWED" and sha256(body).hexdigest() == digest
            return body.decode("utf-8")

    class Slack:
        def send(self, text):
            log("SLACK 모의 알림")

    class DiskNotion(Notion):
        """Write each change to disk before reporting success."""

        def __init__(self, run_id):
            super().__init__(run_id)
            self.lock = RLock()
            if STORE.exists():
                self.rows = read_object(STORE)

        def _keep(self):
            pending = STORE.with_suffix(".tmp")
            pending.write_text(json.dumps(self.rows, ensure_ascii=False), encoding="utf-8")
            pending.replace(STORE)

        def create(self, database, values, **kwargs):
            with self.lock:
                row = super().create(database, values, **kwargs)
                self._keep()
            log("NOTION 만들기", database)
            return row

        def set_status(self, database, key, column, value, **kwargs):
            with self.lock:
                super().set_status(database, key, column, value, **kwargs)
                self._keep()
            log("NOTION 상태", f"{database} {value}")

        def set_publish_info(self, *args, **kwargs):
            with self.lock:
                super().set_publish_info(*args, **kwargs)
                self._keep()

    async def only_replay_upload(request: Request, user: Annotated[object, Depends(current_user)]):
        if request.method != "POST" or request.url.path != "/uploads":
            return
        form = await request.form()
        files = form.getlist("file")
        file = files[0] if len(files) == 1 else None
        if isinstance(file, UploadFile):
            content = await file.read(MAX_BYTES + 1)
            await file.seek(0)
            if sha256(content).digest() == approved_upload and not form.get("revises"):
                check_topics(form.get("topics"))
                return
        raise HTTPException(
            422, "시연에 준비한 demo/fixtures/upload/til.md 파일 한 개를 올려 주세요."
        )

    product_uploads = server.upload_router

    def upload_router(files):
        router = APIRouter(dependencies=[Depends(only_replay_upload)])
        router.include_router(product_uploads(files))
        return router

    outside = World("demo", DiskNotion("demo"), post=PostResult("SCHEDULED", None))
    LangChainGenerator.generate = generate
    graph_server.DriveFiles = DiskFiles
    graph_server.SlackNotifier = Slack
    graph_server.services_from_env = lambda **_: _services(outside)
    graph_config = graph_server.GraphAppConfig
    graph_server.GraphAppConfig = lambda **kwargs: replace(
        graph_config(**kwargs),
        read_drive_sha256=lambda file_id: sha256(video_path(file_id).read_bytes()).hexdigest(),
    )
    video_node.publishing_channel = lambda: "fake-channel"
    signup_mail.deliver = deliver
    server.upload_router = upload_router
    if not server.WEB.is_dir():
        raise SystemExit(
            "화면을 먼저 준비해 주세요. web 폴더에서 npm ci와 npm run build를 실행하세요."
        )
    log("START")
    server.main()


if __name__ == "__main__":
    main()
