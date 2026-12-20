# NES Video Converter v1.0

Convert a video you own or are authorized to use into an NES 2.0 ROM for **mapper 268 (COOLBOY)**, with selectable NTSC and experimental PAL video profiles and optional mono DMC audio. This is a general-purpose converter, not a port of any particular movie.


## What's new in v1.0

- **Simple / Advanced:** use a preset with a few controls or open the full set of conversion tabs without losing your settings. The first-run setup assistant detects tools and recommends workers; it does not install software.
- **Job queue:** snapshot each source, destination and its own options. Load or remove queued jobs, run sequentially, and retry unfinished jobs after a failure. The active queue is session-only; completed ROMs remain on disk. Projects and persistent recovery retain their existing behavior.
- **Custom profiles / history:** save named configurations, including scenes, locally. The history keeps the latest 200 GUI conversion results (including errors/cancels). Portable mode uses the application's local data folder.
- **Smart storage:** measures Packed and, when needed, Delta+ using the actual encoded frame data and mapper allocation. Prefers Packed on an equal allocated size. It may take longer, and can select experimental Delta+. Compact must be enabled to benefit from a smaller power-of-two ROM. Packed is still the default.
- **Resource checks:** preflight available disk space for temporary extraction and atomic ROM output, including shared-volume accounting. Multiprocessing now uses a bounded queue to limit outstanding work and surface worker failures. CPU RGB-distance calculation uses exact integer arithmetic with smaller intermediate arrays.
- **Audio filters:** Standard (existing behavior), Voice, and Wide. They alter preprocessing for mono DMC audio; neither stereo nor CD-quality audio is possible. Use the preview to choose.
- New original icon, source release, portable packaging and Windows installer build workflow; bilingual quick-start and original test video/ROM.
- Existing .nesproj/options remain supported; recovery manifests are version-specific.

See TEST_RESULTS.md: source tests and GUI queue passed. Full v1.0 Mesen playback, physical NES, Windows binary builds and CUDA are NOT verified.

## What's new in v0.9 (retained)

- Fast, Balanced, Quality, and Small-ROM presets; automatic recommendation uses source dimensions, duration, selected TV region, scene plan and worst-case bank estimate.
- Sample comparator: up to three representative time positions per preset, measured encoder time, RGB RMSE vs the resized original, sampled stage bytes/frame and ROM size range. Errors across resolutions are indicative, not directly equivalent perceptual scores.
- Delta+ optional lossless storage searches up to four independent references per stage and uses the existing bounded sparse-update decoder. Compression gains are content dependent; Packed remains the GUI default.
- Video color restrictions (auto / mono / warm / cool), and subtitles with white, yellow, cyan, top/bottom position and one or two lines (Turbo max one).
- Visual menu editor: preview real font/tiles, menu theme/custom NES palette, positions, spacing, cursor and start/scene/replay labels. Scene gallery previews actual encoded frames.
- Manual audio offset ±2000 ms in addition to v0.8 cadence correction. Positive delays, negative advances; source extraction respects trim start.
- FFmpeg/FFprobe/Mesen discovery, ROM structural checks before saving, export diagnostic log, and explicit GitHub release check. No executable is automatically downloaded or installed.
- Existing projects remain readable; recovery manifests are version-specific. Experimental full player timing, CUDA, native drag/drop, Windows EXE and physical hardware require further testing.

See README_ES.md for Spanish quick-start instructions. CLI example:

```powershell
py converter.py input.mp4 output.nes --preset small-rom --subtitle-file captions.srt --subtitle-position top --subtitle-color yellow --audio-offset-ms 100 --sync-audio --report output.report.json
```

## What's new in v0.8 (retained)

