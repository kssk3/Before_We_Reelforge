# Demo Fork: TIL Upload to Video — Parallel Codex Plan

> **For agentic workers:** execute one lane per Codex session, task by task. Steps use checkbox (`- [ ]`) syntax for tracking. Read "Global Constraints" and your own lane; you do not need the other lanes.

**Goal:** On 2026-12-30, show the real product UI going from TIL upload to a finished, playable video, from a fork, in a separate environment.

**Architecture:** The demo runs the real server, UI, graph, PostgreSQL and Remotion render. A `demo/` kit replaces only the outside services: it replays saved AI answers and saved voices, and keeps Drive, Notion, Buffer and Slack local. Three independent lanes change product code or add the kit; a coordinator merges them and rehearses.

**Tech Stack:** Python 3.15 / uv, FastAPI, LangGraph, PostgreSQL 16, Next.js, Remotion 4.0.551, ffmpeg.

**Spec:** the user request of 2026-12-29 and the measured results in `docs/e2e-til-to-video.md` (untracked in the source checkout; its relevant facts are repeated here).

**Status:** confirmed by the user on 2026-12-29 as REPLAY only. No real AI call. Run Lanes A, B and C. **Lane D and the LIVE section are deferred**; do not start them without a new decision.

## What is known at base `426be12`

| Fact | Evidence |
|---|---|
| Upload → H00 → 3 storyboards → H01 → voice → render → H02 → `SCHEDULED` completes | Run on 2026-12-29 with replayed AI and voices, invented E01 scores, fake services |
| A 74.5 s video takes 879 s with `gl: "swangle"`, 46 s with `gl: "angle"` | Measured on one 10-core Mac; SSIM 0.99 over the first 20 s |
| Raising render concurrency to 8 did not help | One short measurement each |
| H00 approval blocks until P04/E01 end, and a later failure shows "저장됐는지 알 수 없어요" | Observed |
| **No storyboard scored by the real evaluator has reached video through the graph** | Real runs stopped earlier; the existing real video bypassed the evaluation release |

The last row decides the demo mode: **REPLAY is the demo. LIVE is optional and never the only option.**

## Global Constraints

- The source repository is **public**, so its fork is public. Never commit or push: AI answers, original TILs, voices, videos, `.env`, passwords, tokens. They live only in `demo/fixtures/` and `demo/run/`, which are git-ignored.
- Work only in the fork. Never push to, open a PR against, or comment on `766min/Before_We_Reelforge`. `gh pr create` in a fork targets upstream by default, so run `gh repo set-default <your-account>/Before_We_Reelforge` first.
- Do not write issue numbers (`#48`, `BEF-42`) in fork commit messages.
- REPLAY makes no external calls. `demo/serve.py` must block every non-local connection from the server process.
- Say during the demo that AI answers and voices are saved results and that storyboard scores are sample values.
- Keep user-visible copy in Korean, in the existing `-요` tone. Use the exact strings below.
- TDD: failing test, minimal code, passing test, commit. No unrelated refactoring.
- No `Co-Authored-By` or "Generated with" lines.

## Lanes and ownership

| Lane | Tasks | Needed for the demo | Branch | WRITE SET |
|---|---|---|---|---|
| **A. Demo kit** | 1, 2 | **Must** | `demo-kit` | `demo/**`, `.gitignore` |
| **B. Render** | 3, 4 | **Must** (Task 4: should) | `demo-render` | `remotion/render.mjs`, `remotion/src/Board.tsx`, `remotion/src/split.ts`, `remotion/test/split.test.mjs`, `src/adapters/video.py`, `tests/adapters/test_video.py` |
| **C. TIL approval** | 5, 6 | **Should** | `demo-approval` | `src/reelforge/adoption_api.py`, `web/app/adoptions.tsx`, `tests/test_adoption_api.py`, `tests/test_runs.py`, `tests/test_server_wiring.py`, `tests/test_graph_server.py`, `web/test/adoptions.test.tsx` |
| **D. Rejection reasons** | 7, 8 | **LIVE only** | `demo-retry` | `src/storyboard/generate.py`, `src/storyboard/pilot.py`, `src/reelforge/refine_node.py`, `tests/storyboard/test_generate.py`, `tests/storyboard/test_storyboard.py`, `tests/test_refine_node.py` |

