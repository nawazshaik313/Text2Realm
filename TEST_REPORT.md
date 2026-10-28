# Test report: text2video-local on a Mac mini M4 (16 GB)

Date: 2026-10-27 · macOS (arm64) · Python 3.12.0 · Ollama 0.40.7 · qwen3:8b (Q4_K_M) · FFmpeg 8.0.1 · `--fallback none`

Logs: `output/logs/` (`t*.log` = first round on the original code, `r*.log` = re-run after the fixes, `example_*.log` = examples).

## 1. Environment

| Check | Result |
|---|---|
| Homebrew | present, but `/opt/homebrew` belongs to another macOS user (`mohammednaveed`), so `brew install` fails without sudo |
| ffmpeg | 8.0.1 ✅ |
| tesseract | **missing**. It can't be installed without the Homebrew owner (see *Remaining limitations*). Only needed for screenshots and scanned PDFs |
| Ollama | server running (app), `qwen3:8b` installed ✅ |
| python3.12 | 3.12.0 (python.org build) ✅. `.venv` created with it |
| `pip install -r requirements.txt` | all wheels installed, no pins needed ✅ |
| `download_models.py` | Kokoro onnx and voices downloaded ✅ |

## 2. Smoke tests without the LLM

| Test | Result |
|---|---|
| `preview.py examples/cbse10_ohms_law.json` | renders. Bug found: `∝` and `⇒` drawn as empty boxes (Arial has no glyph) → **fixed** |
| `run.py --plan examples/cbse10_ohms_law.json --draft --gif` | MP4 + GIF ✅. Video 57.625 s = audio 57.625 s ✅. `mov_text` subtitle track and `subtitles.srt` (18 cues) ✅ |
| all 6 examples `--draft` | all exit 0, no warnings, no skipped elements. Visually fine (one long code line touches its panel edge in `backpropagation.json`) |
| `shape` element (no example uses it) | **bug**: every `{"type":"shape"}` became a star icon (alias table mapped `shape → icon`) → **fixed**, triangle renders |

## 3. End-to-end runs with qwen3:8b (first round, original code)

| # | Run | Time | primary_ok / fixed / accepted_with_issues | Video |
|---|---|---|---|---|
| 1 | Ohm's law, cbse10 | 146 s | 6 / 0 / 2 | 61 s |
| 2 | Projectile motion, pu | 227 s | 4 / 2 / 3 | 70 s |
| 3 | Backpropagation, be | 198 s | 6 / 3 / 0 | 55 s (target 75) |
| 4 | Why do we have seasons?, school | 80 s | 6 / 0 / 0 | 42 s |
| 5 | PDF (1-page CBSE "Refraction" page with text + figure), cbse10 | 97 s | 7 / 1 / 0 | 40 s (target 60) |

### Findings

**Layout (renderer).** Nothing stopped elements from overlapping:
- T1 scene 6 had an equation, a circuit and a quiz on top of each other, with the title hidden.
- T1 scene 4: the equation sat on the circuit and the presenter stood on the battery.
- T1 scene 1: the default left→right arrow went through the circuit.
- T3: the network's "forward pass" label collided with titles and text; in scene 7 the network and the graph overlapped.
- T5 scene 4: text was cut off at the left edge.

**Visuals that don't match the narration**
- T2 scene 1: an arrow labelled "Gravity pulls downward" pointed right, and the trajectory curve was never shown.
- T2: `arrow_down`, `arrow_right` and `gravity` were drawn as word badges. qwen3 invents icon names, and asking it to fix them failed every time.
- T3 scene 7: a bell curve `exp(-x²)` for "error decreasing over epochs". A `network` icon showed up as wifi.
- T4: 3 of 5 scenes were the same flow chart; the 23.5° axial tilt is never drawn.
- T5: the same PDF figure in 4 of 7 scenes. The worked example said "calculate" but showed the figure, not sin r = 0.707/1.33. The quality gate skipped *all* keyword checks whenever an image was present.

**Factual errors (qwen3:8b)**
- T2: y = ut + ½gt² (wrong sign for upward motion), inconsistent with v_y = u_y − gt in the scene before. The quiz answer was "75 m" but the correct value (60 m/s at 30°, g = 10) is 45 m, and the question gave no numbers.
- T4: "spinning and orbiting make different parts face the Sun", which is the day/night explanation, not seasons.
- T5: the quiz explanation says the angle is "measured"; it is calculated. The question omits the numbers.
- T1: a quiz card in a non-quiz scene, which the scene prompt invited ("If it asks a question, use quiz").
- T1/T3/T5: the content is correct but shallow. T3 never shows the chain-rule equation.

