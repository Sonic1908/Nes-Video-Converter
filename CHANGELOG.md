# Changelog

## 1.0
- Add Simple/Advanced interface and first-run setup assistant.
- Add independent per-job queue snapshots, local history and custom profiles.
- Add Smart allocation-based Packed/Delta+ selection and disk preflight.
- Add selectable Standard/Voice/Wide audio filters, exact lower-memory CPU distance calculation and bounded worker tasks.
- Add original icon, isolated portable data, Windows release packaging and bilingual guides.
- Preserve earlier conversion functionality; version-specific recovery.

## 0.9
- Add Fast/Balanced/Quality/Small-ROM presets, automatic recommendations and sampled comparison.
- Add multi-anchor Delta+ storage; retain existing Packed/Delta/Legacy.
- Add visual menu editor, customizable text positions/colors/cursor and scene thumbnails.
- Add video palette restrictions, subtitle position/color/line count and audio offset.
- Add tool detection, ROM structure checks, log export and explicit GitHub release checks.
- Retain v0.8 recovery, conversion pause, projects and regional profiles.

## 0.8
- Add persistent conversion recovery, pause/resume and frame-boundary checkpoints.
- Lower CPU palette-distance working memory; optional experimental CuPy/CUDA backend.
- Add Spanish UI labels, dark theme and optional TkDND file dropping.
- Add SRT subtitles, scene-cut proposals, loop playback and audio cadence adjustment.
- Add experimental lossless sparse delta storage with random-access decoding.
- Add JSON technical ROM report and SHA-256.
- Retain v0.7 Packed and Legacy and update Windows packaging scripts.

## 0.7
- Add lossless stage RLE, stage deduplication and logical-to-physical mapper bank packing.
- Extend packed planning to 128 logical groups, maintaining 64 physical mapper windows.
- Add experimental Turbo 20 FPS (24 tiles) and PAL Classic/Wide 10 FPS.
- Add ordered dithering, brightness, contrast, saturation, gain and optional normalization.
- Add original/NES comparison, trim-relative timeline, approximate ROM size range.
- Add user-supplied menu background and four menu color themes.
- Move menu font/art out of the fixed player code bank into group metadata.
- Add Windows Inno Setup project and build script.
- Keep legacy storage, projects, batch, preview, audio, scenes and playback controls.


## 0.6
- Add Classic, Smooth and Wide playback profiles.
- Add Enhanced palette search, repeat-frame encoding cache and intra-bank frame deduplication.
- Add Economy, Standard and High DMC rates; pause/resume and in-video navigation.
- Add source trimming and short MP4 NES A/V preview export.
- Add project save/load and batch conversion with safe output checks.
- Keep v0.5 menus, workers, progress, compact ROM and command-line functionality.
- Update Windows build scripts and CI workflow.

# Changelog

## v0.5
- Adaptive RAM/CPU worker selection and manual overrides.
- Real per-stage progress, weighted overall percentage and estimated completion time.
- Silent video support and audio toggle.
- Encoded CHR/palette preview, aspect fit/crop/stretch.
- Optional custom start/replay menus and nine generic scene bookmarks.
- Optional smaller power-of-two PRG ROM sizes.
- Safe temp cleanup, cancellation, validated input and atomic output.
- Fixed font generation; unified CLI/GUI/build code, tests and Windows build workflow.