The write sets do not overlap, so Lanes A, B and C run at once. **If time runs short, drop Task 4 first, then C.** A and Task 3 are enough for a demo.

Every lane shares this contract:

```
OWNER:      Codex, one session per lane
REASON:     the user assigned the demo implementation to Codex in the fork
WRITE SET:  the lane's row above, nothing else
FORBIDDEN:  .claude/**, CLAUDE.md, AGENTS.md, .github/**, other lanes' files, the upstream repository
REVIEWER:   a separate reviewer session on the merged demo branch (Task 9), then the user
HANDOFF:    changed files, commands run with results, checks skipped and why, open risks
SYMLINKS:   none
```

## Review Focus

1. The demo machine has no usable GPU: the render must still finish with the default. Pinned in Task 3.
2. The presenter clicks approve twice or refreshes mid-run: one run, one answer. Pinned in Task 5.
3. The server restarts mid-demo: saved storyboards and rows must still match. Pinned in Task 1.
4. A fixture is missing or the wrong TIL is uploaded: fail with a clear message before the audience sees a half-run. Pinned in Task 1.
5. A private fixture is staged by accident. Pinned in Task 1.

---

## Task 0: Fork and baseline (coordinator, before any lane)

- [ ] **Step 1:** The user creates the fork and approves that it is public. Clone it, then set the default repository as above.
- [ ] **Step 2:** `git switch -c demo 426be12`. Newer upstream work, including PRs 304 and 305, is out of scope so the base matches the run that worked.
- [ ] **Step 3:** Receive `demo-fixtures.tar.gz` by a private channel. Guard first, then unpack and verify:

```bash
printf 'demo/fixtures/\ndemo/run/\n' >> .git/info/exclude
mkdir -p demo/fixtures && tar -xzf <path>/demo-fixtures.tar.gz -C demo/fixtures
git check-ignore demo/fixtures/upload/til.md
(cd demo/fixtures && shasum -a 256 -c SHA256SUMS)
```

  On Linux without `shasum`, use `sha256sum -c SHA256SUMS`. A new worktree does not contain ignored files: after Step 6, copy `demo/fixtures` into the `demo-kit` worktree. Copy `bench-timeline.json` and `bench.mjs` into the `demo-render` worktree at the same path. Lane C needs nothing.
- [ ] **Step 4:** Copy this file (`PLAN.md` in the private bundle) to `docs/superpowers/plans/2026-12-29-demo-fork-parallel.md` in the fork, commit it to `demo`, and push `demo`.
- [ ] **Step 5:** Install and build:

```bash
uv sync --locked
(cd web && npm ci && npm run build)
(cd remotion && npm ci && npm run build && npx remotion browser ensure)
ffmpeg -version && ffprobe -version
```

- [ ] **Step 6:** Create one worktree per lane from `demo`: `git worktree add -b demo-kit ../demo-kit demo`, and the same for `demo-render` and `demo-approval`. Each worktree needs its own `uv sync`; run `npm ci` in `web` or `remotion` only where the lane uses it.
- [ ] **Step 7:** Start the lanes with the prompts at the end of this file.

**Private bundle.** `RUN=46ebcd1a15a2d6a9a24367a28f7c632d`. Paths are inside `demo/fixtures/`.

| Path | Content |
|---|---|
| `graph-data-2/til/$RUN.json`, `$RUN.1.review.json` | refined TIL and its review |
| `graph-data-2/storyboards/$RUN-{doldori,ieum,suseong}@1.json` | three storyboards |
| `video-demo/$RUN/voice-v001/` | eight voices with timings (수성 only) |
| `upload/til.md` | the TIL to upload |
| `serve.py`, `start.sh`, `accounts.py` | the scripts that completed the 2026-12-29 run; reference for Lane A |
| `bench-timeline.json` | render input of the real 74.5 s video, for Task 3 Step 4 and Task 4 Step 4 |
| `bench.mjs` | the 80-frame benchmark used on 2026-12-29, already adjusted to this location |
| `suseong-video.mp4` | finished video, in case the render fails on stage |

