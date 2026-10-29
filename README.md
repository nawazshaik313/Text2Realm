# text2video-local: Study Video Generator

**Type a topic, or drop in a PDF chapter or a screenshot of your notes, and get a narrated, animated, subtitled MP4 (and GIF).**
It works for primary school, CBSE/State-board Class 10, PU / Class 11-12, B.E./B.Tech, and general audiences.

```
 topic / PDF / screenshots
        │
        ▼
 ┌────────────┐  ┌─────────────┐  ┌──────────────┐  ┌──────────────┐  ┌────────────┐  ┌──────────┐  ┌──────────┐
 │ 0. Reader  │─▶│ 1. Story    │─▶│ 2. Reviewer  │─▶│ 3. Scene     │─▶│ 4. Voice   │─▶│ 5. Anim. │─▶│ 6. FFmpeg│─▶ MP4 + GIF
 │ PDF text,  │  │    agent    │  │ (fact / gap  │  │    agent     │  │ Kokoro TTS │  │ engine   │  │ mux, srt │
 │ OCR, figs  │  │             │  │  check)      │  │ (per scene)  │  │            │  │ 2D       │  │ music    │
 └────────────┘  └─────────────┘  └──────────────┘  └──────────────┘  └────────────┘  └──────────┘  └──────────┘
                        ▲                                  ▲
                        └──── every LLM step: Qwen first → quality gate → self-fix → Claude fallback ────┘
```

| Stage | Tool | Runs where |
|---|---|---|
| Reading PDFs / screenshots | PyMuPDF (text + figures), Tesseract OCR or a local vision model (`qwen2.5vl`), Claude vision as a fallback | local (fallback: cloud) |
| Script and scene planning | **Qwen3 8B via Ollama** first. **Claude API** takes over only when Qwen's output is invalid or weak | local (+ optional cloud) |
| Voice | Kokoro-82M (offline), or macOS `say` | local |
| Animation | custom 2D engine: 16 backgrounds, 70 icons, jointed characters, **20 element types** (incl. realistic organ diagrams) | local |
| Output | FFmpeg: H.264 MP4 with AAC audio and a subtitle track, plus an optional GIF | local |

---

## 1. Setup (macOS, one time)

```bash
brew install python@3.12 ffmpeg ollama tesseract   # tesseract = OCR for screenshots/scanned PDFs
ollama serve                                   # or just open the Ollama app
ollama pull qwen3:8b                           # main script writer (~5 GB)
ollama pull qwen2.5vl:7b                       # optional: better at reading screenshots and formulas (~6 GB)

cd text2video-local
python3.12 -m venv .venv && source .venv/bin/activate   # use 3.12: not every dependency ships wheels for 3.13/3.14 yet
pip install -r requirements.txt
python download_models.py                      # Kokoro voice (~340 MB)

# optional: automatic Claude fallback + fact check
export ANTHROPIC_API_KEY=sk-ant-...            # from console.anthropic.com (pay-as-you-go)
```

### Apple Silicon notes (tested on a Mac mini M4, 16 GB, macOS, Python 3.12.0)

- Everything runs natively on arm64: `onnxruntime` (Kokoro voice), PyMuPDF, Pillow and matplotlib install as wheels, with no
  compiler needed. No packages had to be pinned.
- 16 GB is enough: `qwen3:8b` uses about 5–6 GB while planning and is idle while the video renders.
- Speed on an M4: qwen3:8b generates about 17 tokens/s, so a story takes 20–30 s and each scene 5–10 s. Planning a
  60–75 s video takes 1–3 minutes, and rendering it at 720p takes 10–30 s (`--draft` is faster).
- Python 3.12 from python.org (`/usr/local/bin/python3.12`) or Homebrew (`/opt/homebrew/bin/python3.12`) both work.
- **Several macOS users on one Mac:** Homebrew belongs to the user who installed it. If `brew install` says
  `/opt/homebrew is not writable`, install as that user (`sudo -u <brew-owner> -i brew install tesseract`) or ask them to.
- Symbols that Arial does not have (∝, ⇒ ...) are drawn with Arial Unicode automatically. Set `T2V_FONT_UNICODE` to use another font.

Check that it works without any LLM:

```bash
python run.py --plan examples/cbse10_ohms_law.json
```

## 2. Make videos

