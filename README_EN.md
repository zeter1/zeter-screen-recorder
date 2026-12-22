<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="Docs/branding/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="Docs/branding/banner-light.svg">
  <img alt="ZeTer Screen Recorder — screen capture, audio and export" src="Docs/branding/banner-light.svg" width="960">
</picture>

# ZeTer Screen Recorder

**Record your screen. Explain visually. Share the result.**

A portable Windows app for screen and audio recording, annotated screenshots and video processing.

[![Windows x64](https://img.shields.io/badge/Windows-x64-2563eb?style=flat-square)](https://github.com/zeter1/zeter-screen-recorder/releases) [![Portable](https://img.shields.io/badge/Portable-EXE-475569?style=flat-square)](https://github.com/zeter1/zeter-screen-recorder/releases) [![Release tag](https://img.shields.io/github/v/release/zeter1/zeter-screen-recorder?include_prereleases=true&sort=date&label=Release%20tag&style=flat-square)](https://github.com/zeter1/zeter-screen-recorder/releases) [![Validate project](https://github.com/zeter1/zeter-screen-recorder/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/zeter1/zeter-screen-recorder/actions/workflows/validate.yml)

[![Downloads](https://img.shields.io/github/downloads/zeter1/zeter-screen-recorder/total?label=Asset%20downloads&style=flat-square)](https://github.com/zeter1/zeter-screen-recorder/releases) [![Stars](https://img.shields.io/github/stars/zeter1/zeter-screen-recorder?style=flat-square)](https://github.com/zeter1/zeter-screen-recorder/stargazers) [![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)](#development) [![FFmpeg](https://img.shields.io/badge/FFmpeg-29834a?style=flat-square)](#features)

[![Download EXE](https://img.shields.io/badge/DOWNLOAD%20EXE%20%7C%20WINDOWS%20x64-2563eb?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/zeter1/zeter-screen-recorder/releases)

No separate Python or FFmpeg installation required.

[All releases](https://github.com/zeter1/zeter-screen-recorder/releases) · [SHA-256](https://github.com/zeter1/zeter-screen-recorder/releases) · [Changelog](CHANGELOG.md) · [Report a bug](https://github.com/zeter1/zeter-screen-recorder/issues/new/choose)

[Русский](README.md) · **English**

[Developer website](https://dkoles.com/) · [Telegram](https://t.me/zeter1) · [GitHub](https://github.com/zeter1)

</div>

---

[Quick start](#quick-start) · [Features](#features) · [Interface](#screenshots) · [Requirements](#requirements) · [Hotkeys](#hotkeys) · [Development](#development) · [Support](#support)

## Your recording workspace

[![Screen recording](Docs/screenshots/01-screen-recording.webp)](Docs/screenshots/01-screen-recording.webp)

*Choose a monitor or region, audio sources and start recording.*

Updated application interface.

<a id="features"></a>

## Features

### Screen recording

Monitor or region, FPS, quality and bitrate; Desktop Duplication and GDI.

### Audio

Microphone, Windows system audio, level checks and CoreAudio fallback.

### Hardware acceleration

NVIDIA NVENC H.264/H.265; CPU x264/x265 without compatible NVIDIA hardware.

### Screenshots

Region selection, arrows, drawing and clipboard.

### Video processing

Trimming, accurate MP4 export and GIF creation without overwriting the original.

### Recording controls

Pause, countdown, auto-stop, hotkeys, floating controls and tray.

### Recording library

History, file and folder access, hiding entries and Recycle Bin.

### Presentation tools

Annotations, cursor highlighting and webcam preview.

## Who it is for

- Educators and creators — tutorials and walkthroughs.
- Developers and QA — demonstrations and bug reports.
- Freelancers and support teams — progress reports and visual explanations.

<details>
<summary>Complete feature reference</summary>

### Use cases

| Scenario | Useful tools |
| --- | --- |
| Tutorial | Microphone, cursor highlighting, annotations and webcam preview |
| Software demo | Region capture, system audio, pause and resume |
| Bug report | Short recording or annotated screenshot; diagnostic logs when needed |

### Core tools

| Area | Capabilities |
| --- | --- |
| Screen capture | Monitor or region; FFmpeg Desktop Duplication (`ddagrab`), automatic GDI fallback mode or manual GDI |
| Encoding | NVIDIA NVENC H.264/H.265 (HEVC), CPU x264/x265; quality presets, FPS and bitrate |
| Video | MP4, MKV, AVI, MOV; pause/resume with segment assembly into the final file |
| Audio | Microphone and Windows system audio, level check; fallback CoreAudio loopback |
| Screenshots | Frozen-desktop region selection, arrows and freehand drawing, copy to clipboard |
| Controls | Configurable global hotkeys, floating panel, countdown, automatic stop, tray and Windows autostart |
| Settings | Quality presets, searchable options, recording size estimate, cursor visibility, size and highlighting |
| Extras | On-screen annotations and webcam preview |
| Recent recordings | History, open video and folder, hide entries without deleting the media, delete via Recycle Bin |
| Output processing | Trim start/end, precise H.264/AAC MP4 trim export, GIF creation without overwriting the original video |
| Diagnostics | FFmpeg, timing, smoothness, audio and process-shutdown logs |

</details>

<a id="quick-start"></a>

## Quick start

Portable build · Python and FFmpeg are included.

1. Download `ZeTer-Screen-Recorder.exe` from the [Releases page](https://github.com/zeter1/zeter-screen-recorder/releases) (Assets of the selected release). No separate Python or FFmpeg installation is required.
2. Run the EXE from a writable folder. In the screen recording tab, choose a monitor or region, audio sources and output folder.
3. Check audio levels, then start recording. Use the buttons or hotkeys to pause or stop.
4. Wait for the video to finish saving. Open the result or find it in Recent recordings.

> **Important:** the app targets Windows x64 (Windows 11 is the primary development environment). NVENC requires a compatible NVIDIA GPU and driver. If unavailable, select CPU x264/x265; if Desktop Duplication fails, try GDI. Before an important session, make a short test recording and check the video and both audio sources if needed.

A stable release may differ from the current source. Builds marked **Pre-release** are intended for testing. The EXE is not commercially code-signed, so Windows SmartScreen may warn about a new or rarely downloaded file. Download only from the official repository.

<details>
<summary>Verify the downloaded EXE's SHA-256</summary>

On the [Releases page](https://github.com/zeter1/zeter-screen-recorder/releases), download `ZeTer-Screen-Recorder.sha256.txt` from the same release. In PowerShell, from the download folder:

```powershell
Get-FileHash -Algorithm SHA256 .\ZeTer-Screen-Recorder.exe
Get-Content .\ZeTer-Screen-Recorder.sha256.txt
```

Compare the calculated hash with the `sha256=` field in the file. A match verifies integrity against the published checksum, not a digital signature.

</details>

<a id="screenshots"></a>

## Application interface

Updated recording, history and floating control panel interface; Settings and About were captured in v108. Click any image to enlarge.

### Floating recording controls

[![Floating recording controls](Docs/screenshots/05-recording-overlay.webp)](Docs/screenshots/05-recording-overlay.webp)

*Control microphone and system audio, tools, pause and stop directly from the compact recording panel.*

### Recent recordings

[![Recent recordings](Docs/screenshots/02-recent-recordings.webp)](Docs/screenshots/02-recent-recordings.webp)

*Open saved videos, folders and export tools.*

### Settings

[![Settings](Docs/screenshots/03-settings.png)](Docs/screenshots/03-settings.png)

*Configure quality, FPS, encoding and controls.*

### About

[![About](Docs/screenshots/04-about.png)](Docs/screenshots/04-about.png)

*Version and developer contacts.*

<a id="requirements"></a>

## System requirements and formats

| Component | Requirements and support |
| --- | --- |
| OS | Windows x64; Windows 11 is the primary development environment |
| GPU | Compatible NVIDIA GPU for NVENC; CPU encoding otherwise |
| Storage | Writable folder and sufficient free space |
| Containers | MP4, MKV, AVI, MOV |
| Encoders | NVENC H.264/H.265, CPU x264/x265 |

No universal CPU/RAM minimum or resolution limit is claimed without hardware testing. The interface and most internal documentation are in Russian; this guide does not imply English UI localization.

<a id="hotkeys"></a>

## Hotkeys

Defaults for a new configuration; configurable in Settings.

| Action | Key |
| --- | --- |
| Start / stop recording | `Ctrl+Shift+R` |
| Pause / resume | `Ctrl+Alt+P` |
| Region screenshot | `F10` |

Native Print Screen handling is also available when configured. If another application uses the same shortcut, change it in Settings.

### Take a screenshot

Press `F10` (or your configured shortcut), select a region on the frozen desktop, add arrows or freehand drawings if needed, and copy the image to the clipboard. Paste it with `Ctrl+V` into a compatible app.

### Process a recording

After saving, open Recent recordings. The latest-video card's additional actions menu offers end trimming, precise MP4 trimming, and GIF export. Exports create separate files without overwriting the original recording.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Blank or interrupted capture | Monitor/region, GPU driver, `ddagrab` availability; try GDI |
| NVENC unavailable | GPU and FFmpeg compatibility, driver; try CPU x264 |
| No audio | Enable and select the correct sources; check a short recording |
| Video not saved | Writable output folder, free disk space; wait for finalization and inspect the log |
| Stutter or A/V sync issues | Reduce FPS/load, check monitor refresh rate and collect a diagnostic report |

See [troubleshooting](Docs/08_TROUBLESHOOTING.md), [known limitations](Docs/KNOWN_ISSUES.md) and [support](SUPPORT.md).

<a id="development"></a>

## Run from source

You need Git, x64 Python (CI covers 3.12 and 3.13), and Windows FFmpeg/FFprobe on `PATH`. The example uses an isolated Python 3.13 environment with pinned dependency versions.

```powershell
git clone https://github.com/zeter1/zeter-screen-recorder.git
cd zeter-screen-recorder
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c constraints-win-py313.txt
ffmpeg -version
ffprobe -version
.\.venv\Scripts\python.exe main.py
```

Alternative entry point: `python "ZeTer Screen Recorder.py"` (in an activated environment). For Python 3.12, create an environment with that version and install `requirements.txt` without the 3.13 constraints.

## Project architecture

Python, Tkinter/ttk, FFmpeg/FFprobe, WinAPI and NVIDIA NVENC; Pillow, NumPy, OpenCV, pystray and other dependencies are listed in [requirements.txt](requirements.txt).

```mermaid
flowchart TD
    V["Screen / selected region"] --> B["FFmpeg: ddagrab or gdigrab"]
    B --> T["Video frames and timestamps"]
    T --> E["NVENC or CPU x264/x265"]
    E --> S["Recording segments"]
    A["Microphone / system audio"] --> L["FFmpeg or CoreAudio loopback"]
    L --> S
    S --> F["Validation and finalization"]
    F --> O["MP4 / MKV / AVI / MOV"]
```

The diagram shows the overall media path: screen → encoding → segments; microphone and system audio are processed in parallel. FFmpeg mixes audio during recording or adds the saved WAV when CoreAudio fallback is used. Stopping triggers validation and finalization.

This is a simplified diagram: the primary optimized path uses `ddagrab + NVENC` with wall-clock timestamps; audio and segment recovery have separate contracts. DXcam is disabled in the current configuration.

| Location | Responsibility |
| --- | --- |
| [main.py](main.py), [screen_recorder/app.py](screen_recorder/app.py) | Entry point and application composition |
| [screen_recorder/shared.py](screen_recorder/shared.py) | Constants, options and paths |
| [screen_recorder/mixins/](screen_recorder/mixins/) | UI, capture, FFmpeg, audio, recording control and finalization |
| [screen_recorder/components/](screen_recorder/components/) | Annotations, camera preview, audio components and UI |
| [screen_recorder/recording_state.py](screen_recorder/recording_state.py), [recording_files.py](screen_recorder/recording_files.py) | Recording state and files |
| [screen_recorder/gui_dispatch.py](screen_recorder/gui_dispatch.py), [background_jobs.py](screen_recorder/background_jobs.py) | GUI result delivery and background jobs |
| [screen_recorder/media_export.py](screen_recorder/media_export.py), [history_repository.py](screen_recorder/history_repository.py) | Export and history |
| [scripts/](scripts/), [tests/](tests/) | Build, validation and regression checks |
| [Docs/](Docs/README.md) | Architecture contracts and guides |

### Engineering decisions

- **Video pipeline:** one CFR mechanism, wall-clock timestamps, and no `hwdownload` on the optimized `ddagrab + NVENC` path.
- **Responsive UI:** capture, export and diagnostic work is separated from the Tk thread, with managed result delivery.
- **Data safety:** recording segments, controlled finalization, original-file protection and atomic settings/history writes.
- **Recovery:** dedicated paths handle certain capture failures; audio missed during an interruption cannot be reconstructed.

## Verification and EXE build

In the Python 3.13 environment from the previous section:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -c constraints-win-py313.txt
.\.venv\Scripts\python.exe scripts/check_docs.py
.\.venv\Scripts\python.exe scripts/check_architecture.py
.\.venv\Scripts\python.exe scripts/generate_code_map.py --check
.\.venv\Scripts\python.exe scripts/audit_silent_exceptions.py --check
.\.venv\Scripts\python.exe scripts/check_project.py --full --coverage
```

GitHub Actions runs checks on Windows with Python 3.12 and 3.13. PyInstaller packaging includes Python, dependencies, FFmpeg/FFprobe and embedded source files; the build script runs a headless smoke test and calculates SHA-256.

Use a **separate fresh source copy** for a local build: the script clears `build/` and `dist/`. After preparing the environment:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller -c constraints-win-py313.txt
.\.venv\Scripts\Activate.ps1
.\scripts\build_windows_exe.ps1
```

Output: `dist/ZeTer-Screen-Recorder.exe` and `dist/ZeTer-Screen-Recorder.sha256.txt`. See [build reproducibility](Docs/BUILD_REPRODUCIBILITY.md).

**Verification limits:** CI, synthetic and headless tests do not establish actual monitor capture quality, device audio, NVENC behavior, visual smoothness, DPI, hotplug or long-session reliability. See the [test matrix](Docs/TEST_MATRIX.md) and [hardware QA](Docs/HARDWARE_QA.md) for separate checks.

## Developer documentation

Most internal documentation is in Russian.

- [Project overview](Docs/01_PROJECT_OVERVIEW.md) · [Code map](Docs/generated/CODE_MAP.md)
- [Recording pipeline](Docs/03_RECORDING_PIPELINE.md) · [Audio pipeline](Docs/04_AUDIO_PIPELINE.md)
- [Threads and processes](Docs/05_THREADING_AND_PROCESSES.md) · [Diagnostics](Docs/06_DIAGNOSTICS_AND_LOGS.md)
- [Development and testing](Docs/07_DEVELOPMENT_AND_TESTING.md) · [Release checklist](Docs/09_RELEASE_CHECKLIST.md)
- [AGENTS.md](AGENTS.md) · [AI task router](Docs/AI_TASK_ROUTER.md) — required rules for ChatGPT/Codex and developers.

<a id="support"></a>

## Support, privacy and license

- [Open an issue](https://github.com/zeter1/zeter-screen-recorder/issues/new/choose) — include the version, Windows version, GPU, recording settings and reproduction steps.
- [SUPPORT.md](SUPPORT.md) — diagnostic data to include.
- [SECURITY.md](SECURITY.md) — vulnerability reporting and privacy guidance. Remove personal paths, device information and sensitive values from logs before sharing; do not publish private recordings.

Recordings, screenshots and logs may contain sensitive information. Screenshots are copied to the system clipboard; check the content before pasting or sharing.

Source code is published for inspection and portfolio review. No open-source license is granted; public visibility does not imply permission to freely redistribute or modify the project.

## Developer contacts

Dmitry Kolesnichenko · [GitHub](https://github.com/zeter1) · [SVG logo](Docs/branding/logo.svg)

- [Email](mailto:zeter11@gmail.com) · [Telegram](https://t.me/zeter1) · [Telegram group](https://t.me/zeterchat) · [Website](https://dkoles.com/)
- [LinkedIn](https://www.linkedin.com/in/zeter/) · [Facebook](https://www.facebook.com/zeter1) · [VK](https://vk.ru/zeter1) · [Instagram](https://www.instagram.com/zeter1992/) · [TenChat](https://tenchat.ru/zeter) · [X](https://x.com/zeter1) · [Threads](https://www.threads.com/@zeter1992) · [OK](https://ok.ru/zeter1)


## Explore ZeTer projects

[Portfolio](https://dkoles.com/) · [All repositories](https://github.com/zeter1?tab=repositories)

If the app is useful, consider starring the project on [GitHub](https://github.com/zeter1/zeter-screen-recorder).
