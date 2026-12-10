# ToroidAMP

> **It really warps the toroid's ass!**

A lightweight local music player with a demoscene habit.  
No accounts. No cloud. No algorithm trying to guess your mood. Just your files, classic tracker modules, a compact desktop chassis, and real-time CPU/GPU visualizers that refuse to behave like enterprise software.

Built in Python and Qt on one simple rule: **playback stays boring enough to be reliable; visualization gets to be as ridiculous as necessary.**

[![Watch ToroidAMP](src/toroidamp/assets/images/toroidamp_video_thumbnail.png)](https://www.youtube.com/watch?v=7Z4yRYgsavI)

---

## Try it (Windows 1.0 RC1)

The experimental **1.0 RC1** build is live on [GitHub Pre-releases](https://github.com/MetalWAR-667/ToroidAMP/releases/tag/1.0RC1):

1. Grab [`ToroidAMP-setup.zip`](https://github.com/MetalWAR-667/ToroidAMP/releases/download/1.0RC1/ToroidAMP-setup.zip).
2. **Extract the entire ZIP** before launching the MetalWar installer (don't run it from inside the archive).
3. The installed player uses a portable PyInstaller ONEDIR layout — keep `ToroidAMP.exe` and its companion files together.

*Heads up:* the public RC1 package reports internal version `1.0.0rc1` and the Normal player displays `v1.0`. The stable Windows 1.0 source baseline uses internal version `1.0.0`; its publication is planned next, but it is not available yet.

---

## What's under the hood

- **Real audio + real tracker music:** plays `MP3`, `WAV`, `OGG/Vorbis`, and `FLAC`, alongside classic `MOD`, `XM`, `S3M`, and `IT` tracker modules as first-class citizens.
- **No-nonsense playlist:** current-playlist workflow with drag-and-drop, live search, shuffle, repeat, `M3U`/`M3U8` support, and a temporary **Play Next** queue.
- **Three experience scales:** compact **Normal** mode, tiny **Mini** mode, and **RETINA MELT** fullscreen visualization.
- **CPU & OpenGL visualizers:** software-rasterized demoscene effects and OpenGL 3.3 Core GLSL shaders — including an integrated **Shader Lab** right inside RETINA MELT for live tweaking and hot-reloading.
- **10-band Graphic EQ:** preamp, bypass, and bundled presets for shaping the output without touching your files.
- **Tactile Preferences:** choose your audio output device, pick which display hosts RETINA MELT, set a session sleep timer, or toggle the bundled OGG startup welcome voice (music itself never autoplays on launch).

---

## Platforms & requirements

| Platform | Status |
| :--- | :--- |
| **Windows** | Experimental `1.0.0rc1` Pre-release available; stable `1.0.0` is planned next and not yet published |
| **Linux** | Supported from source with earlier validated builds; parity for post-`v0.667` changes is deferred |
| **macOS** | Not supported or validated |

**Running from source needs:**
- Python **3.11+** and an audio output device.
- An **OpenGL 3.3 Core** GPU only if you want the hardware GPU visualizers — playback and CPU visualizers run without it.

---

## Run from source

```bash
python -m pip install -e .
python -m toroidamp
```

On Debian/Ubuntu, if Qt complains that the `xcb` platform plugin won't load, install `libxcb-cursor0` and run it again.

---

## Further reading

- [How to use ToroidAMP](HOWTOUSE.md)
- [Changelog](CHANGELOG.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Product scope](docs/SCOPE.md)
- [MIT License](LICENSE) & [Third-party notices](THIRD_PARTY_NOTICES.md)