**Web UI:** `streamlit run app.py`. Pick the audience, type a topic and/or upload PDFs or screenshots, then click Generate.

**Command line**

```bash
# topic only
python run.py "Ohm's law with a numerical example" --audience cbse10
python run.py "Projectile motion" --audience pu --gif
python run.py "Backpropagation in neural networks" --audience be
python run.py "Why do we have seasons?" --audience school

# from study material
python run.py --input chapter11.pdf --audience cbse10                       # a whole textbook chapter
python run.py "Explain this derivation" --input photo_of_notes.jpg --audience pu
python run.py --input slides.pptx --input extra_notes.png --audience be --vision-model qwen2.5vl:7b

# control
python run.py "Photosynthesis" --audience cbse10 --plan-only                # write plan.json, check it, edit it
python preview.py output/plan.json                                          # still image of each scene
python run.py --plan output/plan.json                                       # render the edited plan
```

| Flag | Meaning |
|---|---|
| `--audience` | `primary`, `school`, `cbse10`, `pu`, `be`, `college`, `general`, or free text like `"class 9 ICSE students"` |
| `--input/-i` | PDF, PNG/JPG screenshot or photo, DOCX, PPTX, TXT (repeatable) |
| `--duration` | seconds. `0` uses the audience preset (CBSE10 60 s, PU and B.E. 75 s ...) |
| `--quiz on/off` | end with an MCQ (on by default for school, CBSE10 and PU) |
| `--fallback auto/none` | `auto` = use Claude when Qwen fails (needs `ANTHROPIC_API_KEY`) |
| `--review auto/on/off` | teacher-style fact, gap and level check of the script (auto = by Claude when a key is set) |
| `--vision-model` | Ollama vision model used to read screenshots |
| `--gif` | also write `video.gif` (10 fps, 640 px, first 60 s) |
| `--draft`, `--resolution 1080`, `--voice am_michael`, `--lang hi --voice hf_alpha --language Hindi` | quality, voice and language |

## 3. How "Qwen first, Claude if wrong" works

Every LLM step (story, each scene, condensing long PDFs) goes through `planner.Router`:

1. **Qwen answers.** Its JSON is repaired automatically (`<think>` blocks, code fences, trailing commas, wrong field names), and retried up to 3 times if it is still unreadable.
   Common 8B mistakes are fixed without asking the model again: invented icon names (`arrow_down`, `gravity` become
   real arrows, other unknown names become labels), a quiz in the middle of the video, an empty scene in the story,
   and unknown backgrounds (`chalkboard` becomes `classroom`). In biology scenes an organ icon (`heart`, `brain`, `cell`, `dna`)
   or a flow chart of organ parts becomes the labelled `anatomy` diagram, and a scene that talks about an organ but only
   shows boxes gets one added.
   A **layout pass** (`schema._layout`) then estimates every element's footprint. It puts a quiz on its own, keeps at
   most two diagrams (side by side or stacked), shrinks a diagram to fit under a title, moves colliding icons, labels
   and characters to free spots, and drops decorative items only when there is no room.
2. **Quality gate.** The answer is checked for *gaps*, for example:
   - the narration states a formula but there is no `equation`
   - it describes a graph or circuit but nothing shows it
   - the scene is text only
   - the quiz scene has no quiz
   - icon names are invented
   - the story is too short or too long, or the last scene isn't a question
   - the narration says "calculate" or "solve" but no working is shown
   - the same kind of visual (or the same PDF figure) is shown three scenes in a row
3. **Self-fix.** The problems are sent back to Qwen once ("Your previous answer had these problems: …").
4. **Fallback.** If Qwen is still wrong, **Claude** answers that one step. Everything else stays on Qwen.
5. **Review (optional).** Claude reads the whole script like a subject teacher and fixes factual errors, wrong units, missing steps and wrong level.

If there's no API key, everything stays local: Qwen's best answer is used, or a simple safe layout if it never produced valid JSON. If Ollama isn't running but a key is set, Claude does everything. The log and `plan.json → planning` show exactly which model made each scene, which is useful for your project report.

## 4. What it can show (no gaps across subjects)

