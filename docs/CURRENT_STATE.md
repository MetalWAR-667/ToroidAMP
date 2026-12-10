# ToroidAMP — Current State

> **It really warps the toroid's ass!**

## 1. Purpose

This document records the **current operational state** of ToroidAMP.

It answers:

* Where is the project now?
* What has been established?
* What remains open?
* What is actively being worked on?
* What should happen next?

`CURRENT_STATE.md` is intentionally temporary.

It should remain short enough to provide useful project context in a few minutes.

Completed work that no longer affects the active state should be compressed into `ARCHIVE.md`.

Current architectural truth belongs in `ARCHITECTURE.md`.

---

## 2. Project Status

**Project:** ToroidAMP
**Stage:** Windows 1.0 stable preparation (`1.0.0`; not published; RC1 pre-release is public)
**Current Phase:** Stable Windows 1.0 source baseline preparation — version and operational documentation reconciled; ONEDIR validation pending
  - DSP-002A — Equalizer Filter Processor Probe: CLOSED / AUTOMATED PASS / REVIEW PASS
  - DSP-002B — Playback Integration I: CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
  - DSP-002C — Equalizer UI, Presets & Persistence: CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
  - DSP-002D — Live EQ Controls & Windows ONEDIR Validation: CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
**Status:** DSP-002 is authorized for Windows 1.0. DSP-002A is **CLOSED / AUTOMATED PASS / REVIEW PASS**, DSP-002B is **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**, and DSP-002C is **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**; DSP-002D is CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS. The v0.669 Windows release gate remains closed with publication NOT AUTHORIZED. The BASELINE maintenance batch is **CLOSED / COMMITTED (`93db09d`)**.
**Implementation:** PRODUCTION APPLICATION (`toroidamp` `1.0.0`)
**Windows 1.0:** RC1 (`1.0.0rc1`) is publicly available as an experimental pre-release. Stable `1.0.0` is prepared in source but has not been built or published; publication is NOT AUTHORIZED. Linux parity for post-0.667 content remains deferred.
**BASELINE maintenance batch:** REPAIR-001..006 IMPLEMENTED / FUNCTIONAL PASS; independent BASELINE-REVIEW-001 = REVIEW PASS WITH NON-BLOCKING OBSERVATIONS. BASELINE-INTEGRATION-001 = COMPLETE / PASS; human closure checklist 5/5 PASS. Batch closure is **CLOSED / COMMITTED (`93db09d`)**; release publication is **NOT AUTHORIZED**.
**QoL-002:** Playlist search toolbar button — **CLOSED / MANUAL PASS** (25 focused UX-005 tests, 9 in the UX-005C class; visual smoke in Default/Cyber Yellow and at minimum module size).
**QoL-003:** Open Track Location — **CLOSED / MANUAL PASS / REVIEW PASS**. The initial Explorer invocation opened Documents; the argument form was corrected to pass `/select,` separately from the canonical absolute path and Metal confirmed the corrected behavior manually. Focused automated regression passes; independent review confirmed the implementation and 55 related tests.
**QoL-004:** Playlist Context Menu — **CLOSED / MANUAL PASS / REVIEW PASS**. Metal confirmed functional and visual validation in Default and Cyber Yellow. The M3U and track menus share palette-driven dark QSS; the initial white native menu was corrected. Focused validation was 61 tests + 2 theme subtests PASS; 007 confirmed implementation and the subsequent documentation reconciliation.
**PREF-FOUNDATION-001:** Preferences foundation — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Metal confirmed the Preferences dialog, tray access, theme behavior, welcome toggle, and persistence manually. Independent review passed; 47 focused and regression tests passed.
**QoL-005A:** Audio Output Inventory & Preference — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Metal confirmed manual validation; independent review passed with 55 focused and regression tests passing. Preferences lists output-capable devices and saves name + Host API, resolving current indices at startup and when Preferences opens. Missing or ambiguous saved identities display System Default and retain the saved value. Name + Host API is a best-effort identity; driver renaming or exact duplicates may require a new selection. QoL-005B now applies the identity only when opening a new stream. Continuous hotplug monitoring remains out of scope.

**QoL-005B:** Deferred Audio Output Switching — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Metal confirmed Windows device selection and deferred switching, preference persistence, and fallback after disconnecting an output. 007 independently reviewed the implementation; 100 focused and related regression tests passed. New stream creation resolves the persisted name + Host API against the current PortAudio inventory and validates the stream's 2-channel float32 format and actual track sample rate. PLAYING/PAUSED streams are not changed; a new request is held until Stop completes, then used for the next stream. Missing, ambiguous, or incompatible requests fall back to the platform default without overwriting the saved preference. `VoiceService` resolves the same saved identity independently for a new welcome playback and does not migrate a welcome already playing. A failed native close keeps stream ownership and blocks replacement playback. Device identity remains best-effort (driver renames and duplicate endpoints can be ambiguous); hotplug is not monitored continuously.

**QoL-006:** Play Next Queue I — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Metal confirmed Windows manual validation; 007 independently reviewed the implementation. Follow-up focused test hardening covers requests added during an active crossfade and decoder-error FIFO advancement. Playlist context actions enqueue runtime references to canonical `PlaylistItem` entries; those references resolve to the current canonical index after reorder and are invalidated on removal/clear. The FIFO queue is consumed by manual Next, decoder-error advance, and natural EOF before normal Shuffle/Repeat navigation; Previous is unchanged and the queue is not persisted. Crossfade uses the same resolved track through the existing `load_and_play` route; a request added during an active transition remains pending until the next advance. PlayerEngine, its callback, and DSP algorithms are unchanged. Focused Playlist, playback, and DSP regression, including crossfade-in-progress and decoder-error scenarios: 69 passed, 2 subtests passed.