---

## Lane A — Demo kit

### Task 1: One command that serves the replay demo

**Files:** Create `demo/serve.py`, `demo/start.sh`, `demo/accounts.py`, `demo/check.py`, `demo/test_check.py`; modify `.gitignore`.

**Interfaces:**
- Consumes: `demo/fixtures/**`; `tests/test_production_pipeline.py` (`Notion`, `Outside`, `_services`), as the reference harness already does.
- Produces: `demo/start.sh` serving `http://localhost:8080`; `demo/check.py` with `problems(fixtures: Path) -> list[str]`, which prints one line per problem and exits 1 if there are any.

- [ ] **Step 1:** Add `demo/fixtures/` and `demo/run/` to `.gitignore`. Verify: `git check-ignore demo/fixtures demo/run` prints both.
- [ ] **Step 2: Write the failing tests** in `demo/test_check.py`, with small made-up files in `tmp_path`:
  - `test_complete_fixtures_have_no_problem`: `problems(...) == []`
  - `test_missing_voice_is_named`: removing `005.wav` gives one message that contains `005.wav`
  - `test_every_narration_has_a_voice`: a 수성 narration with no matching voice words gives one message with the scene number and **not** the narration text
- [ ] **Step 3:** Run `PYTHONPATH=src uv run pytest demo/test_check.py -q`. Expected: fails on the missing module.
- [ ] **Step 4:** Implement `problems`. Match voices as the harness does: join the `words[].text` values with spaces and compare with `" ".join(narration.split())`. Rerun; expected: pass.
- [ ] **Step 5:** Port `demo/fixtures/serve.py` to `demo/serve.py`. Keep its behavior and change only:
  - repository root is `Path(__file__).resolve().parents[1]`, fixtures are `demo/fixtures`, output is `demo/run`
  - it calls `problems` first and exits before opening the port if there are any
  - keep the outbound guard, the file-backed Notion and the file-backed Drive, so a restart keeps its rows
  - keep the scores `suseong 95, ieum 95, doldori 88`. The tie is deliberate: it opens the storyboard choice screen
- [ ] **Step 6:** Port `demo/fixtures/start.sh`. Keep `env -i`, `PYTHON_DOTENV_DISABLED=1` and fake values only. Set `SCAN_CRON="* * * * *"`, pass `REMOTION_GL` through, and use this throwaway database:

```bash
docker run -d --name reelforge-demo -e POSTGRES_PASSWORD="${DEMO_DB_PASSWORD:?}" -e POSTGRES_DB=demo -p 127.0.0.1:55472:5432 postgres:16
```

  With this cron an upload should start, and a retryable failure resume, within about a minute without a new button. The expression is accepted by the scheduler, but a full run on it has not been tried; Step 8 is the first check. This is safe only because REPLAY costs nothing. **Never use it with a real key.**
- [ ] **Step 7:** Port `demo/fixtures/accounts.py`. It creates `leader@example.com` (팀장) and `member@example.com` (팀원), and writes a generated password to `demo/run/password.txt` without printing it.
- [ ] **Step 8: Verify by hand.** Upload `demo/fixtures/upload/til.md` as the member with the question `토스 사일로에서는 누가 어떻게 결정을 내리나요?` and topic `agent-design`. Within two minutes the leader sees it in "TIL 확인". Restart the server, approve, and confirm three storyboards appear in "콘티 고르기". Then confirm `grep -c BLOCKED demo/run/events.log` prints `0`.
- [ ] **Step 9:** Run `git status --short`; no fixture or run file may appear. Commit: `feat: add replay demo kit`.