| Element | Used for |
|---|---|
| `equation` | LaTeX maths rendered properly, shown line by line for derivations, e.g. `R = \frac{V}{I}`, `6CO_2 + 6H_2O \rightarrow …` |
| `graph` | plots of `sin(x)`, `x**2`, `5*(1-exp(-x))` …, or data points (V–I graphs, trajectories, loss curves) |
| `circuit` | series circuits: battery, switch, bulb, resistor, ammeter, voltmeter, capacitor, diode, LED, inductor, with moving current |
| `shape` | geometry: right triangle (Pythagoras), triangle, circle, rectangle, square, with side and vertex labels |
| `table` | comparisons, formula sheets, properties, rows revealed one by one |
| `quiz` | MCQ with countdown, correct answer highlighted, explanation |
| `code` | syntax-coloured code typed in line by line |
| `network` | neural network with forward signals and backward gradients |
| `anatomy` | realistic, shaded, labelled biology diagrams with motion: heart (beats, blue/red blood flows through the chambers), lungs (breathe, air moves in and out), brain, eye (light focuses on the retina), kidney, neuron (impulse along the axon), animal cell, plant cell, digestive system (food moves through), DNA (rotating double helix). Labels follow the narration, the part a scene is about glows |
| `flow` | processes, cycles, algorithms, timelines |
| `chart`, `counter` | bar charts and animated numbers |
| `icon`, `character` | 70 icons (cell, DNA, atom, flask, planet …) and an animated presenter with 11 poses and speech bubbles |
| `image` | figures pulled from your PDF, or your screenshots, framed with a caption |
| `title`, `text`, `bullets`, `label`, `arrow` | text and annotations |

Subject detection (maths, physics, chemistry, biology, CS, AI/ML, electrical, electronics, mechanical, civil, history, geography, economics, civics, language) tells the scene agent which elements fit best.

### Audience presets

| Key | Level | What changes |
|---|---|---|
| `primary` | Class 1–5 | very simple words, characters, no formulas, quiz |
| `school` | Class 6–8 | everyday examples, every term defined, quiz |
| `cbse10` | CBSE / State Class 10 | NCERT terms, formula with SI units, one worked numerical, board-exam tip, quiz |
| `pu` | PUC / Class 11–12 | derivation steps, graphs, solved problem, JEE/NEET/KCET relevance, quiz |
| `be` | B.E. / B.Tech | precise terminology, equations, block diagrams or code, real engineering application |
| `college`, `general` | degree / public | clear explanation with examples |

### Examples (render with `python run.py --plan examples/<file>`)

`cbse10_ohms_law.json`, `pu_projectile_motion.json`, `be_rc_circuit.json`, `backpropagation.json`, `binary_search.json`, `water_cycle.json`

## 5. Output folder

```
output/<time>-<name>/
  video.mp4  video.gif      final video (+ GIF with --gif)
  plan.json                 scene plan, with "planning": which model did what, retries, API tokens
  timeline.json             exact timings and settings
  subtitles.srt             subtitles
  player.html  quiz.json    interactive quiz player (only when the video has a quiz)
  assets/                   figures extracted from your PDFs / screenshots
  audio/  frames/           narration per scene, mix, silent scene clips
```

### Interactive (real-time) quiz

Open `player.html` in any browser, offline. When the video reaches the quiz it **pauses right after the question is
asked** (before the answer is revealed) and shows clickable options. The viewer picks one (mouse or keys A–D / 1–4),
sees right or wrong with the explanation, and presses *Continue*. The score shows below the video. Keep `player.html`
in the same folder as `video.mp4`. The Streamlit app shows the same player and offers a one-file download with the video
inside (`quiz_video.html`) for sharing. For a video rendered before this feature: `python quiz_player.py output/<folder>`.
The plain `video.mp4` still contains the quiz card, so it works on YouTube or WhatsApp too.

Evaluate a run: `pip install -r requirements-eval.txt && python evaluate.py output/<folder>` gives CLIPScore per scene plus a checklist.

## 6. Code map (for your report)

| File | Role |
|---|---|
| `text2video/ingest.py` | Reader: PDF text and figures (PyMuPDF), OCR (Tesseract / vision model / Claude), DOCX, PPTX |
| `text2video/planner.py` | Router (Qwen → quality gate → self-fix → Claude), condenser, story agent, reviewer, scene agent |
| `text2video/prompts.py` | all agent prompts |
| `text2video/audiences.py` | audience presets and subject hints |
| `text2video/schema.py` | validates and repairs every element the LLM writes |
| `text2video/llm.py` | Ollama, OpenAI-compatible and Claude API clients, JSON extraction |
| `text2video/renderer/` | animation engine (`study.py` = equation, graph, table, quiz, shape, circuit; `anatomy.py` = organ diagrams) |
| `text2video/pipeline.py` | end-to-end run, timing, audio mix, subtitles, GIF |