**QoL-007:** Playback History I — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Metal confirmed Windows manual validation. 007 independently reviewed the implementation; the review passed, with the stale manual-validation state reconciled here. Successful playback starts are recorded in a transient 50-entry, newest-first history; repeated plays are retained. The History dialog is read-only and available from the tray. Pause/resume, queued requests, failed loads, and session restoration do not create or restore history. Playback-start registration uses the existing `WindowManager.load_and_play()` route after it returns successfully with the engine in PLAYING state; this includes the target prepared for crossfade. PlayerEngine and audio callbacks are unchanged. Focused QoL-007 and related regression: 76 passed.

**QoL-008:** Sleep Timer I — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Metal confirmed accelerated 10-second Windows validation; independent review verified the monotonic deadline, UI-thread QTimer, Stop/fade path, cancellation on shutdown, session-only state, and source-only developer launcher. Preferences offers 15/30/60/90-minute choices; cancellation and replacement are supported. The developer launcher remains outside the PyInstaller entry-point dependency graph. PlayerEngine, DSP, device routing and playback persistence contracts are unchanged. Review validation: `tests/test_qol_008.py` and `tests/test_playback_state_001.py`, 23 passed. The timer remains transient and is never restored across sessions.

**GPU-LIFECYCLE-001:** OpenGL context reinitialization safety — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. `GLVisualizerCanvas` connects cleanup once per context object, clears that association during destruction, releases texture/VAO/VBO and shader program references while the context is current, then recreates resources and recompiles the selected shader in the next `initializeGL()`. Metal confirmed GPU rendering and RETINA reentry on Windows. The mocked tests do not destroy native contexts; native OpenGL context recreation remains unverified and is an explicit validation requirement for QoL-009. The previously observed M3U temporary-path case mismatch remains a separate baseline issue and is not attributed to this cut.

**RETINA-EXIT-001:** Native close / Alt+F4 routing — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. While RETINA MELT is visible, `closeEvent()` ignores the native close and emits the existing `exit_requested` signal once; WindowManager restores the chassis. Metal confirmed on Windows that playback continues, RETINA can be reentered, and tray Exit still closes the application. Automated tests verify the single exit request, no playback stop or GPU cleanup during normal exit, canvas reuse, and explicit shutdown cleanup.

**QoL-009:** RETINA MELT Display Placement I — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Independent review passed for the logical display preference, safe fallback, entry-only placement, screen-disconnect exit and preservation of the player/audio contracts. Metal confirmed all 8/8 manual functional checks. Preferences persists a logical QScreen identity (name, manufacturer, model and serial number; no screen index) in the existing `session.json`. Missing or ambiguous identities use the primary screen without overwriting the saved request. The target geometry is set before fullscreen, preference changes apply on the next entry, and disconnecting the active display restores the player without moving the active GL canvas. Screen identity remains best-effort across driver/topology changes; duplicate identities fall back to primary, and continuous hotplug monitoring is not added. Focused validation: 7 QoL-009 tests and 86 related Preferences, SessionManager, theme, RETINA, GPU and shutdown regressions passed. **Native `QOpenGLContext` recreation/cleanup/shader recovery remains unverified.** The functional checks do not establish native context recreation; retain this as an explicit residual validation risk.