### Task 2: Runbook and fallback

**Files:** Create `demo/README.md` (Korean, for the presenter).

- [ ] **Step 1:** Write these sections: 준비, 시작, 시연 순서, 말할 내용, 문제가 생기면, 끝내기. Include:
  - the click path: 팀원 업로드 → 팀장 TIL 확인 → 승인 → 콘티 고르기에서 **수성** 선택 → 영상 확인 → 재생 → 승인. Only 수성 has saved voices
  - the disclosure sentence: `AI 답변과 음성은 미리 저장한 실제 결과를 재생하고, 콘티 점수와 외부 저장·게시는 시연용입니다.`
  - reset: stop the server, remove `demo/run` and the `reelforge-demo` container, then start again. Reset between rehearsals, because an identical TIL is not produced twice
  - fallback order: retry on the next minute → a pre-rendered run waiting at "영상 확인" → `demo/fixtures/suseong-video.mp4`
- [ ] **Step 2:** Follow the runbook from an empty state and fix every step that did not work as written. Commit: `docs: add demo runbook`.

---

## Lane B — Render

### Task 3: Choose the renderer by environment variable

**Files:** Modify `remotion/render.mjs`, `src/adapters/video.py` (`_ENV`); test `tests/adapters/test_video.py`.

**Interfaces:** Produces `REMOTION_GL`: unset or empty means `swangle`; allowed values `swangle`, `angle`, `angle-egl`, `vulkan`.

- [ ] **Step 1: Write the failing test** `test_renderer_choice_reaches_node`: with `REMOTION_GL=angle` and `LLM_API_KEY=<dummy>` set, the environment passed to `node` contains `REMOTION_GL == "angle"` and has no `LLM_API_KEY`. Reuse the file's existing fake `node` runner.
- [ ] **Step 2:** Run `uv run pytest tests/adapters/test_video.py -q`. Expected: the new test fails.
- [ ] **Step 3:** Add `"REMOTION_GL"` to `_ENV`. In `render.mjs`, use the variable for `chromiumOptions.gl`; an unknown value exits 1 before rendering. Rerun; expected: pass.
- [ ] **Step 4: Measure on the demo machine.** Using `bench-timeline.json`, render the same 80 frames (`frameRange: [300, 379]`) once with `swangle` and once per GPU value that suits the OS: `angle` on macOS and Windows; `angle-egl`, then `vulkan` on Linux. Record seconds and look at one frame from each. Choose the fastest that looks the same. If none works, keep `swangle` and tell the coordinator: the demo then needs a pre-rendered run.
- [ ] **Step 5:** Commit: `feat: select the Remotion renderer by environment`. Report the chosen value.

### Task 4: Emphasize results written with an arrow

In the saved storyboard all three comparison scenes use `이름 → 결과`, but `Board.tsx` splits only on `": "`, so the result is never enlarged.

**Files:** Create `remotion/src/split.ts`, `remotion/test/split.test.mjs`; modify `remotion/src/Board.tsx`.

**Interfaces:** Produces `split(text: string): { name: string; result: string }` (current behavior) and `splitSide(text: string): { name: string; result: string }`, used only by `Pair`. `Flow` keeps `split`, because an arrow inside a flow step can be part of the step.

- [ ] **Step 1: Write the failing tests:**

```js
assert.deepEqual(splitSide("컨테이너 삭제: 없어짐"), { name: "컨테이너 삭제", result: "없어짐" });
assert.deepEqual(splitSide("제품 전체 → PO가 DRI"), { name: "제품 전체", result: "PO가 DRI" });
assert.deepEqual(splitSide("A → B: C"), { name: "A → B", result: "C" }); // the colon wins
assert.deepEqual(splitSide("결과 없음"), { name: "결과 없음", result: "" });
assert.deepEqual(split("A → B"), { name: "A → B", result: "" });
```