## 7. Limits (honest)

- The visuals are 2D animation and diagrams, not realistic footage or real people. Organs are textbook-style shaded
  illustrations (10 built in: heart, lungs, brain, eye, kidney, neuron, animal cell, plant cell, digestive system, DNA),
  not photographs. Other organs (ear, skin, flower, skeleton) still fall back to icons; add one in
  `renderer/anatomy.py` (a builder function plus an `ORGANS` entry with parts, label anchors and flows).
- Circuits are single-loop series circuits (no parallel branches yet).
- Tesseract can misread handwriting or formulas. For those, use `--vision-model qwen2.5vl:7b` or a Claude key.
- Very long PDFs are condensed: up to 60 pages are read and about 10 parts are summarised, so for a big book, pass one chapter at a time.
- Kokoro voices cover English and Hindi (no Kannada voice yet). The script itself can be written in any language Qwen or Claude knows.
- An 8B model can still get facts wrong. In testing, qwen3:8b got PU-level projectile formulas and numbers wrong
  (sin 2θ instead of sin²θ, wrong heights), and B.E. scripts came out about 30 % shorter than the target. Wrong
  pure-number arithmetic on screen is caught locally, but formulas are not. Keep the Claude review on, or check
  `plan.json` with `--plan-only` before rendering important videos. See `TEST_REPORT.md`.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `Cannot reach Ollama` | `ollama serve`, or open the Ollama app |
| `Model ... is not installed` | `ollama pull qwen3:8b` |
| `FFmpeg not found` | `brew install ffmpeg` |
| Screenshot text is empty | `brew install tesseract`, or `--vision-model qwen2.5vl:7b` |
| `Kokoro model files not found` | `python download_models.py` |
| Rendering is slow | `--draft`, `--resolution 480`, more `--workers` |
| Too many Claude calls / cost | `--fallback none --review off` keeps everything local |
| Fonts look different | set `T2V_FONT_BOLD`, `T2V_FONT`, `T2V_FONT_MONO` to .ttf paths |
| Symbols show as empty boxes | set `T2V_FONT_UNICODE` to a font that has them (default: Arial Unicode) |
| `brew install` says /opt/homebrew is not writable | Homebrew belongs to another macOS user: `sudo -u <owner> -i brew install tesseract` |
| An element disappeared from a scene | the layout pass removed it for lack of space; `preview.py` prints a `note:` for each one |

## 9. Web app

A multi-user website around the same pipeline: sign in, type a topic or drop notes, watch the video being made live,
then study with it. `python run.py` and `streamlit run app.py` keep working unchanged; the web app only *wraps*
`text2video.pipeline.run` (two optional hooks: `on_event` and `Settings.extra["out_folder"]`).

| | |
|---|---|
| ![Live progress](docs/screenshots/live-progress.png) | ![Video page with the study kit](docs/screenshots/video-study.png) |
| ![Create a video](docs/screenshots/create.png) | ![Dashboard](docs/screenshots/dashboard.png) |
| ![Design system, light](docs/screenshots/design-system.png) | ![Design system, dark](docs/screenshots/design-system-dark.png) |

### Architecture

```mermaid
flowchart LR
  B["Browser<br/>Next.js :3000"] -- "fetch + httpOnly cookies" --> API["FastAPI :8000<br/>auth · videos · study · share"]
  B -- "Server-Sent Events<br/>(live progress)" --> API
  API -- "SQLAlchemy" --> DB[("SQLite now<br/>PostgreSQL later")]
  API -- "uploads, files" --> ST[["Storage<br/>local folder now, S3 later"]]
  W["Worker<br/>python -m backend.worker"] -- "claims queued videos,<br/>writes progress events" --> DB
  W -- "one child process per video" --> P["text2video.pipeline.run<br/>(unchanged)"]
  P -- "story, scenes, study kit" --> Q["Ollama · Qwen3 8B<br/>on the Mac (Metal GPU)"]
  P -. "optional fallback,<br/>only if the user chose it" .-> C["Claude API"]
  P --> K["Kokoro TTS + renderer + FFmpeg"]
  W -- "video, thumbnail, plan.json" --> ST
```