- Pause/resume conversion (cooperative; FFmpeg is suspended when possible, and in-flight CPU work finishes before the next checkpoint).
- Persistent recovery jobs: enable **Keep resumable conversion checkpoints** in **Playback & jobs**. Cancellation or a crash leaves a private folder with the source/options identity, completed extraction/audio stages and committed frame data. Reopen a job's `job.json` using **Load recovery job…** and click Convert. The same video, font, options and artwork/subtitle files must still exist and be unchanged; unfinished extraction or audio stages restart. Checkpoint identity uses size and modification time, not a full source hash. The recovery path is printed in the log. On success, large temporary files are removed unless Keep temporary files is selected.
- Optional CUDA palette-distance accelerator via CuPy: CPU remains the default and is optimized to avoid the old four-dimensional temporary array. Auto uses a working CUDA device or falls back to CPU; GPU explicitly requests CUDA and reports an error if absent. GPU mode uses one encoder worker; performance depends on GPU and transfers. No GPU is required. For source installations, install the CuPy package appropriate for your CUDA version (e.g. `py -m pip install cupy-cuda12x` for a compatible CUDA 12 setup). The Windows build without CuPy is CPU-only. GPU execution is experimental and was not tested on a CUDA device.
- English/Spanish interface switch, persistent light/dark theme, and file drag-and-drop when tkinterdnd2/TkDND is available (normal Browse works without it). Static interface labels are translated; some dynamic logs, diagnostics, option identifiers and dialogs remain English.
- Import SubRip (.srt) captions. Cue timestamps refer to the original source before trimming. Captions are rendered into actual NES tiles at the bottom of the picture; long captions are shortened and Unicode accents are transliterated to a limited ASCII font. Turbo supports one line; other profiles up to two.
- Automatic scene suggestions (hard visual cuts detected by FFmpeg, up to 9 markers including time zero). Review and rename them before converting; this is not semantic chapter recognition.
- Optional looping after the video ends, overriding the end/replay menu.
- Audio timing adjustment for the actual nominal NTSC/PAL TV cadence (resamples input PCM before DMC encoding). Enabled by default in the GUI; opt-in via CLI. This reduces modeled cumulative drift, not a guarantee of sample-perfect synchronization.
- Experimental lossless Delta storage: a changed-byte patch references a standalone raw/RLE stage in the same packed mapper bank. No chained deltas. Random scene seeks remain self-contained. Delta uses a new player path; if compatibility is uncertain, select Packed (v0.7 storage) instead. Actual size reduction depends on content and compact mode.
- Export technical ROM report to JSON: file bytes, NES 2.0 mapper, frame counts, region/profile, FPS, groups, compression, SHA-256, audio and scene settings. The report is not a compatibility certificate.

### Quick examples

```powershell
py converter.py input.mp4 output.nes --compact --compression delta --subtitle-file captions.srt --sync-audio --checkpoint recovery-job --report output.report.json
py converter.py --resume recovery-job/job.json
py converter.py input.mp4 loop.nes --compression packed --loop --backend auto --compact
```

The v0.8 verification covers CPU, source GUI and emitted stage-decoder machine code. Full emulator playback of new options, physical hardware, CUDA, TkDND native dropping and Windows binary packaging remain to be tested. Keep Packed storage and disable experimental features as needed.

## Retained v0.7 features

| Profile | Picture | Nominal NTSC FPS | Nominal PAL FPS | Unique patterns per frame |
|---|---|---:|---:|---:|
| Classic | 128×96 | 12 | 10 | 56 |
| Smooth | 128×96 | 15 | — | 40 |
| Wide | 160×112 | 12 | 10 | 48 |
| Turbo (experimental) | 128×96 | 20 | — | 24 |

- **Packed storage:** lossless RLE of the already-encoded 240-byte NES update stages, exact stage reuse, per-frame lookup tables, and multiple logical groups packed into each 512 KiB mapper window. The ROM player decodes stages into internal RAM. Raw stages are retained if RLE is not smaller. Video quality is unchanged by the storage mode. GUI defaults to Packed; older options/CLI default to Legacy for continuity. Turbo requires Packed.
- With Packed storage the bank plan supports up to 128 logical groups (about 25:36 at standard audio with no extra scene cuts). Physical mapper windows remain limited to 64, and exact file size depends on content. Enable Compact ROM to remove unused physical windows; full mode always emits 32 MiB plus header.
- A four-second synthetic three-scene test produced 512 KiB in Packed and 2 MiB in Legacy compact mode (75% smaller, excluding 16-byte header). Mesen screenshots at the same playback position were pixel-identical. This result is not a universal compression ratio.
- Ordered Bayer dithering strength, brightness, contrast, saturation, audio gain in dB, and optional normalization. Adjustments apply to both NES previews and ROM export.
- Compare mode places the resized original beside the encoded NES picture.
- Menu background image with four NES colors and up to 32 extra tile patterns, plus Classic/Blue/Amber/Green menu palettes. All three menu pages use the same background. Detailed photos are heavily simplified.
- Timeline & size tab: analyze the trimmed duration, scrub within it, preview the chosen frame, copy the position to the scene editor, and estimate a best/worst ROM size before encoding.
- Experimental PAL support for Classic and Wide (nominal 10 FPS, PAL DMC rates and NES 2.0 region flag). Smooth and Turbo require NTSC. These modes were tested in Mesen, not on physical hardware.
- Windows installer build script (requires Inno Setup 6). Both the EXE and installer must be compiled on Windows.

## Retained v0.6 features