**Script length.** qwen3 writes about 13 words per scene against a prompt that allowed "12–40 words". So T3 and T5 came out 25–35 % shorter than the preset. One T3 scene came back empty, which rejected the whole story (+20 s retry).

**Wasted time.** Each self-fix retry costs about 10 s. In T2 all three retries (icon names, a "curve" keyword in a hook scene) failed, and in T1 a quiz *question* that mentioned "circuit" made the gate demand a circuit drawing.

## 4. Planning speed (measured with Ollama's timings)

| | |
|---|---|
| Generation | ~17 tokens/s (memory-bandwidth bound for a 5 GB model on a base M4) |
| Scene prompt (1,700 tokens) | 5 s the first time, then **0.1 s** (Ollama reuses the cached prefix) |
| `num_ctx` 4096 vs 8192 | no speed difference. Changing it reloads the model (+3 s), so it stays 8192 (needed for PDF source text) |
| `think: false` | honoured, no `<think>` tokens are generated |
| Story call | 20–30 s · scene call 5–15 s · self-fix retry +5–15 s |

The best speed-up is avoiding retries, so the common mistakes are now repaired in code instead of sent back to the model.

## 5. Fixes (Phase 4)

All fixes are generic. None is tied to one topic, and the six example plans render exactly as before (checked by a position diff and by re-rendering them).

| Area | File | Change |
|---|---|---|
| Fonts | `renderer/canvas.py` | Strings with characters Arial lacks (∝, ⇒ …) are drawn and measured with Arial Unicode (`T2V_FONT_UNICODE` to override) |
| Schema bug | `schema.py` | Real type names win over aliases. `shape` no longer turns into a star icon |
| Layout | `schema.py` `_layout` + `_box` | Estimates each element's footprint. Puts a quiz on its own; keeps at most 2 diagrams (side by side or stacked, else keeps the first); moves diagrams below a title and shrinks them (`fit`) when needed; moves colliding icons, labels, characters and text to free spots; drops arrows that cross a diagram and decorations only when no space is left. Elements with a `motion` path are left alone |
| Renderer | `renderer/scene.py`, `elements.py`, `study.py` | `fit` scale applied; `text`/`bullets` kept inside the frame; `network` narrows when placed at the side; the circuit's "current I →" label avoids components |
| Repairs instead of LLM retries | `schema.py`, `planner.py` | `arrow_down`, `arrow_up`, `gravity`, `force_arrow` icons become real arrows; other unknown icons become labels; arrow text like "pulls downward" sets the direction; several `equation` elements are merged into one derivation; a quiz outside the last scene is removed; a text-only scene gets an icon matched from the narration; one empty story scene is dropped; background aliases (`chalkboard` → `classroom` …); `neural_network` icon → brain, not wifi |
| Quality gate | `planner.py` | The quiz scene only needs the quiz (its question may say "circuit"). New checks: "calculate/solve" needs visible working; the same kind of visual or the same PDF figure three scenes in a row (unless the narration asks for it); **wrong arithmetic** in on-screen text (`(20²)/(2·10) = 10` is flagged, symbolic formulas and units are skipped). Image scenes are excused only for things a figure can show. "Too short" feedback names the scenes and the words needed. Story must be ≥ 70 % of the target length (was 55 %). Accepted-with-issues is logged |
| Prompts | `prompts.py` | Per-scene word target; consistent symbols and sign convention; quiz question must include its numbers and a checked answer; quiz only in the last scene ("If it asks a question, use quiz" made hook scenes into quizzes); arrows (not icons) for directions; graph shape hint (falling loss = `2*exp(-x)` on [0, 5]); each PDF figure in at most two scenes |

## 6. Results after the fixes

Re-run of all five tests (`output/rerun/`, logs `r*.log`), then the two weakest again with the last fixes (`output/final/`, logs `f*.log`):