**DSP-002:** Graphic Equalizer + Preamp — **AUTHORIZED for Windows 1.0; implementation staged**. Decision Gate accepted architecture B; general/professional EQ remains out of scope.
**DSP-002A:** Equalizer Filter Processor Probe — **CLOSED / AUTOMATED PASS / REVIEW PASS**. New isolated `src/toroidamp/audio/equalizer.py` implements ten stereo float32 peaking bands (RBJ, Q=√2), preamp ±12 dB, exact Flat/bypass transparency and retained settings. Coefficients are prepared in `set_settings`; sample changes use a 30 ms crossfade between two state-seeded filter banks, without denominator interpolation. Bands at or above 0.9×Nyquist are omitted while their gains remain saved. `tests/test_dsp_002a.py`: 34 passed, including center/combined response, ± gain/preamp, state continuity, stereo separation, impulse stability at 22.05/32/44.1/48/96 kHz, bypass, Nyquist and parameter changes. Local isolated NumPy benchmark (Python 3.14.6 / NumPy 2.5.2, Windows 11): p95 was 9.2–10.8% of the block deadline steady and 18.3–20.8% during the 30 ms dual-bank transition for 32–1024 frames at 48 kHz. This is not a full callback or hardware benchmark. Metal confirmed a manual regression PASS for the existing player; since the processor is not integrated, that is not EQ listening validation. No PlayerEngine, UI, persistence, decoder, device, shader or limiter integration; no listening validation. Positive preamp intentionally can produce values above 1.0; no second clipper was added, and integration must retain the existing final limiter.
**DSP-002B:** Playback Integration I — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. `PlayerEngine` owns the DSP-002A processor and provides internal settings publication/reset methods; startup defaults remain Flat, 0 dB preamp and bypass. Processing order is decode + per-track gain → same-stream crossfade mix → EQ/preamp → seek/playback fade → `AnalysisHandoff` → master volume → existing soft limiter. This places visualizer input post-EQ while preserving the existing final limiter and adds no clipping stage. Filter history is recreated for a newly loaded track/sample rate, reset at an applied seek and after successfully released Stop, and kept continuous through same-rate crossfades. Different-rate crossfades retain their normal-load fallback, now performed outside the playback lock. A callback EQ exception fails open to pre-EQ audio, latches EQ off until a safe reset, and is reported once from the UI tick without callback logging. Settings remain in memory only; no Preferences/UI/session changes. Metal confirmed 7/7 manual checks; this listening validation is not an objective distortion measurement or a guarantee of no underruns on every device. The development-only `tools/dev_eq_audition.py` listens to one real track through a single normal PlayerEngine stream and is not registered or included in frozen application packaging.
**DSP-002C:** Equalizer UI, Presets & Persistence — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Metal confirmed the main EQ functionality, RETINA MELT visibility correction, dark native window chrome in Default and Cyber Yellow, and manual playback/listening checks. A player EQ chip opens one reusable, non-modal panel; it does not open at startup and can be hidden/reopened without losing the live settings. Ten gains, preamp, bypass and preset/Custom state are restored from additive `session.json` fields through the existing atomic `SessionManager`; old, incomplete or invalid records fall back to Flat/0 dB/bypass. EQ type/range validation rejects extreme integers before float finiteness checks, so malformed EQ values default only the EQ fields and preserve valid session data. Presets are pure data in `audio/equalizer_presets.py`; their moderate curves and recommended preamps are starter values, not objectively characterized sound profiles. UI updates use `PlayerEngine.set_equalizer_settings()` and the existing 30 ms smoothing path; no stream restart, master-volume/fade change, UI-thread DSP, or preset library editing is introduced. Session writes are debounced during slider movement and flushed on panel hide or application shutdown. On first opening, the player may shift right to make room for the EQ panel on its left; both windows are clamped to the screen, and the panel remains independently movable. During RETINA MELT, the panel is hidden and restored only if it was visible at entry; normal exit, Alt+F4 and display disconnect share the existing restoration route, while shutdown clears the restoration request. The EQ retains the native Windows frame and requests DWM dark titlebar mode with a fallback attribute; non-Windows platforms keep their existing native chrome. Focused DSP-002C plus SessionManager, Preferences, playback and RETINA regressions: **131 passed**. Manual listening checks do not provide objective distortion measurements or guarantee underrun-free operation on every device.
**DSP-002D:** Live EQ Controls & Windows ONEDIR Validation — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. Direct band/preamp edits and non-Flat preset selections disable Bypass; selecting Flat sets all bands and preamp to 0 dB while preserving the previous Bypass state. Reset Flat restores Flat/0 dB/bypass; the explicit Bypass control remains independent. Automated: 35 DSP-002D tests passed; the related DSP/Playback/RETINA regression set passed 186 tests plus 8 subtests. Metal confirmed 8/8 checks on the earlier ONEDIR and 5/5 focused Flat/Bypass checks on the rebuilt ONEDIR under `tamp`. Tracks reported: `Diamond Head - In The Heat Of The Night.mp3` (44 kHz, 320 kbps); `tubularbells-metal hr.mod` (44 kHz and 2 kbps reported); `dalezy-lotus_drei_remix.xm` (44 kHz and 4 kbps reported). The physical output device was not identified; no individual coverage is claimed for WAV, FLAC, OGG, S3M or IT. Synthetic callback benchmark: 54 configurations; worst p95 54.945% and maximum 76.320% of block deadline. This does not guarantee underrun-free operation on physical devices.
**VERSION-001:** Normal Player Version Label — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. The Normal header displays `v1.0` in Default and Cyber Yellow. Mini and RETINA are unchanged.
**VERSION-002:** Internal Version Alignment / RC1 — **CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**. The canonical package version is `1.0.0rc1`; runtime version reporting and startup logging resolve from that source. Metal confirmed the startup log reports `1.0.0rc1` and the Normal interface shows `v1.0`. RC1 is now publicly available as an experimental pre-release; stable `1.0.0` source preparation is active and does not authorize publication.
**Version utility compatibility:** `tools/bump_version.py` prerelease support remains **DEFERRED**. The approved direct promotion is reflected in `pyproject.toml`; before packaging, refresh or isolate the editable-install metadata. The current shared environment still reports `1.0.0rc1` through `importlib.metadata`.
**DOCS-001A:** Public README & User Guide — **CLOSED / MANUAL PASS / REVIEW PASS**. README and HOWTOUSE describe the public experimental Windows `1.0.0rc1` pre-release, verified workflows, source/ONEDIR execution boundaries, and supported-platform limitations. Metal approved the editorial content and the independent documentation review passed.
**DOCS-001B:** Operational Documentation Reconciliation — **CLOSED / MANUAL PASS / REVIEW PASS**. Scope and current-state headings distinguish established backends and historical snapshots; the independent review confirmed consistency with architecture and changelog records.

**EQ-UI-POLISH — Compact Layout, Contrast & Shared Window Chrome — PROPOSED / DEFERRED (post-Windows 1.0; no implementation authorized).** Proposed work includes reducing panel dimensions and slider travel, tightening margins, consistent cyan/magenta use, and evaluating a reusable custom header.

Focused automated suite: `tests/test_dsp_002a.py`, `tests/test_dsp_002b.py`, `tests/test_dsp_001.py`, `tests/test_playback_state_001.py`, `tests/test_rc_audio_001.py`, `tests/test_rc_069_002b.py`, `tests/test_qol_005b.py`, and `tests/test_qol_006.py`: **136 passed, 8 subtests passed**. A local Python 3.14.6 / NumPy 2.5.2 synthetic-decoder callback benchmark at 48 kHz measured p95 below 6% of the block deadline for 64–1024-frame blocks, including the 30 ms EQ transition (bypass: 0.1–0.8%, active steady EQ: 1.8–2.7%, smoothing: 3.4–5.9%). This is a preliminary mock-decoder benchmark, not a physical-device underrun guarantee or distortion measurement. Metal confirmed listening and functional validation in 7/7 manual checks; no device-wide underrun guarantee is implied.
**Post-Windows 1.0 proposals (deferred; no implementation authorized):**
* **RETINA-QOL-010 — Dual Display Player Visibility — PROPOSED / DEFERRED.** Keep Player Normal/Mini visible and operational on the primary monitor while RETINA MELT runs on a secondary display. Requires a Decision Gate covering `WindowManager`, focus, and lifecycle.
* **RETINA-QOL-011 — RETINA MELT Clean View — PROPOSED / DEFERRED.** Allow hiding and restoring RETINA MELT overlay controls while always preserving an accessible exit path.

