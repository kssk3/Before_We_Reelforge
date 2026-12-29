#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."

python=.venv/bin/python
container=reelforge-demo
run=demo/run
mode=${1:-serve}
if [[ "$mode" != serve && "$mode" != accounts ]]; then
  printf '%s\n' "사용법: demo/start.sh [accounts]" >&2
  exit 2
fi
if [[ ! -x "$python" ]]; then
  printf '%s\n' "저장소 루트에서 uv sync --locked를 먼저 실행해 주세요." >&2
  exit 1
fi

# Fixture checks run before Docker or the web listener starts.
env -i PATH="$PATH" PYTHON_DOTENV_DISABLED=1 "$python" demo/check.py
if [[ "$mode" == serve ]]; then
  if [[ ! -d web/out ]]; then
    printf '%s\n' "web 폴더에서 npm ci와 npm run build를 먼저 실행해 주세요." >&2
    exit 1
  fi
  mkdir -p "$run"
  # Refuse a same-named container belonging to another checkout.
  owner=$(docker inspect --type container --format '{{index .Config.Labels "reelforge.demo.dir"}}' "$container" 2>/dev/null || true)
  if [[ -n "$owner" ]]; then
    if [[ "$owner" != "$PWD" || ! -s "$run/db-password.txt" ]]; then
      printf '%s\n' "기존 reelforge-demo 컨테이너와 현재 시연 폴더가 일치하지 않아요." >&2
      exit 1
    fi
    docker start "$container" >/dev/null
  else
    if [[ ! -s "$run/db-password.txt" ]]; then
      "$python" -c 'from pathlib import Path; import secrets; Path("demo/run/db-password.txt").write_text(secrets.token_hex(24), encoding="utf-8")'
    fi
    POSTGRES_PASSWORD=$(<"$run/db-password.txt") docker run --pull=never -d \
      --name "$container" --label "reelforge.demo.dir=$PWD" \
      -e POSTGRES_PASSWORD -e POSTGRES_DB=demo -p 127.0.0.1:55472:5432 postgres:16 >/dev/null
  fi
  for ((attempt=0; attempt<30; attempt++)); do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres -d demo >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
  if (( attempt == 30 )); then
    printf '%s\n' "30초 안에 시연 DB가 켜지지 않았어요." >&2
    exit 1
  fi
fi

if [[ ! -s "$run/db-password.txt" ]]; then
  printf '%s\n' "별도 터미널에서 demo/start.sh로 서버를 먼저 켜 주세요." >&2
  exit 1
fi

# Inherit executables and the renderer option. Start with an otherwise empty environment.
replay_env=(
  env -i HOME="$HOME" PATH="$PATH" LANG=ko_KR.UTF-8
  PYTHONPATH=src PYTHON_DOTENV_DISABLED=1 PYTHONDONTWRITEBYTECODE=1
  "DATABASE_URL=postgresql://postgres@127.0.0.1:55472/demo"
  "PGPASSWORD=$(<"$run/db-password.txt")"
  REELFORGE_GRAPH_ENABLED=true "REELFORGE_DATA_DIR=$run/data" 'SCAN_CRON=* * * * *'
  "REMOTION_GL=${REMOTION_GL:-}"
  LLM_PROVIDER=openai LLM_API_KEY=replay-placeholder LLM_MODEL_TERA=tera LLM_MODEL_SOL=sol
  LLM_PROJECT_ID=proj-1 'APPROVED_DESTINATIONS=openai/proj-1,elevenlabs/voice-workspace'
  TTS_API_KEY=replay-placeholder TTS_WORKSPACE=voice-workspace TTS_MODEL_ID=fake
  TTS_VOICE_ID_A=fakeA TTS_VOICE_ID_B=fakeB TTS_VOICE_ID_C=fakeC TTS_VOICE_ID_MS=fakeM
  DRIVE_ROOT_FOLDER_ID=root DRIVE_TIL_RAW_FOLDER_ID=raw DRIVE_TIL_DRAFTS_FOLDER_ID=drafts
  DRIVE_STORYBOARDS_FOLDER_ID=boards "DRIVE_TOKEN_PATH=$run/unused"
  NOTION_DOCUMENTS_DATA_SOURCE_ID=d NOTION_PERSONAS_DATA_SOURCE_ID=p
  NOTION_STORYBOARDS_DATA_SOURCE_ID=s NOTION_PUBLICATIONS_DATA_SOURCE_ID=u
  BUFFER_API_KEY=replay-placeholder BUFFER_ORGANIZATION_ID=fake BUFFER_CHANNEL_ID=fake-channel
)
if [[ "$mode" == accounts ]]; then
  exec "${replay_env[@]}" "$python" demo/accounts.py
fi
"${replay_env[@]}" "$python" -m adapters.migrate
exec "${replay_env[@]}" "$python" demo/serve.py
