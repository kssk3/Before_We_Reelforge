# TIL에서 영상까지 시연하기

## 준비

- 포크의 `demo` 브랜치에서 실행합니다. PostgreSQL 16 이미지, Python·uv, Node.js·npm, ffmpeg·ffprobe가 필요합니다. Docker Desktop을 켜 두세요.
- 개인 채널로 받은 번들은 `demo/fixtures/`에 둡니다. 저장소에 이미 있는 파일을 쓰거나 번들을 갱신할 때는 `git check-ignore demo/fixtures/ demo/run/`으로 두 경로가 모두 무시되는지 먼저 확인하세요. 두 경로 모두 Git에 올리지 않습니다.
- 처음 준비하는 환경에서 아래 명령을 실행합니다. 이후에 파일이나 의존성이 바뀌지 않았다면 다시 빌드할 필요가 없어요.

```bash
uv sync --locked
(cd web && npm ci && npm run build)
(cd remotion && npm ci && npm run build && npx remotion browser ensure)
docker image inspect postgres:16 >/dev/null
(cd demo/fixtures && shasum -a 256 -c SHA256SUMS)
.venv/bin/python demo/check.py
```

## 시작

저장소 루트에서 한 터미널에 서버를 켭니다. macOS에서 `angle`이 동작하는 것을 확인한 환경 기준입니다. 서버를 시작하면 로컬 PostgreSQL과 1분마다 동작하는 시연 스케줄러가 함께 준비됩니다.

```bash
REMOTION_GL=angle demo/start.sh
```

터미널에 `Uvicorn running on http://localhost:8080`이 나오면 다른 터미널에서 시연 계정을 만듭니다.

```bash
demo/start.sh accounts
```

`demo/run/password.txt`에 있는 비밀번호로 두 계정에 로그인합니다. 팀원과 팀장을 같은 브라우저 프로필의 탭 두 개에서 열면 로그인 쿠키를 공유하므로 일반 창과 시크릿 창처럼 쿠키가 분리된 창을 쓰세요. 비밀번호를 읽는 화면은 녹화에서 빼세요.

## 시연 순서

1. 팀원 `member@example.com`으로 로그인하고 **TIL 올리기**에서 `demo/fixtures/upload/til.md`를 고릅니다. 새 질문에 `토스 사일로에서는 누가 어떻게 결정을 내리나요?`를 입력하고 등록 대주제로 `agent-design`을 고릅니다.
2. **보내도 돼요**를 고르고 확인 상자에 체크한 뒤 **올리기**를 누릅니다. **1개 중 1개를 저장했어요**가 보이면 업로드가 끝났습니다. 시연 데이터는 저장된 결과로 처리합니다.
3. 팀장 `leader@example.com`으로 로그인하고 **TIL 확인**을 엽니다. 다음 정제 실행을 기다렸다가 **목록 다시 불러오기**를 누릅니다. **원문과 정제본 보기**에서 내용을 확인하고 **네, 이 TIL을 써요** → **승인하기**를 누릅니다.
4. **콘티 고르기**에서 돌돌이·이음·수성 콘티를 확인합니다. **수성**의 **이 콘티 고르기**를 선택하고 **이 콘티로 영상 만들기**를 누릅니다. 음성은 수성 콘티에만 준비돼 있어요.
5. **영상 확인**에서 목록을 다시 불러옵니다. 영상이 준비되면 재생을 눌러 화면과 소리를 확인합니다.
6. 게시 시점에서 **5분 뒤**를 고르고 **승인하기**를 누릅니다. **승인했고, 게시를 예약했어요.**가 보이면 시연이 끝났습니다.

## 말할 내용

> AI 답변과 음성은 미리 저장한 실제 결과를 재생하고, 콘티 점수와 외부 저장·게시는 시연용입니다.

이음과 수성의 점수가 같아서 팀장이 **콘티 고르기**에서 하나를 선택합니다. 게시 예약은 시연 환경 안에만 기록합니다.

## 문제가 생기면

1. 다음 정제 실행이 돌아올 때까지 약 1분 기다린 뒤 해당 화면에서 **목록 다시 불러오기**를 누릅니다. 이미 보낸 승인 버튼을 연달아 누르지 마세요.
2. 작업이 이어지지 않거나 렌더가 길어지면, 리허설에서 미리 만들어 둔 **영상 확인** 대기 상태로 전환해 재생합니다.
3. 대기 영상에 접근할 수 없으면 로컬 플레이어에서 `demo/fixtures/suseong-video.mp4`를 엽니다.

재시작 실습에서는 서버 터미널에서 `Ctrl+C`를 한 번 누르고 종료 로그를 확인한 뒤, 같은 터미널에서 `REMOTION_GL=angle demo/start.sh`를 다시 실행하세요. 이때는 컨테이너와 `demo/run/`을 보존합니다.

리허설을 빈 상태에서 다시 시작할 때는 먼저 필요한 녹화와 실행 결과를 비공개 위치에 보관하세요. 서버를 종료한 뒤 아래 명령으로 이 폴더에 연결된 시연 DB와 실행 결과를 지웁니다. 같은 TIL은 기존 상태에서 한 번 더 처리되지 않아요.

```bash
test "$(docker inspect --type container --format '{{index .Config.Labels "reelforge.demo.dir"}}' reelforge-demo)" = "$PWD" \
  && docker rm --force --volumes reelforge-demo \
  && rm -rf demo/run
```

**시작** 단계부터 다시 진행하세요.

강제 종료나 전원 차단으로 콘티 생성이 끊긴 경우에는 자동 복구를 보장하지 않아요. 다음 정제 실행은 재시도 가능한 실패만 이어 가요. 한 번 새로 불러와도 콘티가 없으면 예비 영상으로 전환하세요.

## 끝내기

서버 터미널에서 `Ctrl+C`를 누르고 `docker stop reelforge-demo`로 시연 DB를 멈춥니다. 예비 실행을 남겨 둘 때는 DB 컨테이너와 `demo/run/`을 한 쌍으로 보존하세요.