- [ ] **Step 2:** Run `npm test` in `remotion`. Expected: fails on the missing module.
- [ ] **Step 3:** Move `split` to `split.ts`, add `splitSide`, use it in `Pair`. Run `npm test && npm run build`; expected: pass.
- [ ] **Step 4:** Render stills of the three comparison scenes (scenes 4, 5 and 7) and check that no text is clipped at the larger size. Scene 7 has the longest text. If it does not fit, revert this task rather than editing the saved storyboard.
- [ ] **Step 5:** Commit: `fix: emphasize comparison results written with arrows`.

---

## Lane C — TIL approval

### Task 5: Answer as soon as the approval is saved

**Files:** Modify `src/reelforge/adoption_api.py`; test `tests/test_adoption_api.py`. Update the exact-response assertions in `tests/test_runs.py`, `tests/test_server_wiring.py` and `tests/test_graph_server.py`.

**Interfaces:**
- Consumes: `runs.answer`, `run_views.open_to_read`, `waiting.WAIT_SECONDS` (3).
- Produces: `POST /admin/til-adoptions/{run_id}` → `{"run_status": RunStatus, "working": bool}`.

Run `answer` in a non-daemon thread and decide in this order:

| Situation | Response |
|---|---|
| The worker raised `StaleAnswerError` / `RunNotFoundError` / `HTTPException` | 409 / 404 / the same error, as today |
| The worker finished | 200, `working: false` |
| The worker failed otherwise, and this answer is in the checkpoint | 200, `working: false`, the saved status; log the error type only |
| The worker failed otherwise, and it is not | raise the original error, as today |
| Still running after `WAIT_SECONDS`, and this answer is in the checkpoint | 200, `working: true` |
| Still running, not saved yet | keep waiting; never claim it was saved |

"This answer" means an entry in `State["answers"]` with `stage == "H00"`, `target == request_id`, and the same `answered_by`, `decision` and `feedback`. Read the pinned checkpoint, as `Waiting._read` in `src/reelforge/waiting.py` does, so an unsaved answer is not mistaken for a saved one.

- [ ] **Step 1: Write the failing tests.** Replace `answer` and the checkpoint read, set `WAIT_SECONDS` to `0.01`, and hold the worker with an `Event`:
  - `test_slow_work_answers_once_the_reply_is_saved`: 200 and `working is True` while the worker is still held
  - `test_slow_work_is_not_reported_before_it_is_saved`: the request does not return while the checkpoint has no answer; it returns once the answer appears
  - `test_failure_after_saving_reports_the_saved_status`: the worker raises `RetryableError("private")`, the answer is saved → 200, `{"run_status": "FAILED", "working": False}`, and `private` is in neither the response nor the log
  - `test_failure_before_saving_is_still_an_error`: same error, not saved → 503
  - `test_second_approval_is_a_conflict`: `StaleAnswerError` → 409 even though the first answer is saved
- [ ] **Step 2:** Run `uv run pytest tests/test_adoption_api.py -q`. Expected: the new tests fail.
- [ ] **Step 3:** Implement; rerun; expected: pass.
- [ ] **Step 4:** Add `"working": False` to the exact assertions in the three other files. In `test_schedule_and_every_answer_use_the_same_graph`, do not assume the work ends within 3 s: accept either `working` value, then wait with the test's `settled("/admin/selections")`.
- [ ] **Step 5:** Those tests need PostgreSQL and are skipped without `CI`. Run them against a throwaway database, never the demo one:

```bash
docker run -d --name reelforge-demo-test -e POSTGRES_PASSWORD="${TEST_DB_PASSWORD:?}" -e POSTGRES_DB=test -p 127.0.0.1:55473:5432 postgres:16
CI=1 DATABASE_URL=postgresql://postgres:${TEST_DB_PASSWORD:?}@127.0.0.1:55473/test uv run pytest tests/test_adoption_api.py tests/test_runs.py tests/test_server_wiring.py tests/test_graph_server.py -q
```

- [ ] **Step 6:** Commit: `fix: acknowledge TIL approval once it is saved`.

### Task 6: Tell the approver what happens next