| Profile | Picture | Nominal NTSC FPS | Unique patterns per frame |
|---|---:|---:|---:|
| Classic | 128×96 | 12 | 56 |
| Smooth | 128×96 | 15 | 40 |
| Wide | 160×112 | 12 | 48 |

- Select an encoding profile and color search (Balanced or Enhanced). Enhanced evaluates additional palette combinations; it may be slower, and quality depends on the source.
- DMC audio rate presets: Economy (~11,186 Hz), Standard (~12,604 Hz), High (~16,885 Hz). Mono, DPCM; higher rate requires shorter banks and reduces maximum duration.
- Exact repeating input images can skip redundant encoding; identical encoded frame records share physical storage inside a bank. Legacy per-bank frame deduplication alone does not necessarily reduce final ROM size; Packed improves storage allocation.
- Trim the source with start/end timestamps. Preview and scene timestamps are relative to the beginning of the trimmed clip.
- Export a short MP4 preview (up to 3 seconds) using decoded NES tile/palette data and approximated DMC waveform. It is not an analog emulator recording.
- Save/load .nesproj files from Tools (including settings, scenes and paths). They refer to source videos, rather than embedding them.
- Batch conversion: select multiple videos and an output directory. All videos use the same current settings (including trim and scene times). Stops on the first error or cancel; completed ROMs remain.
- In-ROM playback controls: START pauses/resumes (audio resumes at the nearest aligned DMC address, not sample-exact); SELECT opens scenes or the main menu if no scenes; B returns to the main menu. A/START confirms menu entries. Controls can be turned off.

## Retained v0.5 features

- Automatic worker count based on installed **and available** RAM and logical CPU count, plus manual selection.
- Measured per-stage progress, weighted overall percent, elapsed time, encoding speed and estimated time remaining.
- Videos with no audio stream work automatically; audio can also be disabled.
- NES preview reconstructs the same compressed 8×8 patterns, tile map, attribute bytes and color palette used in the ROM. Original reduced RGB preview is also available.
- Stretch, fit (black bars), or crop source video to the 4:3 area.
- Optional start menu and end/replay menu; custom ASCII title and labels.
- Up to 9 scenes, each with a user-defined name and timestamp. Scenes are selected from the enabled menus. A/START confirms, Up/Down navigates and B returns from the selector.
- Classic 32 MiB ROM or **experimental compact ROM**, rounded up to the next power-of-two number of 512 KiB banks. Compact outputs have been smoke-tested on Mesen 2, not real hardware.
- Safe unique temporary folders, cancellation, atomic output replacement, correct font generation and shared code between the GUI and command line.

## Requirements

- Python 3 (tested with Python 3.12; a compatible modern Python with NumPy/SciPy wheels is recommended).
- FFmpeg; FFprobe is optional but recommended. Either place the executables beside the app or add them to PATH.
- Install the Python packages:

```powershell
py -m pip install -r requirements.txt
```

### Run the GUI

```powershell
py gui.py
```

Select the input file and output ROM. Set conversion options in the **Conversion** tab, profiles, audio rate and trimming in **Quality & trim**, custom scenes in **Menus & scenes**, visual/audio processing and menu artwork in **Image & sound**, recovery/subtitles/loop/backend under **Playback & jobs**, duration and estimate in **Timeline & size**, and font/temporary directory/Mesen in **Tools**. Preview can show the original resized frame or the actual NES encoding; export the short motion preview to play in any MP4 player. Click **Convert to NES**. The **Process log** tab contains detailed messages. You can open a finished ROM in Mesen directly.

### Build the Windows EXE

Double-click `build_windows.bat`, or run:

```powershell
py -m pip install -r requirements.txt pyinstaller
py build_exe.py
```

The output is `dist/NESVideoConverter-v1.0.exe`. If `ffmpeg.exe` and `ffprobe.exe` are in the project folder when building, they will be bundled; otherwise FFmpeg must be available beside the resulting EXE or on PATH. The attached v0.4 executable is not overwritten or reused. Windows compilation is not performed by a Linux PyInstaller build.

A GitHub Actions workflow is included: commit the project to your repo, open Actions → Build Windows v1.0 → Run workflow, or push a matching v1.0 tag. It builds and uploads the Windows executable, portable ZIP and installer as workflow artifacts. The workflow has not been executed here.

### Build the full release (Windows only)

Install Python 3.12, FFmpeg/FFprobe and Inno Setup 6, then run `build_release.bat`.
This runs tests, builds the EXE, creates `dist/NESVideoConverter-v1.0-Portable.zip`
and compiles the setup executable. Extract the portable archive to a writable
directory; its local `data` directory stores settings, profiles, history and
default recovery jobs. FFmpeg must still be installed unless bundled.
For distribution, comply with dependency licenses (see NOTICE.txt).

