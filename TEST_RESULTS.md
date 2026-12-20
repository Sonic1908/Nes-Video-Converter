# NES Video Converter 1.0 — verification

## Automated tests: 37 passed on Linux

32 retained tests plus 5 v1.0 tests:
- Smart selection measured allocated mapper windows, including a case where
  Delta+ wins; emitted stage-loader CPU harness verified random stage access.
- Disk-space reservation and aggregation on a shared volume.
- Per-job independent snapshots, saved options, local conversion history and
  portable data location.
- Exact integer parity of palette distances; audio filter differences.
- Real FFmpeg pipeline with Smart, chosen/requested storage report, insufficient
  disk detection before creating output, and structural verification.

## GUI verification

Source Tkinter GUI opened on a Linux virtual display. First-run wizard,
Spanish/dark theme, simple and advanced controls, saved profile, two independently
configured queued conversions with actual CPU multiprocessing, Smart/Packed,
wide audio preprocessing, subtitles and persistent history tested. Both
completed with 524,304-byte structurally verified ROMs (24 frames).

## Pending validation

Mesen was not available: the CPU subroutine harness and header checks do not
validate PPU/APU behavior or complete playback. The included original demo ROM
is for manual emulator verification. Smart can select experimental Delta+;
Packed is the default. PAL, Turbo, compact, Delta and new playback features
retain their historical limitations. The new Windows EXE, installer, portable
binary, Windows CI, CUDA, native TkDND, real network release check and physical
hardware have not been tested here. No GitHub publication was performed.

---

## Historical v0.9 verification

## Automated tests: 32 tests

26 inherited v0.5–v0.8 regression tests and 6 v0.9 tests:
- Delta+ generated machine code: read 80 stages in reverse order through the
  actual emitted 6502 stage-load subroutine; byte-identical reconstruction and
  smaller synthetic payload than single-anchor Delta.
- Custom menu layout, font rendering, emitted row/cursor address tables, valid
  mapper header and corrupted/truncated ROM rejection.
- Fast color search, palette restrictions, top/bottom color subtitles across
  Classic/Smooth/Wide/Turbo with exact reserved rows.
- Preset application/recommendation and numeric version comparison.
- Real FFmpeg audio delay (300 ms), fast Delta+ full pipeline, report fields,
  ROM structural check, and four-preset sample comparison.
- Tool detection via a local fixture and mocked GitHub release response.

## GUI source smoke tests

Linux Tkinter virtual display: Spanish and dark mode, auto recommendation,
four-preset comparator, live menu editor and apply, scene thumbnail gallery,
custom palette/subtitles and audio offset, fast Delta+ conversion, report export,
ROM verifier, log export and FFmpeg/FFprobe detection. Generated 24 frames with
two scene groups in a 524,304-byte sample ROM. Checked final default 950×810
layout and scroll access in 890×700 window. See demo/ for the original synthetic
source, options, caption file, built ROM and report.

## Pending validation

Mesen was not installed in the execution environment. Structural verification and
the focused decoder harness do not replace full NES emulation. Delta/Delta+,
PAL/Turbo, loop/audio timing and compact storage remain experimental. Native CUDA,
TkDND, Windows EXE/installer, physical hardware and real network GitHub release
query remain untested here. No GitHub push was performed. The explicit release
checker does not download executable updates.

---

## Historical v0.8 verification

## Automated tests: 26/26 passed on Linux

All 19 inherited v0.5–0.7 tests passed, plus 7 new tests:
- Generated Delta ROM: actual emitted 6502 stage-decoder instructions were executed with a focused CPU harness, comparing 180 randomly accessed stage outputs against source bytes. Raw and RLE reference stages were exercised. Delta payload was smaller than Packed for this synthetic fixture.
- Subtitle timing, ASCII transliteration and exact bottom 16-pixel output across all four profiles.
- Exact integer parity of the optimized CPU palette distance and Auto backend fallback.
- Loop control-flow and adjusted audio timing math checks.
- Real FFmpeg pause/resume test.
- Cancel during video encoding, append simulated uncommitted partial data, recover, and compare the resulting ROM byte-for-byte with uninterrupted conversion. Report SHA-256 verification and subtitle preview/MP4 export.
- Automatic scene detection on a synthetic black-to-white hard cut.

## GUI end-to-end smoke test