v0.667's release-gate/closeout record below is historical (that validation and staging genuinely happened at 0.667, and its archives under `release/0.667/` remain exactly as validated, untouched by this version bump). Source has since moved on to v0.669 — nine new visualizers, UX-005 (keyboard shortcuts, global media keys, recursive drag & drop, playlist search, track-change OSD), and DSP-001 (micro-fades, gapless/crossfade, loudness normalization + safety limiter) — see CHANGELOG.md `[0.669]`. Windows artifact gate PASS; Linux remains at v0.667 (post-0.667 content is Windows-only for now, deferred to Linux in a future cut). Two real production bugs were found and fixed during this gate: the MetalWar Credits emblem never rendering (`convert_alpha()` needs a display surface ToroidAMP never opens), and DSP-001C's safety limiter running on the pre-volume signal instead of the actual final output (causing an unintended ~1.3% gain reduction on any track peaking at 1.0, regardless of volume). See the RELEASE-GATE-0.669-WINDOWS report (not present in tracked repository content; see the release-evidence note below) for full detail, including a known, pre-existing, intermittent, test-process-only native crash (originally attributed to GL; never reproduced in the shipped artifact) affecting a full local `pytest` run. **Reconciliation (2026-11-15):** BASELINE-REPAIR-001 reproduced the crash through a leaked PortAudio stream in `tests/test_rc_polish_001.py`; the test now completes the DSP-001A microfade and releases its stream (20/20 clean process exits in isolated runs). The exact native teardown mechanism remains a hypothesis; see `docs/maintenance/BASELINE_REPAIR_2026-11-15.md`.

ToroidAMP v0.667 native Linux ONEDIR packaging has completed full validation on Ubuntu physical hardware (audio playback, GLSL shaders, Wayland Unified Chassis, non-native dialogs, isolated user paths, and zero source dependencies), and that exact validated artifact has been transferred to the Windows closeout machine and staged for release, unmodified.

