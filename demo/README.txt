NES Video Converter 1.0 — original synthetic demonstration

demo.mp4: generated 2-second moving test pattern and tone (not a commercial video).
captions.srt: original test subtitle.
options.json: editable scene, menu, subtitle and conversion options.
demo.nes: 24 frames, 524,304 bytes, NES 2.0 mapper 268 (COOLBOY), NTSC,
           12 nominal FPS, mono DMC, two scenes, Smart selected Packed.
report.json: structural report and SHA-256.

Open demo.nes in a compatible emulator such as Mesen. Use Up/Down to
navigate and A/START to choose Play or Scene Selection, B to go back.
When playback ends, choose Replay or Scene Selection. START can pause
or resume; SELECT opens the scenes. Audio and PPU playback still
require manual emulator validation in 1.0.

Rebuild from this folder with Python and FFmpeg installed:
  python ../converter.py demo.mp4 demo.nes --font ../font.bin --options options.json --report report.json --overwrite

Este ejemplo original permite comprobar los menús, escenas, subtítulos,
imagen y audio sin una NES física. El archivo ha pasado comprobaciones
de estructura; la reproducción completa en Mesen está pendiente.
