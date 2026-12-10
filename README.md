# ToroidAMP v1.0

> **It really warps the toroid's ass!**

A lightweight local music player with a demoscene habit.  
No accounts. No cloud. No algorithm trying to guess your mood. Just your files, classic tracker modules, a compact desktop chassis, and real-time CPU/GPU visualizers that refuse to behave like enterprise software.

Built in Python and Qt on one simple rule: **playback stays boring enough to be reliable; visualization gets to be as ridiculous as necessary.**

[![Watch ToroidAMP](src/toroidamp/assets/images/toroidamp_video_thumbnail.png)](https://www.youtube.com/watch?v=7Z4yRYgsavI)

---

## Download (Windows 1.0)

**ToroidAMP 1.0** for Windows is live on [GitHub Releases](https://github.com/MetalWAR-667/ToroidAMP/releases/latest):

1. Grab **`Install_the_toroid.zip`** from the latest release.
2. **Extract the entire ZIP** before launching the installer (don't run it from inside the archive).
3. Verify integrity if you like — `Install_the_toroid.zip` SHA-256:
   ```text
   02afb1c158e39db24ca55b30e16dddff282d853af10c070a07954227ccabb286
   ```

---

## What's under the hood

- **Real audio + real tracker music:** plays `MP3`, `WAV`, `OGG/Vorbis`, and `FLAC`, alongside classic `MOD`, `XM`, `S3M`, and `IT` tracker modules as first-class citizens.
- **No-nonsense playlist:** current-playlist workflow with drag-and-drop, live search, shuffle, repeat, `M3U`/`M3U8` support, and a temporary **Play Next** queue.
- **Three experience scales:** compact **Normal** mode, tiny **Mini** mode, and **RETINA MELT** fullscreen visualization.
- **CPU & OpenGL visualizers:** 19 built-in visualizers spanning software-rasterized demoscene effects and OpenGL 3.3 Core GLSL shaders (including *Octonion Rebel*, *Chaos Attractors*, and *Mandelbrot Rebellion*) — plus an integrated **Shader Lab** right inside RETINA MELT for live tweaking and hot-reloading.
- **10-band Graphic EQ:** frameless modular rack (`// MODULE: EQUALIZER`) with preamp, live bypass, and bundled presets for shaping the output without touching your files.
- **Tactile Preferences:** choose your audio output device, pick which display hosts RETINA MELT, set a session sleep timer, or toggle the bundled OGG startup welcome voice (music itself never autoplays on launch).

---

## Platforms & requirements

| Platform | Status |
| :--- | :--- |
| **Windows** | **1.0.0 stable** available on [GitHub Releases](https://github.com/MetalWAR-667/ToroidAMP/releases/latest) |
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