### Build the installer (Windows only)

1. Build the EXE above. For a portable application, put trusted FFmpeg and FFprobe executables beside the source before building.
2. Install Inno Setup 6.
3. Run build_installer.bat. It compiles installer.iss to dist/NESVideoConverter-v1.0-Setup.exe.

This package contains the scripts, not the Windows binaries. The installer build has not been executed here.

## Command line

Convert all steps using a single command:

```powershell
py converter.py input.mp4 output.nes --workers auto
py converter.py input.mp4 output.nes --compression smart --compact --audio-filter voice --report output.report.json
py converter.py input.mp4 output.nes --workers 4 --compact --silent
py converter.py input.mp4 output.nes --options options.example.json
py converter.py input.mp4 output.nes --profile smooth --audio-quality high --quality enhanced --trim-start 0:10 --trim-end 0:30 --compact --compression packed
py converter.py input.mp4 output.nes --profile turbo --compression packed --compact --dither 40 --brightness 5 --contrast 1.15 --saturation 0.9 --gain-db -3
py converter.py input.mp4 output.nes --profile classic --region pal --compression packed --compact --menu-background background.png --menu-theme blue
```

The supplied example uses scenes at 0:00 and 0:01; use a video longer than 1 second or adjust the timestamps. Options JSON fields are documented by the example. Use `--overwrite` only to replace an existing output. Use `--keep-temp` to retain that conversion's private temporary folder.

The original low-level interface is still available (example below is for Classic / Standard; use matching dimensions, FPS, PCM sample rate, and options throughout):

```powershell
ffmpeg -i input.mp4 -vf "fps=12,scale=128:96:flags=lanczos" -an -f rawvideo -pix_fmt rgb24 frames.rgb
ffmpeg -i input.mp4 -vn -ac 1 -ar 12604 -f s16le audio.raw
py encode_video.py frames.rgb frames.bin --workers auto
py encode_audio.py audio.raw audio.bin N --options options.example.json
py build.py frames.bin audio.bin output.nes font.bin --options options.example.json
```

Replace N with the exact RGB frame count: `frames.rgb` size divided by 36,864. If the video has no audio, use `--silent` on the encoder and builder, or simply use the full converter (recommended).

## Automatic workers

The auto policy is conservative; logical CPU count and currently available RAM can reduce these targets:

| Installed RAM | Target maximum |
|---|---:|
| Under 5 GiB | 2 |
| 5–9.99 GiB | 4 |
| 10–19.99 GiB | 8 |
| 20–39.99 GiB | 12 |
| 40 GiB or more | 16 |

It estimates 0.5 GiB per process after reserving 1.25 GiB. It is a heuristic, not guaranteed memory consumption. Manual worker counts up to the logical CPU count are supported. Encoding output does not change with worker count; the test compares 1 vs 2 processes byte-for-byte.

## Limitations and compatibility

- Legacy Classic/Standard allows up to 12:48; Packed/Delta Classic/Standard allows up to 25:36 logically. High-rate audio and scene boundaries can reduce that duration. Each scene can split a logical group; the builder validates the logical limit (64 Legacy or 128 Packed/Delta) and physical mapper limit (64).
- Scene timestamps round to the nearest encoded frame and must be unique and within the video. Scene names: printable ASCII, up to 27 characters. Title up to 28, labels up to 24.
- Graphics use 24–56 unique patterns per frame (profile-dependent), four palettes and a centered limited-resolution image area. The preview uses an approximate RGB representation of the NES palette; emulator/hardware output may differ slightly.
- Progress for completed frames/banks is measured exactly, while the global weighted percentage and estimated remaining time vary with content and machine.
- Compact mode is **opt-in**; use classic 32 MiB if an emulator or flash cartridge rejects reduced-size ROMs. Not compatible with an ordinary MMC3 cart.
- Uses nominal NTSC/PAL playback schedules. Region and profile restrictions are validated. Final verification on actual hardware, sustained long video playback, other emulators and Windows EXE is pending.
- Cancel checks run during FFmpeg extraction, frame encoding, DMC encoding and ROM writing; some indivisible operations (such as probing/filtering) can take a moment to finish.

## Tests

```powershell
py -m unittest discover -s tests -v
```

See `TEST_RESULTS.md` for the tests performed on this version and the sample emulator scripts in tests.

## Credits

The supplied bitmap font is derived from the public-domain `font8x8_basic.h`. No example movie/music is included. The converter retains the original v0.4 encoder/player design with general scene planning and shared pipeline.