1. **Create**: `POST /api/videos` saves the options and uploaded files and puts a row in `videos` with status `queued`.
2. **Worker** claims it (an atomic `UPDATE … WHERE status='queued'`, so two workers never take the same video), runs the
   pipeline in its own process and records every stage as a `job_events` row. A crashed job is retried once; a clean
   shutdown hands it back without using up the retry.
3. **Browser** follows `GET /api/videos/{id}/events` (SSE). It resumes after a dropped connection (`Last-Event-ID`).
4. **After the video**: `plan.json` / `timeline.json` are copied into `stories`, `scenes`, `llm_usage`, then Qwen writes
   the study kit (quiz, flashcards, summary). If that fails the kit is built from the plan, so it works offline.

| Folder / file | Role |
|---|---|
| `backend/app/main.py` | FastAPI app; CSRF guard on writes from other sites; CORS for the frontend |
| `backend/app/routes/` | `auth` (sign-in), `videos` (create, list, SSE, files), `study` (quiz, ratings, versions, share, PDF, CSV), `account` (options, settings, dashboard) |
| `backend/app/models.py` | tables; `backend/migrations/` = Alembic migrations (work on SQLite and PostgreSQL) |
| `backend/app/jobs.py` | job queue on the `videos` table: claim, progress, retry after a crash |
| `backend/app/results.py` | after each run: `plan.json` / `timeline.json` into `stories`, `scenes`, `llm_usage` |
| `backend/app/study.py` | study kit prompt, validation, plan-based fallback |
| `backend/app/storage.py` | file storage interface (local folder now, S3-compatible later) |
| `backend/worker.py` | background worker; `MAX_CONCURRENT_JOBS` videos at a time (1 on a 16 GB Mac) |
| `frontend/src/components/ui/` | "liquid glass" design system; every component is shown at <http://localhost:3000/design> |
| `frontend/src/app/` | pages: landing, login/signup/forgot/reset, create, video (live + player), library, dashboard, settings, share |
| `.env.example`, `frontend/.env.example` | every setting; `make install` copies them to `.env` / `frontend/.env.local` |

### Run it

```bash
make install        # Python packages into .venv, frontend packages, creates .env files
make dev            # migrations, then API :8000 + worker + website :3000 (Ctrl+C stops all three)
open http://localhost:3000
make test           # backend tests (pytest, no LLM needed) + frontend type check
make lint           # ruff + black (backend), eslint + prettier (frontend);  make format fixes style
make health         # Ollama reachable? model installed? FFmpeg? Kokoro files? database?
make docker-up      # the same three services in Docker
```

**Docker:** `docker compose up --build`, then <http://localhost:3000>. Ollama stays on the Mac: Docker on macOS cannot use
the Apple GPU (Metal), so Qwen inside a container would run on the CPU several times slower. The containers reach it at
`host.docker.internal:11434`. Database, videos and the development secret key live in the `appdata` volume.

### What the website does

- **Live pipeline view**: each stage, then one tile per scene showing when it was planned (and by Qwen, Claude or the
  simple fallback layout), voiced and rendered, with a plain-words activity log.
- **Video page**: player with clickable chapters; per scene, which model made it, retries and the quality-check notes;
  every model call with tokens and seconds; downloads (MP4, GIF, SRT, plan.json).
- **Scene editor**: change a scene's narration (or its visual elements as JSON) and render a new version. The new version
  is rendered straight from the edited plan (no AI call, about 30 s for a short video); the original is kept.
  The pipeline renders whole plans, so "per-scene" means only your edited scenes change, not that only they re-render.
- **Simpler / Deeper**: the same topic one audience level down or up (Primary → Class 6-8 → Class 10 → PU → College → BE),
  reusing your uploaded notes. Versions are linked (`parent_video_id`) and listed on the video page.
- **Study kit**: 5-question quiz taken *before* and *after* watching (answers shown only after the second try), flashcards,
  a short summary and a summary PDF (fpdf2; Hindi works with a Unicode font).
- **Ratings**: overall, clarity, engagement, accuracy (1-5) and a comment.
- **Researcher CSV** (Dashboard → Export): one row per video with how it was made, pre/post scores, gain and ratings.
  People appear only as a stable code (`P-…`). Accounts listed in `RESEARCHER_EMAILS` can export everyone.