**Files:** Modify `web/app/adoptions.tsx`; test `web/test/adoptions.test.tsx`.

**Interfaces:** Consumes `working` from Task 5. This restores the existing asynchronous-answer pattern; it adds no new layout.

- [ ] **Step 1: Write the failing test:** a reply of `{ run_status: "DRAFT", working: true }` to an approval shows the text below as a normal notice (`error: false`) and removes the form.

  `승인했어요. 콘티를 만들고 있어요. 다 되면 콘티 고르기나 영상 확인에 나와요.`

  For a rejection with `working: true`, show `반려했어요. 작업을 마무리하고 있어요.`
- [ ] **Step 2:** Run `npm test` in `web`; expected: fails. Implement in `send`, checking `working` before `DONE`. Rerun `npm test && npm run build`; expected: pass.
- [ ] **Step 3:** Commit: `fix: show that storyboards are being made after approval`.

---

## Lane D — Rejection reasons (LIVE only)

REPLAY never triggers this code. Skip the lane if LIVE is not planned.

### Task 7: Storyboard retries say why the last answer was rejected

**Files:** Modify `src/storyboard/generate.py` (retry loop), `src/storyboard/pilot.py` (`_summary`); test `tests/storyboard/test_generate.py`, `tests/storyboard/test_storyboard.py`.

The transmission check accepts only fixed JSON keys after `## 입력`, so the reason goes **before** that marker, in the instruction part. That makes it trusted text: it must never contain a value or key name invented by the AI, because an instruction hidden in a TIL could travel through it.

- [ ] **Step 1: Write the failing tests:**
  - `test_unknown_field_name_is_not_in_the_error`: output with an extra key `비밀문장` raises `RetryableError` without that text
  - `test_rejection_reason_is_sent_with_the_next_call`: replies `"{"`, then `OUTPUT`. The second prompt's `.instructions` contains `## 앞선 답이 거절된 이유` and `콘티 형식 오류`; its `.data` equals the first prompt's
  - `test_connection_failure_adds_no_reason`: replies `RETRYABLE`, then `OUTPUT` → both prompts are equal
  - `test_reason_survives_a_connection_failure`: `"{"`, `RETRYABLE`, `OUTPUT` → the third prompt still has the reason
  - `test_changed_prompt_is_checked_again`: `may_send` receives each prompt exactly as sent; `False` on the second call stops with `FatalError` after one AI call
- [ ] **Step 2:** Run `uv run pytest tests/storyboard -q`; expected: they fail.
- [ ] **Step 3:** Implement. In `_summary`, drop the last location part for `extra_forbidden`. In the loop, separate `llm.generate` from `parse_output`; only a `parse_output` failure sets the reason. Insert this after `prompt.text`:

```
## 앞선 답이 거절된 이유

{reason}

위 문제를 고쳐 JSON 전체를 처음부터 다시 쓴다.
```

  `MAX_CALLS` and `technical_retry_count` keep their meaning. Update `test_technical_failure_is_retried`: only the `RETRYABLE` case still expects three identical prompts.
- [ ] **Step 4:** Run `uv run pytest tests/storyboard tests/test_storyboard_node.py tests/test_storyboard_preflight.py -q`; expected: pass. Commit: `fix: tell the writer why a storyboard was rejected`.

### Task 8: TIL refinement retries with the reason

P01 calls the AI once per run today. This raises the maximum to three calls, only for rejected answers.

**Files:** Modify `src/reelforge/refine_node.py` (`RefineNode._ask`); test `tests/test_refine_node.py`.

**Interfaces:** Produces `MAX_ANSWERS = 3` in `refine_node.py`.

- [ ] **Step 1: Write the failing tests:**
  - `test_rejected_draft_is_rewritten_with_the_reason`: first answer has `first_line=5`, second is valid → two calls; the second prompt has `## 앞선 답이 거절된 이유` before `## 입력`; the JSON after it is unchanged
  - `test_permission_is_checked_before_every_call`: sharing withdrawn after the first answer → `ManualRequiredError`, one AI call
  - `test_connection_failure_is_not_retried_here`: `generate` raises `RetryableError` → one call, as today
  - `test_wrong_question_is_asked_again`: a different question, then the registered one → the draft is accepted
