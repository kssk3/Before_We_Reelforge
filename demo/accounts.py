"""Create the two local demo accounts through the real signup flow."""

import os
import secrets
from pathlib import Path

import httpx

from adapters import users

RUN = Path(__file__).resolve().parent / "run"
ORIGIN = "http://localhost:8080"


def password() -> str:
    path = RUN / "password.txt"
    try:
        mode = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        with os.fdopen(os.open(path, mode, 0o600), "w", encoding="utf-8") as file:
            file.write(secrets.token_hex(16) + "\n")
    except FileExistsError:
        pass
    return path.read_text(encoding="utf-8").strip()


def require(response: httpx.Response, step: str) -> httpx.Response:
    if response.is_error:
        raise SystemExit(f"{step}에 실패했어요. HTTP {response.status_code}")
    return response


def main() -> None:
    if os.environ.get("DATABASE_URL") != "postgresql://postgres@127.0.0.1:55472/demo":
        raise SystemExit("demo/start.sh accounts로 실행해 주세요.")
    pw = password()
    existing = {one["email"] for one in users.everyone()}
    for email, role, name in (
        ("leader@example.com", "ADMIN", "시연팀장"),
        ("member@example.com", "USER", "시연팀원"),
    ):
        with httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, trust_env=False) as web:
            if email not in existing:
                require(web.post("/auth/email-code", json={"email": email}), "가입 코드 요청")
                code = (RUN / "mail" / email).read_text(encoding="utf-8")
                require(
                    web.post(
                        "/auth/signup",
                        json={"email": email, "password": pw, "email_code": code},
                    ),
                    "가입",
                )
            sign_in = require(
                web.post("/auth/login", json={"email": email, "password": pw}),
                "로그인",
            )
            # httpx does not send the Secure cookie on localhost HTTP.
            web.headers["Cookie"] = sign_in.headers["set-cookie"].split(";", 1)[0]
            web.cookies.clear()
            account = require(web.get("/auth/me"), "가입 계정 확인").json()
            if account["role"] != role:
                if not users.set_role(account["user_id"], role, code=account["verify_code"]):
                    raise SystemExit("시연 계정 역할을 설정하지 못했어요.")
            if not account["name"]:
                require(web.put("/auth/me/name", json={"name": name}), "이름 설정")
            if require(web.get("/auth/me"), "역할 확인").json()["role"] != role:
                raise SystemExit("시연 계정 역할을 확인하지 못했어요.")
            print(email, role)
    print("시연 계정 비밀번호는 demo/run/password.txt에서 확인하세요.")


if __name__ == "__main__":
    main()
