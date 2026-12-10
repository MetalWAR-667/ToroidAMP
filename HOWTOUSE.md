# ToroidAMP — User Guide

This guide covers the public experimental Windows 1.0.0rc1 pre-release and the supported source workflow. Stable Windows 1.0 is in preparation and has not been published.

## 1. Start the application

### From source

Install Python 3.11 or newer, open a terminal in the repository, then run:

    python -m pip install -e .
    python -m toroidamp

### From a complete ONEDIR folder

The public RC1 download is linked from the README. Extract the complete `ToroidAMP-setup.zip` before launching its installer; the ZIP contains the installer folder. If you have a validation or installed ONEDIR folder, run `ToroidAMP.exe` from inside it and keep the executable with its supporting files. Stable Windows 1.0 is not yet available.

On Linux, if startup reports that Qt cannot load the `xcb` platform plugin, install `libxcb-cursor0` from your distribution and retry.

## 2. First launch

The player opens without automatically starting music. The optional startup welcome uses the bundled OGG recording. To disable or enable it for the next application start, open the tray context menu and choose **Preferences…**, then toggle **Play welcome announcement**.

## 3. Music and playlists

In the Playlist panel:

- **+ADD** opens the file picker. You can also drop supported files onto the playlist.
- Double-click a row to play it. Right-click a track for **Play**, **Play Next**, **Open File Location**, or **Remove from Playlist**. Open File Location is available on Windows.
- **-DEL** removes selected playlist entries; **CLR** clears the playlist. These actions do not delete audio files from disk.
- **SHF** toggles shuffle and **REP** toggles repeat.
- **M3U** opens the playlist load/save actions. ToroidAMP reads M3U and saves M3U8 playlists.
- Use the search button or **Ctrl+F** to filter the visible playlist. **Esc** clears the search.

Play Next adds a temporary request after the current track. Multiple requests play in the order they were added. The queue is not saved when ToroidAMP closes.

Supported formats are MP3, WAV, OGG/Vorbis, FLAC, MOD, XM, S3M, and IT. Seeking and metadata details can vary by format.

## 4. Playback

The main player provides Play/Pause, Stop, Previous/Next, a seek bar, and volume. Playlist shuffle and repeat are controlled in the Playlist panel. Playback continues when the player is minimized to the system tray.

## 5. Preferences

Right-click the system tray icon and choose **Preferences…**. Persistent choices are saved in the application session; the sleep timer lasts only for the current run:

- **Play welcome announcement** controls the next startup only. It does not synthesize speech or start music.
- **Preferred output device** saves the requested output. If playback is active, the change remains pending until playback stops; the next audio stream uses the selected route. If that device is unavailable or incompatible, ToroidAMP falls back to System Default and reports the status in Preferences.
- **RETINA MELT — Display** selects where RETINA opens next time. Changing it does not move an already visible fullscreen window.
- **Stop playback automatically** starts a session-only sleep timer. Choose 15, 30, 60, or 90 minutes and enable the checkbox. Disable it to cancel. Expiration stops music; it does not close ToroidAMP or shut down the computer. The countdown continues while playback is paused.

Preferences can also show the current output route and any pending change or fallback.

## 6. Equalizer

In Normal mode, open the panel with the **EQ** button. Choose Flat, Rock, Electronic, Vocal, or Bass Boost; adjust the ten bands or preamp; or toggle **Bypass**.

Changes apply during playback. Editing a band or preamp, or selecting a non-Flat preset, automatically turns Bypass off so the change can be heard. Selecting Flat sets the bands and preamp to zero while preserving the current Bypass state. **Reset Flat** restores the neutral curve and turns Bypass on. Closing the panel preserves the settings.

## 7. Player modes, visualizers, and themes

- **Normal** is the full player and module layout.
- **Mini** is the compact player strip. Use its Normal control to return.
- **RETINA MELT** opens the fullscreen visualizer. Exit with its on-screen exit control, **Esc**, or **F11**.

Cycle through the available visualizers using the player's visualizer control. GPU visualizers require OpenGL 3.3 Core support; CPU visualizers remain available without that GPU capability.

Use the theme control in the player to switch between **Default** and **Cyber Yellow**.

## 8. History and system tray

Right-click the tray icon and choose **History** to view recent playback. History is session-only, shows the latest 50 tracks, and is cleared when the application closes. It does not change the playlist.

Left-clicking the tray icon restores the player. Its context menu also offers transport controls, **Preferences…**, **History**, and **Exit ToroidAMP**. Exit closes the application; minimizing hides it while playback continues.

## 9. Files and troubleshooting

ToroidAMP stores its session and logs in the operating system's application configuration directory:

- Windows: `%LOCALAPPDATA%\ToroidAMP\`
- Linux: typically `~/.config/ToroidAMP/`

`session.json` stores preferences and session state. `logs/toroidamp.log` contains startup and runtime diagnostics.

- **No sound:** check the Windows/Linux output device and volume. Review the output status in Preferences; a saved output change may be pending until playback stops. Try System Default if the selected device is unavailable.
- **A tracker file fails to load:** check `logs/toroidamp.log` for a file or decoder error.
- **RETINA or a GPU visualizer does not render:** check for OpenGL 3.3 Core support and current graphics drivers. Try a CPU visualizer for playback without GPU rendering.
- **ToroidAMP fails during startup:** inspect `logs/toroidamp.log` for the latest diagnostic.

For more project details, see the [README](README.md), [architecture](docs/ARCHITECTURE.md), and [scope](docs/SCOPE.md).