- [ ] **Step 2:** Run `uv run pytest tests/test_refine_node.py -q`; expected: they fail.
- [ ] **Step 3:** Loop up to `MAX_ANSWERS` over prompt, `self.check`, `batch_passed`, `rewrite.may_send`, `generate`, `parse_answer`. Take a new `started` time each round, because a check older than the call is rejected. The wrong-question reason is `등록한 학습 질문과 다른 질문으로 정제했습니다.`; after the last attempt it still raises `ManualRequiredError`. Use the same reason block as Task 7.
- [ ] **Step 4:** Existing tests that expect one call for a repeatedly bad answer now expect three. Run the file with and without a throwaway database, as in Task 5. Commit: `fix: rewrite a rejected TIL draft with the reason`.

---

## Task 9: Merge and rehearse (coordinator)

- [ ] **Step 1:** Merge finished lanes into `demo` in the order B, A, C. If a merge conflicts, a lane left its write set: stop and check why.
- [ ] **Step 2:** Run these in parallel, then the database tests from Task 5:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -q
(cd web && npm test && npm run build)
(cd remotion && npm run build)
```

- [ ] **Step 3:** Start a separate reviewer session, read-only, on `git diff 426be12...demo`. Ask for bugs, private data in the diff, and gaps against "Review Focus". Fix confirmed findings and have the fixes checked once.
- [ ] **Step 4: Rehearsal 1**, from an empty state, following `demo/README.md` exactly, with the `REMOTION_GL` value from Task 3. Pass when all of these hold:
  - every answer is given in the UI, and approval responds within about 3 s
  - the video is 1080×1920 at 30 fps, about 74 s, and plays with sound in "영상 확인"
  - the final notice is `승인했고, 게시를 예약했어요.`
  - `demo/run/events.log` has no `BLOCKED` line
- [ ] **Step 5: Rehearsal 2:** restart the server once during storyboard creation; the run must still finish. Record wall time per stage in `demo/README.md`.
- [ ] **Step 6:** Prepare the stage: reset, make one run that waits at "영상 확인" as a backup, and capture a screen recording of a full successful run. That recording is the demo video if anything fails live.
- [ ] **Step 7:** Freeze: tag `demo-2026-12-30`; no code changes after rehearsal 2 passes.

## Optional: LIVE with real OpenAI and ElevenLabs

Start only after rehearsal 2 passes, Lane D is merged, and the user approves the spend and confirms the TIL may be sent.

- The user enters the keys in the environment. Agents never read or print them.
- Keep Drive, Notion, Buffer and Slack local. Allow outbound traffic only to the two providers.
- Start each run once. Do not use the every-minute cron: it would repeat paid failures.
- Real E01 scoring has not released a storyboard to video yet. Stop at that point if it happens again; do not bypass the evaluation and call it a full run.

## Prompts for the Codex sessions

Open each session in its lane's worktree. Replace `<X>` and `<tasks>`: A = 1, 2 · B = 3, 4 · C = 5, 6.

```
Read docs/superpowers/plans/2026-12-29-demo-fork-parallel.md. Implement Lane <X> (Tasks <tasks>) only.
Follow Global Constraints and the shared contract. Edit only your WRITE SET; if you need another file, stop and report it.
Work test-first and commit after each task on this branch. Do not push, merge, open a PR, or call external services.
Finish with: changed files, commands run and their results, skipped checks with reasons, and open risks.
```

Coordinator session, in the `demo` checkout:

```
Read docs/superpowers/plans/2026-12-29-demo-fork-parallel.md. You own Task 9.
Verify each lane's report against its diff and test results before merging. Do not implement lane work yourself.
Push only to the fork, and only after checking that no fixture, run output or secret is in the diff.
```
