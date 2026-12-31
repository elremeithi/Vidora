# Vidora

A keyboard-friendly desktop video player for Linux. It brings the conveniences Windows
power users know from players like PotPlayer to a native Linux app: everything is in a
right-click menu, every key can be remapped, and it plays almost any file. Vidora is
original software: it borrows features and familiar key defaults, not names, skins or artwork.

Playback is done by **libmpv** (via `python-mpv`), so you get mpv's GPU rendering,
hardware decoding (VA-API, NVDEC, VDPAU, Vulkan) and its codec support. The UI is **Qt 6 (PySide6)**
with a dark theme.

## Install

### Linux Mint, Ubuntu, Debian (one click)

Double-click **`vidora_0.2.0_amd64.deb`** in the file manager, then click **Install** and enter
your password. The package installer pulls in libmpv and Qt's system libraries; the Python parts
ship inside the package, so no internet connection or terminal is needed. Vidora then shows up in
the menu under *Sound & Video*, and it appears in *Open With* for video files. To make it the default
player, right-click a video → *Properties* → *Open With* → Vidora → *Set as default*.

Works on Mint 21.x and 22.x, LMDE 6, Ubuntu 22.04+, Debian 12+ (64-bit). Remove it again from the
Software Manager or with `sudo apt remove vidora`.

### CachyOS, Arch, EndeavourOS, Manjaro

```bash
sudo pacman -U vidora-0.2.0-1-any.pkg.tar.xz
```

pacman installs the dependencies from the official repos (`pyside6`, `mpv`, `python-mpv`) and
adds Vidora to the application menu. Remove it with `sudo pacman -R vidora`. To build it yourself,
put `PKGBUILD` next to `vidora-0.2.0-linux.tar.gz` and run `makepkg -si`. Install `yt-dlp` for web videos.
On KDE Plasma (Wayland), set Vidora as the default player in *System Settings → Default
Applications → File Associations*, or right-click a video → *Open With* → *Other Application*.

### Windows 10/11 (64-bit)

Unzip **`Vidora-0.2.0-windows-x64.zip`** anywhere (for example `C:\Program Files\Vidora` or your
user folder) and run `Vidora.exe`. Nothing else is needed: libmpv, Qt and Python are inside the folder.
To get Vidora under *Open with* and in *Settings → Default apps*, open Preferences → General →
**Add Vidora to 'Open with' and Default apps**. This writes per-user entries only, and the same button
removes them again. Settings are kept in `%APPDATA%\vidora`. For YouTube and other web videos, put
`yt-dlp.exe` next to `Vidora.exe` or anywhere on your PATH.

### Any distro (script)

```bash
tar xzf vidora-0.2.0-linux.tar.gz && cd vidora-0.2.0
./install.sh                 # apt / dnf / pacman / zypper deps + venv + menu entry
./install.sh --set-default   # same, and make Vidora the default video player
./install.sh --uninstall
```

The installer puts a private virtualenv in `~/.local/share/vidora`, a `vidora` launcher in
`~/.local/bin`, and `vidora.desktop` + icon in `~/.local/share`. The only system packages it needs
are **libmpv** (`libmpv2`/`libmpv1` on Debian/Ubuntu, `mpv-libs` on Fedora via RPM Fusion,
`mpv` on Arch) and `xcb-util-cursor` for Qt. `yt-dlp` is optional (YouTube and other web videos).

Run without installing:

```bash
pip install -r requirements.txt
./run.sh video.mkv
```

## Features

**Opening and playlist**
- Open files, folders (recursive), URLs/streams (`Ctrl+U`), drag & drop onto the window or the playlist
  (hold Shift/Ctrl while dropping to append instead of replacing).
- Opening one file adds the rest of its folder to the playlist, naturally sorted, so `PgDn` goes to the next episode.
- Playlist dock (`F6`): drag to reorder, Delete to remove, sort, filter box, shuffle, repeat off/one/all.
- Press **Ctrl+F** to search the playlist by filename or path. Enter plays the first match and Esc
  clears the filter. Filtering keeps the full queue intact.
- With shuffle off, select one or more items and right-click → **Play Next** to move them after the
  current file in playlist order. Shuffle plays each entry once per cycle. PgUp retraces playback
  history, and playback stops after the cycle unless repeat is enabled.
