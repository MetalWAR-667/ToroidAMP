# Changelog

All notable user-facing changes to ToroidAMP are documented here.
Format loosely inspired by [Keep a Changelog](https://keepachangelog.com/).
Changes not yet part of a published version are listed in the top section,
before the versioned entries.

ToroidAMP `1.0 RC1` is publicly available as an experimental pre-release. Stable Windows `1.0.0` is being prepared and has not been published.

**Historical version note (v0.666):** ToroidAMP was downgraded from the
internal working version 0.69 to **v0.666** before the first public release.
That decision reflected the state of Linux support, packaging, and UX at the
time; it does not describe the current RC1 version.

## [Unreleased]

### Added
- **DOCS-001A — Public README & User Guide — CLOSED / MANUAL PASS / REVIEW PASS**: refreshed `README.md` and `HOWTOUSE.md` for the public Windows `1.0.0rc1` pre-release, with current user workflows, execution options, and platform limits; stable Windows `1.0.0` remains unpublished.
- **VERSION-002 — Internal Version Alignment / RC1 — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: the canonical project version was aligned to `1.0.0rc1` for RC1; runtime version reporting and startup logging use the existing resolver, and Metal confirmed the startup log reports `1.0.0rc1` while the Normal player label remains `v1.0`. RC1 is now publicly available as an experimental pre-release. Stable `1.0.0` source preparation is recorded separately below. Prerelease support in `tools/bump_version.py` remains DEFERRED; it is not required for this controlled promotion.
- **VERSION-001 — Normal Player Version Label — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: the Normal player header shows `v1.0` in the Default text identity and Cyber Yellow wordmark variant. Mini and RETINA are unchanged. Metal confirmed 4/4 manual checks; automated UI/theme and mode regressions passed 53 tests, and independent review passed.
- **DSP-002D — Live EQ Controls & Windows ONEDIR Validation — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: live band/preamp edits and non-Flat presets activate the EQ; Flat applies 0 dB bands and preamp while preserving the existing Bypass state. Reset Flat restores Flat/bypass, and explicit Bypass remains independent. Validation: 35 DSP-002D tests PASS; related DSP/Playback/RETINA regressions 186 PASS + 8 subtests. Metal confirmed 8/8 checks on the earlier ONEDIR and 5/5 focused Flat/Bypass checks on the rebuilt ONEDIR under `tamp`. Reported tracks: `Diamond Head - In The Heat Of The Night.mp3` (44 kHz, 320 kbps), `tubularbells-metal hr.mod` (44 kHz, 2 kbps reported), and `dalezy-lotus_drei_remix.xm` (44 kHz, 4 kbps reported); the physical output device was not identified. No individual validation is claimed for WAV, FLAC, OGG, S3M or IT. The synthetic callback benchmark covered 54 configurations; worst p95 was 54.945% and maximum 76.320% of the block deadline. These figures do not guarantee underrun-free playback on physical devices.
- **DSP-002C — Equalizer UI, Presets & Persistence — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: added an independently movable, theme-aware EQ panel from the player's EQ chip. It applies the existing PlayerEngine settings API live, offers Flat, Rock, Electronic, Vocal and Bass Boost, and stores bypass, ten band gains, preamp and the resolved preset/Custom identity in the existing atomic session file. Metal confirmed functional UI and playback/listening checks, RETINA visibility behavior and dark native title bar in both themes. Preset curves are conservative starting values, not objectively characterized sound profiles; manual listening does not measure distortion or guarantee underrun-free operation on every device.
- **DSP-002B — Playback Integration I — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: integrated the isolated 10-band processor into the existing PlayerEngine signal path after per-track normalization and crossfade mixing, before transport fades, AnalysisHandoff, master volume, and the existing safety limiter. EQ defaults to Flat/0 dB/bypass; DSP-002B itself added no UI or persistence (now supplied by DSP-002C). Settings are prepared outside the callback and smoothed by DSP-002A's 30 ms dual-bank transition. Different-rate crossfades retain their existing normal-load fallback, now executed after releasing the playback lock. Metal confirmed 7/7 manual checks; independent review passed. The synthetic benchmark does not quantify distortion or guarantee no underruns on every device. Added a source-only real-track audition helper, excluded from the application entry point and frozen build.
- **QoL-009 — RETINA MELT Display Placement I — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: Preferences saves a logical display identity and RETINA resolves it on entry, falling back to the primary screen when the saved display is missing or ambiguous. The window is not moved while fullscreen; disconnecting its active screen restores the player. Metal confirmed 8/8 manual functional checks and the independent review passed. Native OpenGL context recreation/cleanup/shader recovery remains explicitly unverified as a residual validation risk; the functional checks do not establish native context recreation. **RETINA-QOL-010 — Dual Display Player Visibility** and **RETINA-QOL-011 — RETINA MELT Clean View** remain post-Windows 1.0 proposals, PROPOSED / DEFERRED, with no implementation authorization.
- **Sleep Timer I (QoL-008)**: added a session-only sleep timer in Preferences with 15, 30, 60, and 90-minute choices. Its checkable control starts or cancels the timer; changing the duration replaces the active countdown. A Qt timer refreshes the display while a monotonic deadline measures elapsed time. Expiry requests the existing playback Stop (including its fade policy) only when music is PLAYING or PAUSED; it never exits the app or changes system power state. A separate source-only developer launcher can inject a 10-second duration for manual validation; it is not part of the PyInstaller entry-point dependency graph.
- **Playback History I (QoL-007)**: added a session-only list of the 50 most recent successful playback starts, newest first. Repeated plays remain separate entries; pause/resume, queued requests, failed loads, and session restoration do not add history. A read-only History dialog is available from the system tray and follows the Default and Cyber Yellow themes.
- **Playlist Play Next queue (QoL-006)**: added a FIFO, runtime-only queue of Playlist entry requests. Manual Next and natural track completion consume the same queue before ordinary Shuffle/Repeat navigation; requests do not reorder the playlist, start playback while stopped, or persist between sessions. Queue targets are resolved by entry identity after reordering and invalidated by removal/clear. Existing crossfade routing receives the resolved target through the established playback path.
- **Deferred audio output switching (QoL-005B)**: PlayerEngine resolves the saved name + Host API identity only when opening a stream, validates its 2-channel float32 format at the track sample rate, and falls back to the existing platform default route if the request is missing or incompatible. A request changed during playback remains pending until Stop completes; active music and welcome streams are not migrated. A native stream close failure blocks replacement streams. Preferences now distinguishes requested, active, pending, and fallback routes.
- **Audio output inventory and preference (QoL-005A)**: Preferences lists output-capable PortAudio devices with Host API labels and persists a logical name + Host API identity in `session.json`. Runtime indices are re-resolved when enumerated. Missing or ambiguous identities fall back to the displayed System Default while retaining the saved preference. QoL-005B now applies the requested identity only when a new stream opens.
- **Preferences foundation (PREF-FOUNDATION-001)**: added a reusable, theme-aware Preferences dialog accessible from the system tray, with a persistent `Play welcome announcement` toggle. The setting defaults to on for new or legacy sessions and controls only the next normal startup; playback already in progress is unaffected. Rebuilding the tray menu on theme changes now replaces actions instead of duplicating them.
- **Playlist Context Menu (QoL-004)**: extended the track menu with Play and Remove from Playlist while retaining QoL-003's Open File Location action. Both Playlist menus now share the M3U dark QSS, using the active Default or Cyber Yellow palette. Play reuses the existing double-click signal path; removal reuses canonical-index playlist removal, applying the visible selection when the clicked row is selected or only the clicked row otherwise. Files on disk are never deleted.
- **Open Track Location (QoL-003)**: added a single-action Playlist context menu that opens Windows Explorer with the file under the pointer selected. The initial invocation opened Documents; the correction passes `/select,` separately from the canonical absolute path, and Metal confirmed the corrected behavior manually. Focused automated regression passes; playlist and playback state are unchanged.
- **Recorded startup welcome (AUDIO-QOL-001)**: replaced the fixed startup TTS synthesis with the bundled OGG recording. Playback remains asynchronous, does not autoplay music, and degrades quietly if the recording cannot be decoded or played; removed the now-unused TTS runtime dependencies.
- **Shuffle-aware initial playback (QoL-001, commit `65f94a1`)**: with shuffle enabled, initial Play and Next/Previous from an unset position start from the first item in the active shuffle order. Explicit track selection, Stop/Play-again, and stopped session restoration are unchanged. 16 focused automated tests and nine human checks passed.
- **Playlist search toolbar button (QoL-002)**: a compact magnifier button immediately before M3U toggles the existing quick search bar. Clicking again clears the filter, hides the field, and restores list focus; Ctrl+F and Escape behavior are unchanged. 25 focused UX-005 tests (9 in the UX-005C class) and manual validation passed.

### Fixed
- **DSP-002C — RETINA MELT / Equalizer visibility — IMPLEMENTED / AUTOMATED PASS / MANUAL PASS**: entering RETINA MELT temporarily hides the EQ panel and remembers whether it was visible. The existing normal exit, Alt+F4, and display-disconnect transitions restore it only when it was open before entry. Shutdown clears the restoration request; EQ settings and playback are unchanged. Metal confirmed the visibility correction manually.
- **DSP-002C — Equalizer native window chrome — IMPLEMENTED / AUTOMATED PASS / MANUAL PASS**: requests Windows DWM dark mode for the existing native title bar (with the supported attribute fallback), retaining native movement, focus and close behavior. Other platforms keep their existing native chrome; Metal confirmed the result in Default and Cyber Yellow.
- **DSP-002C — EQ session validation isolation — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: out-of-range or malformed EQ values, including extremely large JSON integers, now restore Flat/0 dB/bypass without discarding valid playlist or preference data from the same session. Regression coverage confirms the session remains intact for oversized integers, NaN, infinity, booleans and wrong types.
- **RETINA-EXIT-001 — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: Native close/Alt+F4 while RETINA MELT is visible now routes through the existing `exit_requested` transition, restoring the chassis without stopping playback or releasing the reusable GPU canvas. Metal confirmed playback continuity, reentry, and tray Exit on Windows; explicit tray shutdown still performs authoritative application and GPU cleanup.
- **GPU-LIFECYCLE-001 — CLOSED / AUTOMATED PASS / MANUAL PASS / REVIEW PASS**: `GLVisualizerCanvas` subscribes to cleanup for each OpenGL context generation and drops context-bound shader references together with textures, VAOs, and VBOs while that context is current. Metal confirmed GPU rendering and RETINA reentry on Windows. Automated mocks do not verify native context recreation; that remains a required QoL-009 validation. No native context destruction is forced by these tests.
- **Short-title marquee bound (BASELINE-REPAIR-003)**: non-overflowing titles now drift by `min(28px, spare_width)` instead of forcing 28 px in near-fit cases. A title that exactly fills its container stays still rather than drifting out of view; overflow scrolling is unchanged. Human UX validation: 5/5 PASS (reported by Metal).
- **Test-process native crash (BASELINE-REPAIR-001)**: the reproducible crash in `test_rc_polish_001.py` was caused by a leaked PortAudio stream; the test now completes the DSP-001A 25 ms transport micro-fade and releases its stream. The exact native teardown mechanism remains a hypothesis.

### Internal / Test Maintenance
- **DSP-002A — Equalizer Filter Processor Probe — CLOSED / AUTOMATED PASS / REVIEW PASS**: added an isolated NumPy 10-band stereo peaking-EQ processor with a preamp, transparent Flat/bypass paths, stateful block processing and smoothed parameter changes. Metal confirmed a manual regression PASS for existing playback; this is not EQ listening validation. The probe is not connected to playback and adds no UI, presets, persistence or limiter changes.
- **Donor-isolation guard (BASELINE-REPAIR-002)**: distinguishes first-party MetalWar Credits resources from real MetalWar-Installer dependencies, with negative controls sharing the production-scan detector.
- **GPU visualizer tests (BASELINE-REPAIR-004)**: Cyber Bloom and Toroid Identity resolve by stable `get_id()`; the UX-005 `V` shortcut path is exercised and the obsolete M-to-cycle expectation is removed.
- **Tracked shader fixtures (BASELINE-REPAIR-005)**: mandatory shader tests use project-owned fixtures under `tests/assets/shaders/` instead of ignored `user_shaders/`; real compile/render coverage and malformed-GLSL rejection are retained. `iChannel0..3` remains DEFERRED / NOT AUTHORIZED.
- **Changelog convention (BASELINE-REPAIR-006)**: a single unreleased section is maintained for post-release changes.

### Known Limitations
- Maintenance-batch integration validation and human validation are **COMPLETE / PASS** (51/51 modules; 730 PASS, 0 FAIL, 113 subtests, 3 expected skips). The batch is **CLOSED / COMMITTED (`93db09d`)**; release publication is **NOT AUTHORIZED**.
- The baseline closure used the documented per-file CRLF staging exception; repository EOL policy is deferred. See `docs/maintenance/BASELINE_REPAIR_2026-11-15.md`.
- Deferred test-hardening items are recorded in the maintenance record.

## [1.0.0] — PREPARATION / NOT RELEASED

This is a release-note draft for the stable Windows 1.0.0 publication. It records the source version and documentation preparation only; no stable package has been built, validated, or published. Use the public RC1 release for the currently available Windows pre-release.

### Added
- Mandelbrot Rebellion and Octonion Rebel GPU visualizers, plus the Chaos Attractors CPU visualizer.

### Changed
- Corrected the Spectrum Magma visualizer and refined the EQ panel presentation.

## [0.669] — Visualizer Roster Expansion, Daily-Use UX & DSP Foundation

### Added
- **Daily-Use UX Improvements (UX-005)**:
  - **Input & Media Controls (UX-005A)**: Focused keyboard shortcuts (`Space` for Play/Pause, `Left`/`Right` for ±5s seek, `Up`/`Down` for ±5% volume, `M` for Mute/Unmute toggle, `V` for visualizer mode cycle, `F11` for RETINA MELT fullscreen) with strict input isolation for editable text widgets (`QLineEdit`, `QTextEdit`, etc.) and native Windows global media key integration (`RegisterHotKey` / `QAbstractNativeEventFilter` for hardware Play/Pause, Next, Prev, Stop, Mute).
  - **Enhanced Drag & Drop (UX-005B)**: Recursive, deterministic directory traversal and format-safe drop handling for chassis and Playlist module (supporting single/multiple audio files, nested directories, and `.m3u`/`.m3u8` playlists).
  - **Playlist Quick Search (UX-005C)**: `Ctrl+F` incremental search bar in Playlist module with view-only filtering, canonical index binding via `Qt.UserRole`, seamless double-click/delete operations on filtered rows, and full playlist restoration on `Escape`.
  - **Track Change OSD (UX-005D)**: Compact, transient, non-focus-stealing on-screen display (`TrackChangeOSD`) displaying track title and format badge (`XM`, `MOD`, `MP3`, `FLAC`, etc.) with in-place rapid updates and ~2.5s auto-dismissal.
- **Playback Continuity, Crossfade & Loudness Foundation (DSP-001)**:
  - **Transport Micro-Fades (DSP-001A)**: 25 ms sample-accurate gain ramps on Pause, Stop, and Seek to eliminate digital clicks and pops without blocking the UI thread, losing decoder position, or disturbing volume-independent visualizer reactivity.
  - **Gapless & Crossfade Playback (DSP-001B)**: Seamless gapless transitions at natural EOF and configurable equal-power crossfading (`OFF`, `0.5s`, `1.0s`, `1.5s`, `2.0s`) with multi-decoder mixing, short-track clamping, and pre-user-volume mixed visualizer handoff.
  - **Loudness Normalization & Safety Limiter (DSP-001C)**: Optional ReplayGain tag extraction, conservative fallback RMS leveling ($[-6.0\text{ dB}, +6.0\text{ dB}]$), transparent soft-knee safety limiter for peaks $> 0.95$ strictly bounded to $(-1.0, 1.0)$ with zero clipping, and session persistence for DSP preferences.
- Nine new visualizers, cycled the same way as every existing one:
  - **Geometric Morph** — 3D wireframe mesh morphing with parametric shape blending, plasma-colored edges, and particle spark ejection on transients.
  - **Matrix Rain** — code rain where each column is a live readout of one frequency band; a column's head glows white-hot and the whole stream falls faster with the music.
  - **X-Wing Squadron** — audio-reactive spaceship battle over a 3D perspective grid floor; strong beats spawn squadrons, bass drives formation flying.
  - **Spectrum LED Bars** — a segmented LED-style spectrum analyzer.
  - **MetalWar Credits** — a demoscene credits/tribute showcase: a floating pulsing emblem, 3D starfield tunnel, circular audio-reactive equalizer halo, and a classic sine-wave scrolling credits banner.
  - **Spectrum Magma (GPU)**, **Hyper Torus Raymarch (GPU)**, **Spectrum Panorama (GPU)**, **Neon City Spectrum (GPU)** — four new official GPU/GLSL visualizers, rendering through the same shared production shader pipeline (`classify_and_wrap_source()` + `GLVisualizerCanvas`) as every other official visualizer.

### Changed
- **Deep Field** reworked into a hyperspace warp tunnel: stars now project as a radial 3D field with long luminous warplines that accelerate outward, strong beats trigger a hyperspace "jump" flash with chromatic fringe, and the field keeps a steady cruise during silence instead of fully stopping.
- **Neon City Spectrum**: Added multi-colored cyberpunk glowing neon windows (Electric Cyan, Hot Magenta, Amber Gold, Acid Mint, Violet, Ice White) and symmetric lateral column mapping for balanced frequency reactivity across both sides of the central boulevard.

### Fixed
- **Neon City Spectrum Glitches & Rooftop Artifacts**: Replaced discontinuous distance metric with exact Euclidean 3D box SDF eliminating raymarching overshoots/tearing on bass spikes, fixed rooftop edge halo calculation to follow real building heights, and resolved first-block lateral asymmetry.
- The MetalWar Credits visualizer's emblem (`assets/images/metalwar.png`) never actually rendered — it silently fell back to a plain circle every time. Root cause: loading it called `Surface.convert_alpha()` unconditionally, which requires an active pygame display surface; ToroidAMP never opens one (CPU visualizers render off-screen for Qt, not to a real pygame window), so the call always raised `No convert format has been set`, silently swallowed by a bare exception handler. Now only converts when a display surface actually exists, matching the same fix already used by the X-Wing Squadron visualizer's own logo loading.

- A theme stylesheet syntax error (`color: ##00ff00;`, a stray extra `#`) in the default theme's `theme.qss` made Qt's CSS parser reject the *entire* stylesheet, logging `Could not parse stylesheet` for every widget it was applied to (NORMAL's core widget, Playlist, Visualizer) and silently dropping all of that stylesheet's rules everywhere.
- The GLSL Lab's automatic parameter-discovery system could mistake a shader's own internal loop state (e.g. a raymarch distance accumulator declared `float d = 0.0;` immediately before a `for` loop that does `d += ...` every iteration) for a genuine tunable constant, exposing it as a Lab slider. At its auto-generated default this was a harmless no-op, but moving that slider even once — or an automatic "MUSICALIZE" audio-binding pass — would silently corrupt the loop's starting value every frame. Affected at least two shipped shaders (Neon City Spectrum's raymarch `d`/`matId`, and the bundled `apollo_spiral` sample's fractal weight `w`). Parameter discovery now checks whether a candidate variable is reassigned anywhere later in the shader before promoting it; genuine constants (never reassigned) are unaffected.
- **DSP-001C's safety limiter ran on the wrong signal**: it was applied to the audio stream *before* the master volume multiply, instead of after. Since the limiter's threshold is 0.95, any track whose raw decoded samples reach full scale (1.0 — common; many masters peak at exactly 0 dBFS) had its gain permanently shaved by ~1.3% on every sample, at *every* volume setting, including when the user had the volume turned down far enough that the actual output was never at any risk of clipping. Volume is now applied first; the limiter runs on the real final output, so it only engages when the output could genuinely clip (e.g. from RMS/ReplayGain leveling gain combined with a high volume setting), and is silent otherwise.

## [0.667] — Cross-Platform Stabilization & Packaging Readiness

### Added
- Canonical Linux desktop integration file `packaging/toroidamp.desktop` defining application category, icon mapping, and non-terminal execution.
- Windows diagnostic launcher `ToroidAMP-Debug.bat` for console-attached troubleshooting.
- Unified Wayland child-widget layout support for auxiliary `PlaylistModule` and `VisualizerModule` inside `UnifiedChassis`.
- Interactive edge-resizing support for embedded Wayland modules with zero geometry drift across `NORMAL <-> MINI` transitions.
- Canonical non-native file dialog options helper `platform_file_dialog_options()` specifically for Wayland across all 9 playlist, preset, and shader file dialogs.

### Fixed
- **Linux GLSL Shaders (LINUX-GLSL-001)**: Normalized uninitialized local variable declarations and Shadertoy `inout vec4` parameter signatures that caused black rendering on Intel Mesa / Broadwell GT2 drivers.
- **Wayland File Dialogs (LINUX-DIALOG-001)**: Resolved slow and non-responsive file dialogs under GNOME/Wayland by cleanly delegating to Qt's built-in file dialogs rather than hanging on DBus portal roundtrips.
- **Wayland Chassis Resizing (LINUX-CHASSIS-001)**: Fixed static sizing and lack of edge-resizing on embedded Playlist and Visualizer child widgets under Wayland, locking the top-left NORMAL anchor and adjusting parent grid layout dynamically.
- **Linux Startup Voice (LINUX-TTS-001)**: Cleanly deferred startup voice announcement on Linux due to upstream `pyttsx3` eSpeak asynchronous event loop flaws, preventing background thread overhead, `/tmp` leaks, and native ctypes `ReferenceError` callback crashes on Linux while preserving Windows SAPI5 voice.

### Fixed
- Startup voice playback no longer depends on pygame.mixer/SDL: that
  backend's Linux device lifecycle remained unreliable across repeated
  launches even after explicitly reconfiguring and quitting the mixer
  each time (UBUNTU-WAYLAND-002) — synthesis always succeeded, audible
  playback intermittently did not. Voice playback now decodes the
  synthesized WAV via `soundfile` (the same library music playback
  already uses) and plays it through `sounddevice`, sharing the exact
  device-selection policy already validated for reliable Ubuntu/PipeWire
  music playback. Windows SAPI5 synthesis is unaffected.
- Playlist and Visualizer appeared centered/overlapping instead of docked
  beside NORMAL under Wayland. Root cause: both were independent
  `Qt.Window` top-level surfaces, and Wayland's xdg-shell protocol gives a
  client no way to set an independent top-level's absolute position at
  all — only an interactive drag, already used for NORMAL/MINI via
  `startSystemMove()`. There is no portable Qt-level fix for
  *positioning* a second independent top-level, so on Wayland specifically
  Playlist and Visualizer are now hosted as embedded child widgets inside
  the chassis's own single top-level window instead — Qt's ordinary child-
  widget layout, not compositor window placement, so it sidesteps the
  protocol limitation entirely rather than working around it. Windows and
  X11 keep the existing independent-top-level windows, completely
  unchanged.
- Added a diagnostic to the GLSL Authoring Lab: a user shader that
  compiles and links successfully but paints an all-black frame (reported
  on Ubuntu/Mesa/Intel HD 5500 for some `user_shaders/` content, not
  reproducible on this cut's Windows dev environment despite testing this
  repo's own sample shaders end-to-end on a real GL driver) now logs a
  clear diagnostic and surfaces it in the Lab's error panel, instead of
  looking identical to normal operation. This does not change shader
  compilation or rendering — it only makes an otherwise-silent black
  frame loudly diagnosable.
- A Linux-only bug where a user-provided shader loaded correctly in the
  GLSL Lab but rendered black in RETINA MELT: RETINA's local-shader loader
  called `load_shader_file()` before making the GPU canvas the visible
  page, so on platforms where a hidden `QOpenGLWidget`'s context isn't
  realized yet, the load silently deferred compilation instead of running
  it. Reordered to match the already-correct official-visualizer path.
- Production startup now requests an explicit OpenGL 3.3 Core Profile
  surface format (previously only the GLSL Lab's own entry point did),
  removing a real divergence between the Lab and the production hosts.
- Audible intermittent stuttering during Linux playback on bare-metal
  hardware (validated on an Intel/Mesa Mint machine): the output stream
  requested a fixed 512-frame block size instead of letting PortAudio
  negotiate its own; and PortAudio's ALSA `default` device routes through
  an extra userspace buffering chain (dmix/rate/plug) sitting below
  PipeWire's own graph, invisible to `pw-top`'s XRUN accounting. ToroidAMP
  now lets PortAudio negotiate its own block size and prefers a device
  literally named `pipewire` when present, falling straight through to
  the previous behavior everywhere else (Windows, macOS, non-PipeWire
  Linux). Also removed a per-sample Python loop from the real-time audio
  callback's fade-envelope calculation (now vectorized) — real, if minor,
  extra safety margin on modest hardware.
- The startup voice-identity line could fail on Linux with `ReferenceError:
  weakly-referenced object no longer exists` raised from a `pyttsx3`/eSpeak
  ctypes callback: the synthesis engine was explicitly deleted immediately
  after `runAndWait()` returned, racing a trailing native callback that
  hadn't finished yet. The engine is now kept alive for its natural
  lifetime instead. Windows SAPI5 playback is unaffected.
- Pressing STOP could sometimes skip straight to the next track instead of
  just stopping. Root cause: a fade-out stop completes asynchronously in
  the audio callback (well after `stop()` already returned) by setting the
  same `STOPPED` state a natural end-of-track uses, and the playlist's
  auto-advance check couldn't tell the two apart. Natural end-of-track now
  sets an explicit, one-shot flag that only genuine decoder exhaustion
  raises; STOP (and pause, and seeking) never do.
- Seeking while a track was playing called the decoder's `seek()`
  synchronously from the UI thread, racing the audio callback's own
  unsynchronized `read_frames()` call on the same decoder handle — audible
  as a sluggish, sometimes-interrupted timeline drag, and rarely, a
  corrupted read that looked like the track had spuriously ended. Seeking
  while playing now hands the target to the audio callback, which is the
  only thread that touches the decoder while playback is active; rapid
  successive drags naturally coalesce to the latest position instead of
  each queuing a separate decoder seek.
- The MINI volume popup couldn't be closed by clicking the speaker button
  a second time — Qt's own popup auto-dismiss (any outside click,
  including that second click) fires before the button's own click
  handler runs, so the handler always saw "already hidden" and reopened
  it. Fixed with the standard debounce for this Qt popup pattern.
- The startup voice line synthesized correctly on Ubuntu (confirmed by
  playing the temporary WAV manually) but was never actually heard from
  ToroidAMP itself: `pygame.init()` (already called elsewhere for CPU
  visualizer support) silently initializes `pygame.mixer` with its own
  auto-negotiated defaults before the voice line ever plays, so
  VoiceService's own `if not get_init(): init(our_settings)` guard never
  actually applied its intended configuration in the real startup order.
  The mixer is now explicitly (re)configured every time. A genuine
  "no channel available" case now also logs a clear warning instead of
  the same success message a real playback would produce.
- The frameless NORMAL window couldn't be dragged under Wayland: the
  existing drag implementation computed a target position from global
  mouse coordinates and called `move()`, which Wayland's compositor
  security model doesn't allow a client to do to itself. Dragging now
  uses `QWindow.startSystemMove()` — the portable, Qt-documented
  mechanism for this — specifically on Wayland; X11 and Windows keep the
  existing move()-based drag (including MINI's edge-snapping), which
  already works correctly there.
- A GPU resource warning (`QOpenGLTexturePrivate::destroy() called
  without a current context`) could appear on shutdown: the two
  `GLVisualizerCanvas` instances (NORMAL and RETINA MELT) are child
  widgets, not top-level windows, so closing their parent windows never
  actually delivered `closeEvent()` (and its explicit GPU cleanup) to
  them — their only cleanup path was each canvas's own GL context
  destruction signal, whose timing relative to CPython's own interpreter
  shutdown isn't guaranteed. Shutdown now releases both canvases' GPU
  resources explicitly and deterministically while their contexts are
  still current, before the window/event-loop teardown begins.
- `QApplication.setDesktopFileName("toroidamp")` is now declared at
  startup — the portable Qt mechanism a Wayland/X11 desktop uses to
  associate a running window with an installed `.desktop` file's icon.
  A source checkout still won't get a custom dock icon on desktops like
  GNOME that resolve it strictly through an *installed* `.desktop` file
  (a packaging task, not a code one), but the declared identity is now
  correct and ready for when one ships.
- The startup voice line could synthesize a valid WAV but produce no
  audible sound on later launches (first launch after boot often worked;
  a subsequent close-and-relaunch often didn't): nothing in ToroidAMP ever
  called `pygame.mixer.quit()`, so the mixer's audio/PipeWire connection
  was only ever released implicitly on abrupt process exit — a fast
  relaunch could initialize against a connection the previous process
  hadn't fully released yet, which "succeeds" without error but doesn't
  actually flow audio. The mixer is now explicitly quit once this service
  is done with it each time, giving PipeWire a deterministic disconnect
  signal. Also serialized the mixer's init/play/quit cycle process-wide
  (a global, not per-instance, lock) and made the success/warning logging
  more honest: a channel reporting instantly idle after `play()` is now
  logged as a failure rather than counted as success, since pygame/SDL has
  no portable API to confirm a channel was ever actually audible.
- The Playlist and Visualizer windows opened centered on Wayland instead
  of docked beside NORMAL (Playlist right, Visualizer below). Root cause:
  both are `Qt.Window` top-level surfaces, and the base Wayland/xdg-shell
  protocol has no request for a client to set a toplevel's absolute
  position — only an interactive move (drag), the same operation
  `startSystemMove()` already uses for NORMAL/MINI. Compositors are free
  to place every toplevel themselves; GNOME/Mutter centers them regardless
  of any `move()` call, before or after `show()`. The existing docking
  math (already correct, and unchanged) continues to work on Windows and
  X11; on Wayland this is a genuine protocol limitation with no portable
  Qt-level workaround, documented in place rather than worked around with
  a compositor-specific hack.
- The GLSL Lab's LOAD dialog could appear behind the Lab window on
  Wayland, effectively hidden. The dialog's parent was already correct
  (standard Qt ownership); the likely cause is Qt's native Linux file
  dialog routing through the `org.freedesktop.portal.FileChooser` DBus
  service, whose parent-window (xdg-foreign) handoff isn't reliably wired
  up in this environment (this same platform's log shows the app's own
  portal registration failing at startup). The Lab's file dialogs
  (load shader, save/load preset) now force Qt's own non-native dialog
  specifically on Wayland, giving them the same Qt-managed transient-
  parent stacking every other ToroidAMP window already relies on, without
  depending on the portal at all. Windows and Linux/X11 keep the native
  dialog, unaffected.

### Known Limitations (Wayland)
- Auxiliary module windows (Playlist, Visualizer) cannot be positioned by
  the client on Wayland; only the compositor decides toplevel placement.
  This is a protocol-level restriction, not expected to be fixable without
  a Wayland extension outside Qt's portable API surface.

## [0.666] — Post Launch Hell & Welcome Linux Users

### Added

- **Core player**: NORMAL and MINI interface scales, session persistence
  (window layout, volume, theme, playlist), tray minimize/restore/quit
  lifecycle, live theme switching, a startup voice-identity line.
- **Audio playback**: MP3, WAV, OGG, and FLAC via `soundfile`; MOD, XM,
  IT, and S3M tracker module playback via `libxmp`; automatic decoder
  failure recovery (a bad file logs a clear error and cleanly advances
  the playlist instead of crashing or hanging).
- **Playlist**: add/remove/clear, shuffle, repeat, M3U/M3U8 save and
  load, Unicode filename support.
- **Visualizers**: several CPU visualizers plus official GPU visualizers
  (Toroid Identity, Cyber Bloom, Audio Reactive Reference), all cycled
  the same way; a fullscreen **RETINA MELT** mode for the GPU visualizer
  family.
- **Shader LAB** (RETINA-only): load any external `.frag` shader file,
  hot-reload it from disk with `R`, safely roll back to the previous
  working shader on a compile error, tune discovered typed parameters
  (float/bool/color) live, save/load JSON parameter presets, and bind
  any float parameter to a live audio source (bass/mids/treble/RMS/peak/
  beat) with an adjustable amount.
- **Safe const promotion**: shaders that tune themselves with
  `const float NAME = value;` constants automatically get LAB sliders for
  those values too — no shader edits required, and the original file on
  disk is never modified.
- **Runtime literal parameterization**: shaders that use a direct
  `iTime * value` time-scale multiplier, or a simple
  `float name = value;` local constant, also get automatically generated
  LAB controls for those — again with zero changes to the shader file.
- **MUSICALIZE**: a one-click action that generates bounded, deterministic
  audio bindings for a shader's eligible parameters — a fast starting
  point for making an arbitrary shader musically reactive without hand-
  tuning every control. Clearly marked `[AUTO]` in the LAB so it's
  obvious which bindings were generated versus set by hand; a dedicated
  **CLEAR AUTO** action removes only the generated ones, leaving any
  manual work untouched.
- **AUTO REACT**: a separate, generic presentation-layer audio reaction
  mode for Shadertoy-style shaders that don't author their own musical
  behavior.
- **Themes**: DEFAULT and CYBER YELLOW, switchable live, each with its
  own palette, chrome imagery, and (for CYBER YELLOW) a bundled display
  font.
- **Persistent logging**: a rotating log file at
  `%LOCALAPPDATA%\ToroidAMP\logs\toroidamp.log`, so a problem can be
  diagnosed after the fact instead of only in a console window.
- **Packaging**: a working PyInstaller ONEDIR build proof-of-concept —
  `ToroidAMP.exe` now runs standalone, from any folder, without a Python
  install.
- **Licensing**: ToroidAMP is released under the MIT License; a
  [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) inventories the
  open-source components the packaged build redistributes.
- **Linux support**: ToroidAMP now runs on Linux (validated on Linux Mint
  under VirtualBox) — startup, audio playback, system TTS, the PySide6 UI,
  and the official GPU/GLSL visualizers all confirmed working.
- **Playlist multi-selection**: standard desktop selection semantics in the
  playlist — click, Ctrl+click (additive), Shift+click (range) — with
  Delete/Backspace and the existing -DEL button now removing the entire
  selected set in one action instead of one track at a time.

### Changed

- Tracker (MOD/XM/IT/S3M) playback now uses `libxmp` instead of the
  originally-planned `libmodplug` — `libxmp` is already bundled by the
  existing `pygame-ce` dependency, so tracker playback requires no
  additional native library to source or install.
- Packaged Windows builds now launch windowed (no console window) —
  diagnostics remain fully available via the existing rotating log file at
  `%LOCALAPPDATA%\ToroidAMP\logs\toroidamp.log`. Running from source
  (`python -m toroidamp`, the `toroidamp` console script) is unaffected.
- NORMAL mode's breathing chassis border is noticeably more perceptible
  (wider amplitude swing plus a soft outer glow), so the window is easier
  to spot in peripheral vision among other desktop windows. MINI mode's
  deliberately understated presence is unchanged.
- Visualizer/reactivity analysis (RMS, bass/mids/treble, beat detection) is
  now derived from the decoded audio signal independent of the playback
  volume slider and independent of the fade-in/out envelope's amplitude
  contribution beyond true silence — lowering the volume no longer sedates
  the visualizers; genuine silence (e.g. a completed fade-out) still reads
  as silence.
- RETINA MELT is now an owned/transient window of the main chassis (like
  the Visualizer and Playlist modules already were), improving taskbar/dock
  grouping — a single ToroidAMP presence rather than one entry per window,
  where the desktop environment honors that relationship.
- The project version is now set consistently everywhere from one source
  (`pyproject.toml`'s `[project].version`, already the sole source
  `toroidamp/_version.py` reads at runtime) instead of drifting between the
  repository, the running application, and packaging metadata.

### Fixed

- A missing tracker backend used to fail silently (the selected track
  would just sit there, not playing, with no error and no automatic
  skip to the next track). It now fails exactly like any other bad file:
  a clear log entry, and a clean automatic advance to the next playlist
  entry.
- `ThemeDefinition` was used in two UI modules' type annotations without
  being imported — invisible on newer Python (3.14's deferred annotation
  evaluation) but a hard `NameError` on Python ≤3.13, including on Linux.
- Two official GPU shaders were checked in with a UTF-8 byte-order mark,
  which strict GLSL compilers (Mesa, used on Linux) rejected as an invalid
  token after ToroidAMP's own header got prepended to the shader source,
  while lenient Windows GPU drivers silently tolerated it. Shader files are
  now read BOM-safely regardless of platform.
- Running bare `pytest` from the repository root (rather than
  `python -m pytest`) failed to collect three experimental test modules;
  the project's pytest configuration now makes both invocations equivalent.
- A rare native crash (observed as an access violation on Windows, a
  segfault on Linux) during a full test-suite run was traced to a test
  leaving a real background audio thread running unattended, racing later
  GUI/GL work on the main thread. Also hardened: OpenGL cleanup could run
  twice per visualizer widget; the process-wide `ThemeManager` singleton
  could retain a live signal connection to an already-destroyed window.

### Known Limitations

- **Tracker seek is approximate, not sample-accurate.** Tracker module
  formats address playback position by pattern/row, not by arbitrary
  time offset, so seeking lands near the requested time rather than
  exactly on it. This is a structural property of the format, not a bug.
- **S3M real-file validation is still pending.** S3M loads through the
  exact same code path already validated for MOD/XM/IT, but no real S3M
  test file has been available yet to confirm it end-to-end.
- **GPU visualizers and RETINA MELT require a working OpenGL 3.3 Core
  driver.** The base player (playback, playlist, CPU visualizers) remains
  fully usable without one; there is not yet a polished in-app message
  explaining *why* RETINA is unavailable if a suitable GPU isn't present.
- **Packaging is not yet public-release-ready.** A working ONEDIR build
  exists, but it has not yet been through a clean-machine validation
  pass, a public license text for two third-party components is not yet
  fully finalized (see `THIRD_PARTY_NOTICES.md`), and no installer or
  single-file (`ONEFILE`) build has been produced.
- **Playlist drag-and-drop reordering is not yet implemented.** Multi-
  selection and bulk removal are; reordering by dragging a selection
  within the list was evaluated for this cut but intentionally deferred —
  `PlaylistManager` is a plain ordered list, not a Qt item model, so
  wiring Qt's native multi-item drag-reorder to it safely (without risking
  playback identity or playlist-order correctness) is a small architecture
  change in its own right, not a bounded polish item.
- **Linux requires one manually-installed system package**: `libxcb-cursor0`
  (see the README's Linux prerequisites) for Qt's `xcb` platform plugin.
  This cannot be resolved via `pip`.