- **Share links**: anyone with the link can watch the video and read its summary without an account; never your notes,
  quiz answers or other videos. Links can be turned off at any time.
- **Settings**: name, password, appearance (light / dark / system, reduced transparency, reduced motion), your own
  Claude key (encrypted with a key derived from `SECRET_KEY`; used only for "Qwen + Claude" videos), log out everywhere,
  delete account (removes every video and file).
- **Languages**: English (US/UK voices) and Hindi (two Hindi voices; narration in Hindi, some on-screen labels may stay
  in English). **Kannada is not offered: Kokoro has no Kannada voice.** Adding a language needs a voice for it first.

**Accessibility:** labelled fields with errors read out by screen readers, full keyboard use (tabs with arrow keys, the
dialog traps focus and closes on Esc), visible focus rings, colour never the only signal, charts with a table view,
and the Mac's *Reduce transparency* / *Reduce motion* / *Increase contrast* settings followed automatically.

**Database tables:** `users`, `auth_sessions`, `password_resets`, `rate_events`, `videos` (status, progress, file keys,
`parent_video_id`), `job_events`, `stories` (script, full plan, reviewer notes, study kit), `scenes` (`made_by`, `outcome`,
retries, quality issues, timings), `llm_usage`, `uploads`, `feedback`, `quiz_attempts`, `share_links`.
Deleting a video or a user deletes all of its rows and files.

### Sign-in

Email + password (Argon2id hashes; at least 8 characters with a letter and a number) and optional Google sign-in.
The browser holds two **httpOnly, SameSite=Lax cookies**: `t2v_access` (a 15-minute JWT, sent with every request) and
`t2v_refresh` (30 days, sent only to `/auth`, replaced on every refresh; a stolen old one ends that login).
"Log out everywhere" and a password reset sign out every browser at once, including tokens already handed out.
Failed logins, sign-ups, reset emails and new videos are rate-limited (numbers in `.env.example`).

| Endpoint | |
|---|---|
| `POST /auth/signup` `{name, email, password}` · `POST /auth/login` `{email, password}` | sign in (sets cookies) |
| `POST /auth/refresh` · `GET /auth/me` · `GET /auth/providers` | new access token · who am I · is Google on |
| `POST /auth/logout` · `POST /auth/logout-all` | this browser · every browser |
| `POST /auth/forgot` `{email}` · `POST /auth/reset` `{token, password}` | reset link (printed in the API log in dev) |
| `POST /auth/change-password` · `GET /auth/google/login?next=/create` | |

**Forgot password in development:** with `SMTP_HOST` empty the email is printed in the terminal running `make dev`;
copy the `http://localhost:3000/reset-password?token=...` link from there. For real email set the `SMTP_*` variables
(any provider: Gmail app password, Brevo, Mailgun, Amazon SES ...).

### Google sign-in (one-time setup, about 5 minutes)

1. Open <https://console.cloud.google.com/>, create (or pick) a project.
2. **Google Auth Platform → Branding**: app name, support email, developer email. Save.
3. **Audience**: User type **External**. While the app is in *Testing*, add your own Google address under **Test users**
   (only test users can sign in until you publish the app).
4. **Data access**: add the scopes `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile` (no review needed).
5. **Clients → Create client** → Application type **Web application**:
   - Authorized JavaScript origins: `http://localhost:3000`
   - Authorized redirect URIs: `http://localhost:8000/auth/google/callback`
6. Copy the **Client ID** and **Client secret** into `.env`:
   ```
   GOOGLE_CLIENT_ID=1234-abc.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=GOCSPX-...
   ```
7. Restart `make dev`. `GET /auth/providers` now says `"google": true` and the login page shows "Continue with Google".

Signing in with Google links to an existing account with the same email. If that account's email was never proven
(signed up with a password, never reset), its password is removed, because whoever typed it might not own the address.

**Production:** add a second set of URLs to the same client (or make a separate production client):
origin `https://your-domain`, redirect `https://your-domain/auth/google/callback` (or `https://api.your-domain/...`
if the API is on its own subdomain), then set `PUBLIC_API_URL`, `FRONTEND_ORIGIN`, `APP_ENV=production` (cookies become
`Secure`, HTTPS only) and a random `SECRET_KEY`. Publish the consent screen (Audience → *Publish app*) so any Google
user can sign in. Keep the client secret only in the server's environment, never in the frontend.