- Open and save M3U/M3U8 playlists (PLS opens too); the last playlist comes back when you start Vidora
  without a file.
- Resumes each file where you left off and remembers volume/mute. Recent files menu.
- Single window: opening a file from the file manager reuses the running window (`--new-window` to opt out).

To queue more files from a Linux terminal without interrupting playback or raising the player window,
use the default single-window mode and run `vidora --enqueue "Episode 2.mkv" "Episode 3.mkv"`.
Folders, playlists and stream URLs also work. If nothing is loaded, the first added item starts playing.

**Controls**
- Mouse wheel = volume (Ctrl+wheel seeks; can be swapped), click = pause, double-click = fullscreen,
  middle click = mute, mouse back/forward buttons seek.
- Seek bar: click anywhere to jump, drag to scrub, **thumbnail preview on hover**, chapter ticks, A-B markers.
  Click the time display to toggle remaining time.
- Frame step forward/back, speed control with pitch correction, A-B repeat, chapters, go to time.
- **Bookmarks** per file (`Ctrl+B`), shown as markers on the seek bar; jump with `Shift+PgUp/PgDn`,
  rename or remove them from the menu.
- Skip a set number of seconds at the start (intro) and end (credits) of every file.
- When playback ends: do nothing, exit, sleep or shut down (with a 30-second cancel countdown).
- Wheel over the seek bar seeks; drag the video to move the window; hide the control bar (`Ctrl+Shift+C`).
- Always on top: never / always / only while playing. Window size 50/100/150/200%,
  auto-fit to the video, cursor and controls auto-hide in fullscreen.

**Subtitles and audio**
- Auto-loads matching subtitle files, preferred languages, primary + secondary subtitle tracks,
  load external files, delay, size, position, font/color/outline, encoding (e.g. `cp1256`), option to restyle ASS.
- Audio track switching, external audio tracks, audio delay, loudness normalization, volume up to 200%+.
- **10-band equalizer** with presets and preamp, downmix to stereo, choice of audio output device.

**Video**
- Aspect ratio override, crop presets and crop-to-fill, zoom, rotate, flip, deinterlace,
  brightness/contrast/saturation/hue, hardware decoding toggle.
- **Control panel** (`Alt+G`): picture sliders, equalizer and subtitle/audio sync in one window.
- Filters: sharpen, denoise, smooth motion (frame interpolation), **auto-crop of black bars** (`Alt+C`),
  picture pan, and your own mpv GLSL shaders (upscalers etc.).
- Screenshots (with or without subtitles) to `~/Pictures/Vidora`, copy frame to clipboard, and a
  **thumbnail image** (contact sheet) of the whole video (`Alt+N`).
- Media information dialog (codecs, bitrates, HDR/colour info, hwdec in use, tracks, chapters).

## Default keys

| Key | Action | Key | Action |
|---|---|---|---|
| Space | Play / pause | Enter, F11 | Fullscreen (Esc leaves) |
| ← / → | Seek 5 s | Ctrl+← / → | Seek 30 s |
| Alt+← / → | Seek 60 s | Shift+← / → | Seek 1 s |
| ↑ / ↓ | Volume | M | Mute |
| PgUp / PgDn | Previous / next file | Ctrl+PgUp / PgDn | Previous / next chapter |
| F / D | Next / previous frame | C / X / Z | Faster / slower / normal speed |
| [ / ] / \ | A-B repeat start / end / clear | Home | Back to start |
| Alt+L | Next subtitle | Alt+H | Show/hide subtitles |
| , / . / / | Subtitle delay -/+ 0.5 s, reset | Alt+PgUp / PgDn | Subtitle size |
| Alt+↑ / ↓ | Subtitle position | Alt+A | Next audio track |
| - / = | Audio delay -/+ 0.1 s | Shift+N | Normalize volume |
| A | Cycle aspect ratio | Alt+= / Alt+- / Alt+0 | Zoom in / out / reset |
| Ctrl+R | Rotate | Ctrl+H | Flip horizontally |
| Q W / E R / T Y / U I | Brightness / contrast / saturation / hue -/+ | O | Reset picture |
| Ctrl+E | Screenshot | Ctrl+C | Copy frame |
| Ctrl+D | Deinterlace | Ctrl+Shift+D | Hardware decoding on/off |
| Ctrl+T | Cycle always-on-top | Alt+1..4 | Window size 50–200% |
| Ctrl+O, F3 / F2 / Ctrl+U | Open file / folder / URL | Alt+O | Load subtitle |
| F5 | Preferences | Ctrl+F1 | Media info |
| Tab | Status on screen | F6, Ctrl+L | Playlist |
| Ctrl+B | Add bookmark | Shift+PgUp / PgDn | Previous / next bookmark |
| Alt+G | Control panel | Alt+E | Equalizer on/off |
| Alt+C | Auto-crop black bars | Alt+N | Thumbnail image |
| Ctrl+Num 4/6/8/2 | Move picture | Ctrl+Shift+C | Show/hide control bar |
| Ctrl+Shift+S | Save playlist | Ctrl+Shift+B | Bookmark list |