Opened the source Tkinter GUI using an Xorg virtual display at 930×760. Switched to Spanish/dark theme, previewed a synthetic video with SRT, detected scene markers, initiated a conversion, paused/resumed, generated a compact Delta loop ROM with audio timing adjustment and exported its JSON report. The output has 24 frames, 524,304 bytes, 8 delta stages, and NES 2.0 mapper 268.

The demo folder contains the synthetic source video, original captions, resulting NES ROM and report. Open the ROM in a mapper-268-compatible emulator to independently test playback of the new modes.

## Remaining validation

The focused 6502 harness is not a full NES emulator: no PPU, audio, MMC3 timing or full player IRQ validation. Mesen was not available during this version's verification. New Delta playback, loop behavior and A/V cadence correction still need full emulator verification. Windows EXE/installer, actual CUDA execution, native TkDND dropping and physical NES/flashcart testing have not been verified. CPU is the default backend and Packed is the default GUI storage. No GitHub push or release was made.

---

## Historical v0.7 verification (not rerun in v0.8)

## Automated Python tests: 19/19 passed on Linux

Previous 12 regression tests and 7 new tests passed. New coverage:
- RLE round-trip across 105 cases, including random bytes, long repetitions, literal packet boundaries and raw fallback.
- Reconstruction of every stage through the actual packed bank/offset metadata, with mixed raw and RLE stages.
- Packed 3-logical-group compact ROM is 524,304 bytes vs Legacy 2,097,168 bytes.
- Turbo and PAL profile timing settings and NES 2.0 region header.
- Picture adjustments and dithering; audio gain changes the decoded DMC waveform.
- Background art limits and 128 logical groups (Wide, 9 long scene labels, long title, background). Builder produced 5 physical windows for the repeated-frame fixture; code fit inside its fixed 8 KiB bank.

## Mesen 2 emulator
Synthetic original fixtures only:
- Classic packed A/V with 3 scenes in one physical mapper window: scene seeking, DMC start register, end menu, replay, SELECT, B, A all passed.
- Same 4-second A/V clip (48 frames; three scenes) in Legacy and Packed, both compact: 2,097,168 bytes vs 524,304 bytes. Stored video payload 98,304 bytes vs 38,593 bytes. Main menu, scene menu, end menu and replay screenshot comparisons were pixel-identical.
- Turbo (NTSC, 20 FPS): all 80 frames, one update every 3 VBlanks, pause/resume, DMC rate and final menu.
- PAL Classic and Wide (10 FPS): each 40 frames, 5 VBlanks/frame, pause/resume, DMC rate and final menu. ROM PAL header verified.
- Smooth Packed / High DMC: 60 frames, 4 VBlanks/frame, pause/resume and end menu.
- Wide Packed / Enhanced: 48 frames, 5 VBlanks/frame, pause/resume and end menu.
- Long synthetic fixture, 195 seconds, 17 logical groups in 2 physical mapper windows: directly sought scene in logical group 16 (second physical window), played all 36 final-scene frames. Not a continuous 195-second playback test.
- Legacy regression: scene navigation/replay, silent 512 KiB ROM (18 frames), 32 MiB autoplay ROM (36 frames) all passed.

For reproducibility, generate fixtures using tests/make_v07_roms.py and tests/make_smoke_roms.py from a scratch working directory. Use tests/av_test.lua and controls_test.lua for packed.nes or av.nes; turbo_test.lua, pal_test.lua, pal-wide_test.lua, smooth_test.lua, wide_test.lua for corresponding ROMs; cross_test.lua for long.nes. Lua file I/O and controller port 1 must be enabled. Relative output paths may need to be changed to absolute writable locations for Mesen's script sandbox.

## GUI
Linux Tkinter at 930×760: quality/storage/region, image/audio adjustments, custom background selection, timeline and size estimate, scene insertion, trim, compare preview, MP4 preview export, Turbo conversion and project save/load passed. Existing batch workflow retained and was covered in v0.6 and project/batch planning regression tests.

## Limitations
Physical NES/flashcart, other emulators, continuous long video playback, subjective audio listening quality, Windows EXE and Inno Setup installer build are not verified. Turbo, PAL and Compact mode remain experimental. Turbo trades detail for speed (24 tile patterns). DMC resume is approximate. Packed compression is lossless relative to the already lossy NES frame encoding; ROM savings depend on content and Compact mode. No GitHub release/push was made.
