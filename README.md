# ToroidAMP

**A local music player with a demoscene visualizer.**

ToroidAMP combines a compact desktop player, playlists, classic tracker modules, and real-time CPU/GPU visualizers. It is built with Python and Qt and is designed to keep playback independent from visualization.

[![Watch ToroidAMP](src/toroidamp/assets/images/toroidamp_video_thumbnail.png)](https://www.youtube.com/watch?v=7Z4yRYgsavI)

## Windows 1.0.0rc1 status

`1.0.0rc1` is the internal package version now being prepared for Windows RC1. The Normal player displays `v1.0`; that visual label is not the package version. Windows 1.0.0rc1 has not been published, and there is no public installer or download yet.

## What it does

- Plays MP3, WAV, OGG/Vorbis, and FLAC, plus MOD, XM, S3M, and IT tracker modules.
- Manages a current playlist with shuffle, repeat, search, M3U/M3U8, and a temporary Play Next queue.
- Offers Normal and Mini player modes, plus RETINA MELT fullscreen visualization.
- Includes CPU and OpenGL visualizers, with a shader lab in RETINA MELT.
- Provides Preferences for the startup OGG welcome, output device, RETINA display, and a session sleep timer.
- Includes an optional 10-band equalizer with preamp, bypass, and bundled presets in the Windows 1.0 work.

Music does not autoplay at startup. The optional welcome announcement is a bundled OGG recording; it can be disabled in Preferences.

## Platforms and requirements

- **Windows:** current 1.0.0rc1 preparation and validation target.
- **Linux:** supported code path with earlier validated builds; parity for changes after v0.667 is deferred.
- **macOS:** not currently a supported or validated platform.

Running from source requires Python 3.11 or newer and an audio output device. An OpenGL 3.3 Core-compatible GPU is needed only for the hardware GPU visualizers; conventional playback and CPU visualizers do not require it.

## Run from source

From a checkout, install the project dependencies and start the application:

    python -m pip install -e .
    python -m toroidamp

On Debian/Ubuntu, if Qt reports that the `xcb` platform plugin cannot load, install the system package `libxcb-cursor0` and try again.

## Packaged builds

The project uses a portable PyInstaller ONEDIR layout: the executable needs its supporting folder contents. No Windows 1.0.0rc1 ONEDIR download or installer is published yet. If you have been provided a complete validation ONEDIR, launch `ToroidAMP.exe` from that folder and keep the folder contents together.

## Documentation

- [How to use ToroidAMP](HOWTOUSE.md)
- [Changelog](CHANGELOG.md)
- [MIT license](LICENSE)
- [Third-party notices](THIRD_PARTY_NOTICES.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Product scope](docs/SCOPE.md)

Windows 1.0.0rc1 remains a candidate in preparation, not a published release.