ToroidAMP v0.667 native Windows ONEDIR packaging (PyInstaller) has completed full validation on this dev machine: frozen isolated launch, 5/5 clean TTS launch/close cycles via `sounddevice` (no pygame.mixer dependency), all four conventional audio formats (WAV/MP3/OGG/FLAC) plus a representative tracker MOD file (confirming `libxmp.dll` resolves in the frozen bundle), Windows independent-top-level Playlist/Visualizer docking (pixel-exact via UI Automation), MINI↔NORMAL transitions, RETINA MELT enter/exit, isolated user-writable state (`%LOCALAPPDATA%\ToroidAMP\`), and a clean `git status`. One real packaging defect was found and fixed: a stale editable-install `dist-info` (0.666) was baking an incorrect version into the frozen artifact via `copy_metadata()`; fixed by refreshing the editable install (`pip install -e . --no-deps --force-reinstall`) before rebuilding — no tracked source files changed. Full interactive UI verification (file dialogs, GLSL Lab, CPU/GPU visualizer switching) was only partially achievable via UI Automation in this session (no human eyes/ears available); see the RELEASE-GATE-0.667-WINDOWS report for the exact boundary of what was verified programmatically vs. what still benefits from Metal's direct confirmation.

**Release evidence limitation (2026-11-15):** references above to `RELEASE-GATE-0.667-LINUX`, `RELEASE-GATE-0.667-WINDOWS`, and `RELEASE-GATE-0.669-WINDOWS` reports point to documents that are **not present in tracked repository content**. The corresponding staged archives, checksums, and release-notes drafts exist only under the git-ignored `release/` tree. No missing report content has been reconstructed or claimed.

### Reconciliation — 2026-11-15 (BASELINE maintenance batch)

* **QoL-001 — CLOSED / ACCEPTED** (`65f94a1`): shuffle-aware initial playback; explicit selection, Stop/Play-again, and stopped session restoration preserved; 16 focused automated tests and nine human checks PASS. Contract recorded in `ARCHITECTURE.md` §13.
* **BASELINE-REPAIR-001..006 — IMPLEMENTED / FUNCTIONAL PASS.** Independent `BASELINE-REVIEW-001` verdict: **REVIEW PASS WITH NON-BLOCKING OBSERVATIONS**. BASELINE-INTEGRATION-001 is **COMPLETE / PASS** (51/51 modules, 730 passed, 0 failed, 113 subtests, 3 expected skips, no native crashes), and the human closure checklist is **5/5 PASS**. Test accounting: 9 previously failing test functions corrected, 4 tests added, and 2 subtest failures resolved separately. The batch is committed as `93db09d` (22 files, verified) and closed; release publication remains **NOT AUTHORIZED**. See the maintenance record for the accepted CRLF exception and per-file staging requirement.
* Authoritative per-repair evidence, review findings, and deferred test-hardening items: `docs/maintenance/BASELINE_REPAIR_2026-11-15.md`. Historical marquee intent is reconciled in `docs/ux/004_marquee_mini_volume_versioning.md`; the DSP-001A/RC-POLISH fade contract remains in `docs/design/06_rc_polish_001.md`; the FIX-002 guard reconciliation is appended to `docs/fixes/002_production_isolation_native_shutdown.md`.

### Reconciliation — 2026-12-04 (AUDIO-QOL-001)

* **AUDIO-QOL-001 — CLOSED / MANUAL PASS / REVIEW PASS**: startup welcome now plays the official `assets/welcome_voice/sample-toroidamp.ogg` recording asynchronously. The previous `pyttsx3` synthesis path and its Windows/Linux-specific dependencies were removed; normal startup still does not autoplay music.
* **PREF-001 — Startup Welcome Toggle — CLOSED / MANUAL PASS / REVIEW PASS** under PREF-FOUNDATION-001. Automated validation, Metal's manual validation, and the independent review passed.








---

## 3. Current Product Definition

ToroidAMP is a lightweight, open-source, cross-platform desktop audio player written primarily in Python.

Its identity is based on:

* local-file playback;
* a compact desktop interface;
* a current-playlist workflow;
* Windows and Linux support;
* classic tracker-module support;
* audio-reactive visualization as a first-class feature;
* fullscreen visualization;
* background/tray operation;
* contributor-friendly internal boundaries.

ToroidAMP is intentionally **not** being designed as a music-library platform or streaming service.

---

## 4. V1 Target

The current V1 target is:

```text id="t8sd8e"
Launch
   ↓
Load music
   ↓
Build / load playlist
   ↓
Play music
   ↓
Visualize audio
   ↓
Optional fullscreen
   ↓
Minimize to background
   ↓
Continue playback
```

Target audio formats:

```text id="dvx93u"
Conventional
├── WAV
├── MP3
├── OGG/Vorbis
└── FLAC

Tracker
├── MOD
├── XM
├── S3M
└── IT
```

---

## 5. Foundation Documents

Current project documentation:

```text id="2v4fkv"
docs/
├── VISION.md
├── SCOPE.md
├── ARCHITECTURE.md
├── CURRENT_STATE.md
└── ARCHIVE.md
```

Current status:

* `VISION.md` — CREATED.
* `SCOPE.md` — CREATED.
* `ARCHITECTURE.md` — CREATED.
* `CURRENT_STATE.md` — CREATED.
* `ARCHIVE.md` — CREATED (contains archived Foundation 0 material; the older "PENDING INITIALIZATION" status was stale and was reconciled 2026-11-15).

Public-facing `README.md` — CREATED.

---

## 6. Established Decisions

The following decisions are currently considered established:

### Product

* Project name: **ToroidAMP**.
* Project will be open source.
* Primary language: **Python**.
* Target platforms: **Windows and Linux**.
* Local music files are the primary content source.
* Visualization is a core product feature.
* Fullscreen visualization is required for V1.
* Tracker-module playback is required for V1.
* Current-playlist workflow is preferred over music-library management.
* Playback must continue while the main window is minimized or hidden.
* System-tray operation is part of the V1 target.

### Persistence

* No database is currently required.
* Lightweight configuration/session persistence is preferred.
* JSON or equivalent structured storage is the current direction.
* M3U/M3U8 is the preferred playlist direction pending implementation validation.

### Architecture

* Playback and visualization must remain independent.
* Visualizers should consume normalized audio-analysis data rather than decode audio themselves.
* Platform-specific behavior must remain isolated.
* A formal third-party plugin system is not required for V1.
* Extensibility should first emerge from proven internal contracts.

---

## 7. Existing Technical Assets

ToroidAMP is a new project but does not begin without prior experimental work.

The existing **MetalWar-Installer** repository contains candidate source material for extraction and adaptation.

Known relevant areas include:

### Audio

Existing Python/Pygame playback code already demonstrates:

* music playback;
* playlist handling;
* next/previous navigation;
* volume control;
* MP3/OGG playback;
* MOD/XM/S3M/IT playback.

### Visualization

Existing visual work includes:

* starfields;
* particles;
* geometric transformations;
* pseudo-3D/wireframe rendering;
* spectrum-related behavior;
* beat-reactive effects.

This code is considered a **donor implementation**, not ToroidAMP architecture.

No existing component is automatically accepted unchanged.

---

## 8. Current Architectural Direction

Current conceptual flow:

```text id="zz1gt8"
Audio File
    │
    ▼
Playback / Decoder
    │
    ▼
PCM
    │
    ├──────────────► Audio Output
    │
    ▼
Audio Analysis
    │
    ▼
Normalized AudioFrame
    │
    ▼
Visualizer
    │
    ▼
Embedded / Fullscreen Render
```

UI, playlist, session persistence, and platform integration surround this pipeline without owning its internal responsibilities.

---

## 9. Provisional Decisions

The following directions are promising but are **not yet closed architectural decisions**:

### UI

**PySide6 / Qt**

Current leading candidate for the desktop interface.

Needs validation with:

* visualization embedding;
* fullscreen;
* system tray;
* Windows packaging;
* Linux packaging.

### Existing Rendering

**Pygame**

Existing visualizers are Pygame-based.

Pygame may remain part of the visualization implementation if integration with the production UI proves practical.

This must be tested rather than assumed.

### Tracker Playback

Existing Pygame playback already demonstrates tracker-module support.

A dedicated solution such as `libopenmpt` may provide better control and PCM access.

No final decision has been made.

---

## 10. Open Decision Gates

The following decisions currently block or influence implementation architecture.

## 10. Established & Closed Decision Gates

### AUDIO-001 — Conventional Playback Backend
* **Decision**: `sounddevice` + `soundfile` / `miniaudio` streaming output callback.
* **Status:** CLOSED (Validated with WAV, MP3, OGG, FLAC).

### AUDIO-002 — Tracker Module Decoder Engine
* **Decision**: Native `libxmp` ctypes decoder rendering tracker files to normalized float32 PCM. RC-069-002B (see `docs/release/RC_069_002B_tracker_libxmp.md`): the originally-planned `libmodplug` backend was found to have never actually been available anywhere in this project's toolchain and was replaced with `libxmp`, which pygame-ce (an existing required dependency) already bundles as a real, present Windows DLL.
* **Status:** CLOSED (Validated with real MOD, XM, IT files; S3M architecturally supported by libxmp but untested — no real S3M fixture was available).

### AUDIO-003 — PCM Access & Analysis Handoff
* **Decision**: Thread-safe circular snapshot buffer (`AnalysisHandoff`) isolating audio callback from UI/analysis.
* **Status:** CLOSED (~17us push overhead, ~0.8us snapshot overhead).

### ANALYSIS-001 — AudioFrame Contract
* **Decision**: Normalized `AudioFrame` (`rms`, `peak`, `bass`, `mids`, `treble`, `spectrum`, `waveform`, `beat`, `strong_beat`).
* **Status:** CLOSED (Report in `02_audio_pipeline_tracker_pcm.md`).

### ANALYSIS-002 — Beat Detection
* **Decision**: Dynamic sliding-window energy variance detector with bass transient thresholding.
* **Status:** CLOSED (Transient-reactive, explicit BPM excluded from V1).

### VIS-001 — Existing Visualizer Audit
* **Decision**: Extract `Starfield`, `Toroid 3D` (`GeometricTransformer3D`), `RetroGrid`, and adapt `SpectrumAnalyzer`.
* **Status:** CLOSED (Report in `01_technical_reconnaissance.md`).

### VIS-002 — Rendering Integration
* **Decision**: Pygame offscreen surface transfer to PySide6 `QImage` / `QPixmap`.
* **Status:** CLOSED (~1.27ms transfer overhead at 800x600).

### UI-001 — PySide6 Validation
* **Decision**: PySide6 confirmed as desktop GUI framework.
* **Status:** CLOSED.

### RUNTIME-001 — Concurrency / Scheduling
* **Decision**: High-priority audio callback decoupled from UI render loop via thread-safe PCM snapshotting.
* **Status:** CLOSED.

### PACKAGE-001 — Distribution
* **Decision**: PyInstaller / Nuitka desktop packaging.
* **Status:** DEFERRED.

---

## 11. Current Risks

### Cross-Platform Library Loading
`libxmp` and PortAudio must be resolved reliably on both Windows and Linux via automatic wheel fallback or `ctypes.util.find_library`.

---

## 12. Completed Work — Production Cut 2

**Production Cut 2 — Desktop Lifecycle & Session Persistence**
STATUS: CLOSED

Implemented production desktop lifecycle:
* System tray presence (`ToroidTrayIcon`) with quick transport and status.
* Clear close-to-tray vs. explicit shutdown semantics.
* Atomic JSON session persistence (`SessionManager`) at standard OS config paths.
* Safe playback startup policy (restores queue, index, volume without surprise autoplay).
* Off-screen screen geometry clamping and recovery.
* Zero-overhead visualizer suspension when hidden to tray.

---

## 13. Next Cut

**Current next step:** Independent review and a separately authorized Windows stable ONEDIR validation remain pending. The source version is `1.0.0`, but no stable ONEDIR or installer has been built and publication is not authorized.

### Historical Plan — Production Cut 3 — Visualizer Expansion & Demoscene Effects

The following status labels and pending gates are retained from an earlier planning record. They are historical, not current project status; consult §2 and `CHANGELOG.md` for current outcomes.

Historical status at that time: ACTIVE.

Completed promotion & polish:
* **VIS-001**: Deep Field & ToroidAMP Floor promoted to production. (CLOSED)
* **VIS-002**: Production Visual Polish, RETINA Controls & Jack Final Perceptual Tuning. (CLOSED)
* **EXP-GL-001**: GPU Visualizer Foundation Probe. (CLOSED - GO)
* **EXP-VISLAB-001**: GPU Visualizer Authoring Lab Foundation. (CLOSED - GO)
* **EXP-VISLAB-002**: Real-World External GLSL Compatibility Gate. (CLOSED - PASS)
* **GPU-OFFICIAL-001**: First Official GPU Visualizer — Toroid Identity. (CLOSED - PASS)
* **GPU-PROD-001**: RETINA MELT GPU Host Integration + Live Tune Controls. (CLOSED - PASS)
* **EXP-VISLAB-003**: GPU Visualizer Authoring Lab Foundation II (Controls + Presets). (CLOSED - PASS)
* **GPU-PROD-002**: RETINA MELT Integrated Shader Lab (Real-Audio GPU Authoring Surface). (IMPLEMENTED — FINAL HUMAN MICRO-GATE PENDING)
  - Full authoring surface integrated directly into RETINA MELT via `[ ⚗ LAB ]` HUD button and `L` shortcut.
  - Three distinct interaction depths: HUD (listening), TUNE (adjusting), LAB (authoring).
  - Strict mutual exclusivity: `TUNE XOR LAB` with unified underlying parameter model.
  - Scoped dark cyberpunk stylesheet for `QColorDialog` (`_open_styled_color_dialog`), guaranteeing high-contrast cyan/amber text on dark slate backgrounds without affecting native dialogs.
  - Authoritative visualizer switch contract: navigating away via `MODE` button or `M` shortcut immediately dismisses the visualizer-specific `LAB` workbench (and stale `TUNE` panels).
  - Local Level-1 GLSL shader loading from `user_shaders/` with clear `MODE: LOCAL — <NAME>` provenance.
  - Full Foundation II typed parameter rack (float sliders, bool toggles, color pickers) and preset save/load.
  - Hot reload (`R`) keeps active workbench open and isolates compile failures without interrupting music playback.
  - Official visualizer registration expanded: Toroid Identity + Cyber Bloom.
  - Session persistence boundary: official visualizer parameters persist across restarts; local shaders remain temporary non-destructive overrides.
* **GLSL-EVERYWHERE**: Official NORMAL Integration & Linux RETINA Stabilization. (IMPLEMENTED — Windows-validated; Linux manual validation pending)
  - Official GPU visualizers (Toroid Identity, Cyber Bloom, Audio Reactive Reference) now render directly in NORMAL mode on the same production `GLVisualizerCanvas` RETINA MELT and the Lab use — no second GLSL renderer, no placeholder. Arbitrary user shaders remain excluded from NORMAL (RETINA MELT + Lab only).
  - Root-caused and fixed the Linux RETINA MELT user-shader black-output bug: `_load_local_shader_dialog` loaded before showing the GPU canvas, hitting `load_shader_file()`'s deferred-compile branch on platforms where a hidden `QOpenGLWidget` isn't realized yet; reordered to match the already-correct official-visualizer path.
  - Production startup now requests an explicit OpenGL 3.3 Core Profile surface format, closing a divergence from the Lab's own entry point.
  - Documented the shared production shader contract (Lab/RETINA/NORMAL all compile through the same `classify_and_wrap_source()` + `GLVisualizerCanvas.load_shader_file()` path) in `docs/visualizers/10_retina_gpu_integration.md`.
* **LINUX-AUDIO-001**: Linux Audio Reliability & HP Baseline Validation. (CLOSED — bare-metal-validated on Ubuntu/HP: `device=pipewire`, `negotiated_blocksize=0`, clean music playback, official GLSL visualizers working. At that time Linux TTS remained broken; the later AUDIO-QOL-001 recorded welcome supersedes that status.)
  - Root-caused Linux bare-metal playback stuttering to a fixed 512-frame `blocksize` plus reliance on PortAudio's ALSA `default` device, which routes through an extra userspace buffering chain sitting below PipeWire's own graph (invisible to `pw-top`'s XRUN accounting). Now negotiates blocksize (`blocksize=0`) and prefers a device named `pipewire` when present, via a capability check (`sounddevice.query_devices()` by name) — no HP-specific device IDs, no distro branching.
  - Also vectorized the real-time audio callback's fade-envelope computation, removing a per-sample Python loop that ran even when the envelope was constant.
  - Historical TTS diagnosis, superseded by AUDIO-QOL-001: a pyttsx3/eSpeak ctypes callback raised `ReferenceError: weakly-referenced object no longer exists` when the synthesis engine was released too early. The then-current workaround retained it for its natural lifetime. A separate audibility issue was also observed at the time on Ubuntu/Wayland.
* **PLAYBACK-STATE-001**: Playback State & Interaction Stabilization. (CLOSED — bare-metal-validated on both Windows and Ubuntu: STOP semantics correct, timeline/seek responsive and correct, official GLSL visualizers functional.)
  - Root-caused the Windows STOP-auto-advance bug: a fade-out stop completes asynchronously in the audio callback by setting the same `STOPPED` state natural end-of-track uses; the playlist auto-advance check couldn't tell them apart. Added an explicit one-shot natural-EOF flag (`PlayerEngine.consume_natural_eof()`) that only genuine decoder exhaustion sets — STOP/pause/seek never do.
  - Root-caused seek-near-EOF spurious advance and Ubuntu timeline sluggishness/audio interruption to the same underlying defect: `seek()` called the decoder synchronously from the UI thread, racing the audio callback's unsynchronized `read_frames()` on the same decoder handle. Seeking while PLAYING now defers to the audio callback (the decoder's sole owner while active), naturally coalescing rapid drags.
  - Fixed the MINI volume popup's speaker-button toggle: Qt's own popup auto-dismiss (any outside click, including the toggle button's own second click) fires before the button's click handler runs, so the handler always saw "already hidden" and reopened it. Fixed with a short debounce.
* **UBUNTU-WAYLAND-001**: Ubuntu / Wayland Integration & Lifecycle Stabilization. (IMPLEMENTED — Windows-validated; Ubuntu re-validation pending)
  - Historical TTS diagnosis, superseded by AUDIO-QOL-001: `pygame.init()` could pre-initialize `pygame.mixer` with unknown defaults, so the former voice path reconfigured the mixer before each announcement.
  - Root-caused Wayland frameless-drag failure: the existing drag implementation used absolute global-position `move()`, which Wayland's compositor security model doesn't permit. Now uses `QWindow.startSystemMove()` on Wayland specifically; X11/Windows keep the existing move()-based drag with MINI edge-snapping intact.
  - Declared `QApplication.setDesktopFileName("toroidamp")` for portable desktop-identity association; documented (not faked) that a GNOME/Wayland-style dock icon still requires a packaged, installed `.desktop` file — out of this cut's scope.
  - Root-caused and fixed a `QOpenGLTexturePrivate::destroy() called without a current context` shutdown warning: both `GLVisualizerCanvas` instances are child widgets, so closing their parent windows never delivered `closeEvent()` (and its GPU cleanup) to them. `WindowManager.shutdown()` now releases both canvases' GPU resources explicitly and deterministically while their contexts are still current.
  - Startup busy-cursor report: audited, no cursor-override code found anywhere in the codebase and no obvious startup-blocking cause identified; not reproducible without physical Ubuntu access this session. Classified NOT_REPRODUCED / ENVIRONMENT_LIMITATION, left untouched.
* **UBUNTU-WAYLAND-002**: Desktop Composition & Dialog Reliability. (IMPLEMENTED — Windows-validated; Ubuntu manual re-validation pending)
  - Historical TTS diagnosis, superseded by AUDIO-QOL-001: intermittent silent relaunches were attributed to the former mixer's PipeWire connection lifecycle; that implementation explicitly quit and serialized mixer use.
  - Root-caused Playlist/Visualizer centering on Wayland (instead of docking right-of/below NORMAL): both are `Qt.Window` toplevel surfaces, and the base Wayland/xdg-shell protocol has no request for a client to set a toplevel's absolute position — only interactive move (drag), already used via `startSystemMove()`. The existing docking math (`realign_docked_modules()`) was already correct and needed no change; this is a genuine, undocumented-until-now protocol limitation with no portable Qt-level fix, so it's documented in place rather than worked around.
  - Fixed the GLSL Lab's LOAD dialog appearing behind the Lab window on Wayland: forces Qt's own non-native file dialog specifically on Wayland (all three Lab file dialogs), avoiding a dependency on the `org.freedesktop.portal.FileChooser` DBus service whose parent-window handoff isn't reliably wired up in this environment. Windows and Linux/X11 keep the native dialog.
  - Portal app-ID registration warning and file-dialog navigation slowness: not independently reproducible outside a real Wayland compositor (this cut's work was done on Windows). Classified DESKTOP_INTEGRATION / PENDING_MANUAL_VALIDATION — the Lab dialog fix above removes the portal round-trip for Lab file dialogs specifically, which should also address the observed slowness there, but this needs confirmation on real Ubuntu hardware. `setDesktopFileName("toroidamp")` was left untouched.
  - Historical test-only incident before AUDIO-QOL-001 removed TTS: a `comtypes` COM cross-thread garbage-collection crash was traced to an unjoined real TTS worker in `test_fix_001.py::test_voice_service_isolation`; joining that worker closed the original test-hygiene defect.
* **RELEASE-BLOCKERS-001**: Ubuntu TTS, User GLSL & Wayland Unified Chassis. (CLOSED — physically validated on Ubuntu/Intel/Wayland + Windows)
  - **LINUX-GLSL-001**: Intel/Mesa User Shader Black-Render Fix (CLOSED — normalized uninitialized local variables and Shadertoy inout vec4 parameters).
  - **LINUX-DIALOG-001**: Canonical Non-Native Dialog Options on Wayland (CLOSED — unified platform_file_dialog_options() across all 9 dialog call sites).
  - **LINUX-CHASSIS-001**: Wayland Unified Chassis Auxiliary Module Resize & Layout Stabilization (CLOSED — interactive edge-resizing on embedded modules with zero geometry drift across transitions).
  - **LINUX-TTS-001**: Startup Voice Identity Announcement on Linux (historical: CLOSED — DEFERRED_ON_LINUX for v0.667; superseded by AUDIO-QOL-001). The former pyttsx3/eSpeak startup synthesis was deferred on Linux and retained on Windows SAPI5; synthesis and the related platform-specific implementation have since been removed in favor of the official OGG recording.

---

## 14. Documentation Lifecycle

At the end of every significant development cut:
1. Evaluate whether operational project state changed;
2. Update `CURRENT_STATE.md` only when necessary;
3. Move completed historical context to `ARCHIVE.md` when it no longer belongs here;
4. Update `ARCHITECTURE.md` when architectural truth changes;
5. Update `SCOPE.md` only through explicit scope decisions.

---

## 15. Historical Release Snapshot — v0.669

The snapshot below is historical v0.669 release-gate context, retained for audit traceability. The current RC1 status is recorded above.

```text
TOROIDAMP

Foundation 0 — Project Definition               CLOSED
Foundation I — Technical Reconnaissance           CLOSED
Foundation II — Audio & Tracker Prototype         CLOSED
Production Cut 1A — Core Extraction & Skills      CLOSED
UI Direction Gate D.1 — Mini & Experience Scale   CLOSED
Production Cut 1B — Primary Player Implementation CLOSED
Production Cut 2 — Desktop Lifecycle & Session    CLOSED
FIX-001 — Startup Lifecycle & Voice Identity      CLOSED
Production Cut 3 — Visualizer Expansion           CLOSED
  - VIS-001: Deep Field & Floor Promotion         CLOSED
  - VIS-002: Production Visual Polish & RETINA    CLOSED
v0.666 — NORMAL UX & Interaction Polish           CLOSED
RELEASE-BLOCKERS-001 — Linux Stabilization Gate    CLOSED
  - LINUX-GLSL-001: Intel/Mesa Shader Fix         CLOSED
  - LINUX-DIALOG-001: Wayland Non-Native Dialogs  CLOSED
  - LINUX-CHASSIS-001: Wayland Module Resizing    CLOSED
  - LINUX-TTS-001: Linux Startup Voice Deferral   HISTORICAL / SUPERSEDED BY AUDIO-QOL-001
RELEASE-POLISH-0.667 — Presentation & Readiness   CLOSED
RELEASE-GATE-0.667 — Release Artifact Validation   CLOSED
  - RELEASE-GATE-0.667-LINUX: Native Linux ONEDIR PASS
  - RELEASE-GATE-0.667-WINDOWS: Native Windows ONEDIR PASS
RELEASE-CLOSEOUT-0.667 — Final Assembly & Publication   CLOSED
  - Windows archive/checksum: STAGED
  - Linux archive/checksum: STAGED
  - v0.667: READY_FOR_PUBLICATION
Visualizer Roster Expansion, UX-005, DSP-001 (v0.669)   CLOSED
RELEASE-GATE-0.669-WINDOWS — Native Windows ONEDIR      PASS
  - Windows archive/checksum: STAGED (release/0.669/)
  - Linux: DEFERRED (remains at v0.667)
  - v0.669: READY_FOR_PUBLICATION (Windows only)
QoL-001 — Shuffle-aware initial playback (65f94a1)     CLOSED / ACCEPTED
QoL-002 — Playlist search toolbar button             CLOSED / MANUAL PASS
QoL-006 — Playlist Play Next Queue I                CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
QoL-007 — Playback History I                       CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
QoL-008 — Sleep Timer I                             CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
GPU-LIFECYCLE-001 — OpenGL context reinitialization safety CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
RETINA-EXIT-001 — Native close routing CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
QoL-009 — RETINA MELT Display Placement I            CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS
DSP-002 — Graphic Equalizer + Preamp               AUTHORIZED / WINDOWS 1.0
DSP-002A — Equalizer Filter Processor Probe         CLOSED / AUTOMATED PASS / REVIEW PASS
BASELINE-REPAIR-001..006 — Test/doc reconciliation     IMPLEMENTED / REVIEW PASS
  - Integration validation: COMPLETE / PASS (51/51 modules; 730 PASS, 0 FAIL, 113 subtests, 3 skips)
  - Human validation: COMPLETE / PASS (5/5)
  - Batch closure: CLOSED / COMMITTED (93db09d)
  - Release publication: NOT AUTHORIZED

Historical next-step note from that snapshot: continue only under a later explicitly authorized Windows 1.0 cut; publication was not authorized.
```