Change any of them in **Preferences → Keyboard** (double-click an action; up to three keys each,
conflicts are detected).

## Settings and files

- `~/.config/vidora/settings.json` – preferences, key overrides, recent files
- `~/.config/vidora/resume.json` – resume positions (hashed paths)
- Your own `~/.config/mpv/mpv.conf` and scripts are ignored unless you enable
  *Preferences → General → Load my mpv.conf*.

## Notes for Wayland / X11 and hardware decoding

- *Video surface: Automatic* (the default) lets mpv draw into its own native window on X11 desktops
  (Mint Cinnamon/MATE/Xfce, KDE on X11), the most robust choice there. On Wayland and Windows it
  uses libmpv's OpenGL render API inside Qt, which also lets the fullscreen controls float over the video.
- If you see a black video area while sound plays, pick the other surface in
  *Preferences → General → Video surface* and restart Vidora. Choosing *Native* on Wayland runs Vidora through XWayland.
- VA-API zero-copy needs EGL. On X11 Qt uses GLX by default; if `HW:` in the control bar does not
  show `vaapi`, start Vidora with `QT_XCB_GL_INTEGRATION=xcb_egl vidora`, or pick
  *Automatic, copy-back* in Preferences → Video.
- Always-on-top relies on the compositor; most Wayland compositors ignore requests from apps.
- `vidora --debug file.mkv` prints mpv's verbose log to the terminal.

## Project layout

```
vidora/app.py          entry point, single-instance IPC, environment setup
vidora/mainwindow.py   window, commands, context menu, mouse/drag-drop handling
vidora/engine.py       libmpv wrapper (property observers -> Qt signals)
vidora/mpvwidget.py    OpenGL render-API widget and native-window fallback
vidora/thumbnailer.py  seek-bar previews from a second, silent libmpv instance
vidora/widgets.py      control bar, seek bar, preview popup
vidora/playlist.py     playlist dock
vidora/panel.py        control panel: picture sliders, equalizer, sync
vidora/contactsheet.py thumbnail image (contact sheet) of a video
vidora/power.py        'when playback ends' sleep / shut down countdown
vidora/prefs.py        preferences dialog and key remapping
vidora/actions.py      every command with its default keys
vidora/config.py       settings + resume store
```

## Not done yet

- Online subtitle search/download (needs an OpenSubtitles account and API key), MPRIS (media keys and
  the media widget on Linux desktops while Vidora isn't focused), DVD/Blu-ray menus, TV/capture devices,
  3D/360° video, skins, Flatpak/AppImage packaging.

## Building the packages

```
python tools/build_deb.py       # dist/vidora_<ver>_amd64.deb (downloads Linux wheels into build/wheels once)
python tools/build_release.py   # dist/vidora-<ver>-linux.tar.gz
python tools/build_arch.py      # dist/vidora-<ver>-1-any.pkg.tar.xz + dist/PKGBUILD (run after build_release)
python tools/build_windows.py   # publish\Vidora\Vidora.exe + publish\Vidora-<ver>-windows-x64.zip
```
The Linux builders run on Windows or Linux and don't need dpkg. The Windows build runs on Windows
only and needs `pyinstaller`, `pillow`, and `libmpv-2.dll` in `build\libmpv\`.
