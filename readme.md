# NES Video Converter (Mapper 268 / COOLBOY)

Convert any video you own or are authorized to use into a playable **NES 2.0 ROM** with synchronized video, mono DMC audio, and simple start/end menus.

## Features & Technical Specs

- **Resolution & Frame Rate:** `128x96` pixels at nominal `12 FPS`
- **Audio:** Mono DMC, `~12604 Hz`
- **Target Hardware:** Mapper 268 (`COOLBOY`), NES 2.0 format, `32 MiB` PRG ROM
- **Menus & Controls:**
  - **Start Menu:** `START`
  - **End Menu:** `PLAY AGAIN?`
  - **Input:** Press `A` or `START` to play/replay from the beginning

## Requirements

- **Python 3** with `numpy` and `scipy`:
  ```bash
  pip install numpy scipy
  ```
- **FFmpeg** installed and available in your system `PATH`
- **`font.bin`** (derived from `font8x8_basic.h`, a public-domain 8×8 bitmap font)
- **Converter scripts:** `encode_video.py`, `encode_audio.py`, and `build.py`

## How to Use

Replace `input.webm` with your source video and `<N>` with the exact number of extracted frames.

### 1. Extract Video Frames and Raw Audio

```bash
ffmpeg -i input.webm -vf "fps=12,scale=128:96:flags=lanczos" -an -f rawvideo -pix_fmt rgb24 frames.rgb
ffmpeg -i input.webm -vn -ac 1 -ar 12604 -f s16le audio.raw
```

### 2. Check the Exact Frame Count (`<N>`)

Each RGB frame is `128 * 96 * 3 = 36864` bytes:

```powershell
py -c "from pathlib import Path; b=Path('frames.rgb').stat().st_size; print('N =', b//(128*96*3))"
```

### 3. Encode Video and Audio

```powershell
py encode_video.py frames.rgb frames.bin
py encode_audio.py audio.raw audio.bin <N>
```

> **Note:** Make sure the `<N>` value passed to `encode_audio.py` matches the exact frame count of `frames.rgb` to keep audio and video in sync.

### 4. Build the NES ROM

```powershell
py build.py frames.bin audio.bin output.nes font.bin
```

## Testing in Mesen 2

To run the ROM or optional Lua test scripts in **Mesen 2**:

1. Configure a standard **NES controller on Port 1**.
2. If using Lua scripts, enable **file access permissions** in Mesen's Lua settings.
3. Any generated logs will be saved in the current working directory.

> **Tip:** To make the `128x96` playback area larger on screen, go to **Options → Video → Scale** (or press `F11` for fullscreen) and optionally adjust **Overscan** in Mesen.

## Credits

- Bitmap font based on `font8x8_basic.h` (public domain).