| Run | Words (target) | Video = audio | ok / fixed / with issues | Overlaps | Remaining problems |
|---|---|---|---|---|---|
| Ohm's law (r1) | 107 (138) | 47.50 s = 47.50 s | 7 / 0 / 1 | none | scene 3 was labels only (now auto-gets an icon); otherwise correct, with the worked example and a self-contained quiz (12 V, 4 Ω → 3 A ✓) |
| Projectile (f2) | 167 (172) | 81.58 s = 81.58 s | 5 / 2 / 1 | none | correct parabola for the hook, but **physics errors**: max height computed with sin 2θ, "10.2 m" for 20 m/s at 30° (correct: 5.1 m), quiz 11.4 m (correct: 5.7 m) |
| Backprop (f3) | 109 (172) | 55.83 s = 55.83 s | 7 / 0 / 1 | none | chain-rule and update equations now shown, loss curve falls correctly; still ~35 % shorter than the B.E. target; last scenes are generic |
| Seasons (r4) | 94 (103) | 34.79 s = 34.79 s | 4 / 1 / 0 | none | still flow-chart heavy; the axial tilt is named but never drawn; quiz "what season is it now?" is ill-posed |
| PDF refraction (r5) | 183 (138) | 73.33 s = 73.33 s | 8 / 0 / 0 | one (two equations side by side), **fixed** by the equation merge | uses the PDF figure, Snell's law, n = c/v with the PDF's values, worked example sin r = 0.53 → 32° ✓, quiz consistent ✓ |

Compared with the first round: no overlapping elements remain in the re-run previews, invented icon names and stray quizzes no longer cost retries, every quiz question now carries its numbers, and the PDF video shows its worked example. Factual correctness on PU physics did not improve. That needs the reviewer.

## 7. Remaining limitations

- **Facts and arithmetic from qwen3:8b are not reliable for PU and B.E. physics/maths.** Formulas involving trig (sin²θ vs sin 2θ) and multi-step numbers are often wrong, and only pure-number statements can be checked locally. For anything students will study from, use the Claude review (`--review on`, Phase 5) or check `--plan-only` output by hand.
- B.E./PU scripts come out 25–35 % shorter than the preset (qwen writes ~13–15 words per scene even when told 22).
- Content depth is shallow: hooks and summaries are generic, and key diagrams (Earth's tilt) are missing when no element type fits.
- Tesseract is not installed (needs the Homebrew owner), so screenshots and scanned PDFs can't be OCR'd locally yet. Text PDFs work.
- The layout pass uses size estimates. Very long equations or tables can still touch a neighbour, and decorative items may be dropped.
- Planning takes 1.5–3.5 min per video on the M4 (17 tok/s generation); rendering at 720p takes 10–30 s.

## 8. Realistic organ diagrams (`anatomy` element)

Problem: biology videos showed the flat `heart` emoji icon (e.g. "Functioning of heart in humans", 4 of 5 scenes).

Change: new `renderer/anatomy.py` draws shaded, labelled textbook-style diagrams with motion for heart, lungs, brain,
eye, kidney, neuron, animal cell, plant cell, digestive system and DNA. In biology scenes an organ icon, or a flow chart
of organ parts, becomes the diagram. A scene that talks about an organ but shows only boxes gets one added. Labels come from
the parts the narration names, and a single named part glows. An invented `image` path (no PDF given) is now dropped
instead of being drawn as a blank document icon.

| Run (qwen3:8b, `--fallback none`) | Scenes with the organ diagram | Notes |
|---|---|---|
| old heart plan, re-rendered | 4 / 4 (+ quiz) | flows of chamber names became diagram labels; "left ventricle" scene highlights it |
| Functioning of heart (new) | 4 / 4 | qwen chose `anatomy` itself; copied prompt labels replaced by the narration's parts |
| Human eye, cbse10 | 5 / 6 (+ quiz) | retina, optic nerve, lens highlighted in their scenes; light rays focus on the retina |
| Human digestive system, school | 4 / 4 (+ quiz) | food moves through the tract; small and large intestine highlighted |

Video = audio length in all four renders (`output/organs/`). The six example plans are unchanged (0 scene differences).
Rendering cost is about 25 ms per frame for a diagram.

## 9. Interactive quiz player

Each render with a quiz now also writes `player.html` + `quiz.json`. Tested in headless Chrome through the DevTools
protocol on the heart and eye videos. The video paused at 35.58 s (target 35.50 s) and 41.79 s (target 41.77 s), right
after the narration asks the question, with all options visible and the answer not yet revealed. Clicking a wrong
option marks it red and the right one green, then shows the explanation and the score (0 / 1). *Continue* resumes
playback. The one-file version with the video embedded (3 MB) behaves the same. The Streamlit app starts cleanly with
the embedded player; a full generate run inside the web UI was not clicked through.
