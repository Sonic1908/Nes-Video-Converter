import json
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np

FRAME_BYTES = 128 * 96 * 3
WIDTH, HEIGHT = 128, 96

_RGB_PAL = np.array([int(c, 16) for c in """
626262 001fb2 2404c8 5200b2 730076 800024 730b00 522800 244400 005700 005c00 005324 003c76 000000 000000 000000
ababab 0d57ff 4b30ff 8a13ff bc08d6 d21269 c72e00 9d5400 607b00 209800 00a300 009942 007db4 000000 000000 000000
ffffff 53aeff 9085ff d365ff ff57ff ff5dcf ff7757 fa9e00 bdc700 7ae700 43f611 26ef7e 2cd5f6 4e4e4e 000000 000000
ffffff b6e1ff ced1ff e9c3ff ffc0ff ffc4e5 ffcece ffe1b6 e6f09b ccf99b b8f9b8 a9f9d3 a9edf6 b8b8b8 000000 000000
""".split()], dtype=np.uint32)
_RGB_PAL = np.stack([(_RGB_PAL >> 16) & 255, (_RGB_PAL >> 8) & 255, _RGB_PAL & 255], axis=-1).astype(np.int32)
_VALID = np.array([i for i in range(64) if i % 16 <= 12 or i in (15, 45, 61)])
_BASE_PAL = [
    (15, 0, 16, 32), (15, 1, 17, 33), (15, 6, 23, 54), (15, 7, 39, 55),
    (15, 5, 21, 54), (15, 9, 25, 41), (15, 12, 28, 44), (15, 2, 18, 35),
    (15, 6, 7, 55), (15, 16, 39, 55), (15, 21, 37, 32), (15, 17, 44, 32),
    (15, 9, 42, 32), (15, 0, 16, 55), (15, 1, 6, 55), (15, 6, 17, 32),
]
_LUT_BITS = np.array([bin(i).count("1") for i in range(256)], dtype=np.int64)


def _popcount_u64(arr: np.ndarray) -> np.ndarray:
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(arr)
    return _LUT_BITS[arr.view(np.uint8).reshape(arr.shape + (8,))].sum(axis=-1)


def _encode_rgb_frame(a_u8: np.ndarray):
    a = a_u8.astype(np.int32)
    blocks = a.reshape(6, 16, 8, 16, 3).transpose(0, 2, 1, 3, 4).reshape(48, 256, 3)
    d = ((blocks[:, :, None, :] - _RGB_PAL[None, None, :, :]) ** 2).sum(-1)
    near = _VALID[d[:, :, _VALID].argmin(-1)]
    cands = set(_BASE_PAL)
    for r in near:
        cnt = np.bincount(r, minlength=64)
        top = [int(x) for x in np.argsort(cnt)[::-1] if x != 15 and cnt[x] > 0][:3]
        while len(top) < 3:
            top.append(next(x for x in (0, 16, 32, 33) if x not in top))
        cands.add((15, *top))
    pal = np.array(sorted(cands), dtype=np.uint8)
    err = np.stack([d[:, :, p].min(-1).sum(-1) for p in pal], axis=1)
    best = np.full(48, 1e30)
    choices = []
    for _ in range(4):
        k = int(np.argmin(np.minimum(best[:, None], err).sum(0)))
        choices.append(k)
        best = np.minimum(best, err[:, k])
    p = pal[choices]
    assign = err[:, choices].argmin(1)
    idx = np.empty((48, 256), np.uint8)
    attrs = np.zeros(64, np.uint8)
    for k, choice in enumerate(assign):
        idx[k] = d[k][:, p[choice]].argmin(-1)
        gx = 4 + k % 8
        gy = 4 + k // 8
        attrs[(gy // 2) * 8 + gx // 2] |= int(choice) << ((gy % 2) * 4 + (gx % 2) * 2)
    idx = idx.reshape(6, 8, 16, 16).transpose(0, 2, 1, 3).reshape(HEIGHT, WIDTH)
    tiles = idx.reshape(12, 8, 16, 8).transpose(0, 2, 1, 3).reshape(192, 8, 8)
    enc = np.concatenate([
        np.packbits(tiles & 1, axis=2).reshape(192, 8),
        np.packbits((tiles >> 1) & 1, axis=2).reshape(192, 8),
    ], axis=1)
    uni, which, inv, cnt = np.unique(enc, axis=0, return_index=True, return_inverse=True, return_counts=True)
    u = len(uni)
    if u <= 56:
        selected = np.arange(u)
        tilemap = inv
    else:
        masks = np.stack([
            np.packbits((tiles == c).reshape(192, 64), axis=1).copy().view(np.uint64).ravel()
            for c in range(4)
        ])
        tp = assign.reshape(6, 8).repeat(2, axis=0).repeat(2, axis=1).ravel()
        cdist = ((_RGB_PAL[p][:, :, None, :] - _RGB_PAL[p][:, None, :, :]) ** 2).sum(-1).astype(np.int32)
        costs = np.zeros((192, u), dtype=np.int64)
        for c in range(4):
            for j in range(4):
                if c == j:
                    continue
                w = cdist[tp, c, j]
                overlap = _popcount_u64(masks[c, :, None] & masks[j, which][None, :])
                costs += overlap * w[:, None]
        selected = [int(cnt.argmax())]
        best_c = costs[:, selected[0]].copy()
        for _ in range(55):
            pos = int(np.argmax(best_c * np.sqrt(cnt[inv])))
            sel = int(inv[pos])
            selected.append(sel)
            best_c = np.minimum(best_c, costs[:, sel])
        selected = np.array(selected)
        tilemap = costs[:, selected].argmin(1)
    pattern = uni[selected].tobytes().ljust(896, b"\0")
    nam = tilemap.astype(np.uint8).tobytes()
    buf = b"".join(pattern[k * 240:(k + 1) * 240] + bytes(16) for k in range(3))
    buf += pattern[720:] + nam[:64] + bytes(16)
    buf += nam[64:] + attrs.tobytes() + p.tobytes() + bytes(48)
    buf += bytes(768)
    return buf, u


def _worker_frame(args):
    rgb_path, i = args
    frames = np.memmap(rgb_path, np.uint8, "r").reshape(-1, HEIGHT, WIDTH, 3)
    return _encode_rgb_frame(frames[i])


def resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def config_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "nes_converter_config.json"
    return Path(__file__).resolve().parent / "nes_converter_config.json"


def find_ffmpeg() -> str:
    bundled = resource_path("ffmpeg.exe")
    if bundled.is_file():
        return str(bundled)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError("ffmpeg was not found. Put ffmpeg.exe next to the app or add it to PATH.")


def extract_font_bin_from_header(header_path: Path, out_bin: Path) -> None:
    text = header_path.read_text(encoding="utf-8", errors="ignore")
    rows = re.findall(r"\{((?:\s*0x[0-9a-fA-F]+,\s*){7}\s*0x[0-9a-fA-F]+)\s*\}", text)
    if len(rows) < 128:
        raise ValueError("Could not find 128 glyphs in header file.")
    glyphs = [bytes(int(x.strip(), 16) for x in r.split(",")) for r in rows[:128]]
    raw = b"".join(glyphs)
    out_bin.write_bytes((raw + b"\x00" * 1536)[:1536])


def encode_video_file(rgb_path: Path, out_bin: Path, log_fn) -> None:
    frames = np.memmap(str(rgb_path), np.uint8, "r").reshape(-1, HEIGHT, WIDTH, 3)
    total = len(frames)
    total_u = 0
    workers = min(8, os.cpu_count() or 1)
    rgb_str = str(rgb_path)

    with multiprocessing.Pool(workers) as pool, open(out_bin, "wb") as out:
        tasks = ((rgb_str, i) for i in range(total))
        for i, (buf, u) in enumerate(pool.imap(_worker_frame, tasks, chunksize=8), 1):
            out.write(buf)
            total_u += u
            if i % 120 == 0 or i == total:
                log_fn(f"Video encoded: {i}/{total} frames (avg unique: {round(total_u / i)})")


def encode_audio_file(raw_path: Path, out_bin: Path, num_frames: int, log_fn) -> None:
    from scipy.signal import butter, sosfiltfilt

    sr = 1789773 / 142
    raw = np.fromfile(str(raw_path), dtype="<i2").astype(np.float64) / 32768
    raw = sosfiltfilt(butter(2, [100, 2800], btype="bandpass", fs=sr, output="sos"), raw)
    peak = max(0.03, float(np.quantile(np.abs(raw), 0.995)))
    raw = np.tanh(raw / peak * 1.4) * 37 + 64

    starts = list(range(0, num_frames, 144))
    n = 4081 * 5 * 8
    out = bytearray()
    levels = []

    for g, frame in enumerate(starts):
        start = max(0, round(frame / 12 * sr))
        x = raw[start:start + n]
        x = np.pad(x, (0, n - len(x)), constant_values=64)
        data = bytearray(n // 8)
        d = 64
        seeklevel = 64
        for i, t in enumerate(x):
            if t >= d:
                if d <= 125:
                    d += 2
                data[i // 8] |= 1 << (i & 7)
            elif d >= 2:
                d -= 2
            if i == 1023 and g:
                seeklevel = d
        out.extend(data)
        levels.append(seeklevel)

    out_bin.write_bytes(out)
    Path(str(out_bin) + ".dac").write_bytes(bytes(levels))
    log_fn(f"Audio encoded: {len(starts)} groups, {len(out)} bytes.")


def build_nes_rom(video_bin: Path, audio_bin: Path, out_rom: Path, font_path: Path, log_fn) -> None:
    video = video_bin.read_bytes()
    audio = audio_bin.read_bytes()
    n = len(video) // 2048
    dacs = Path(str(audio_bin) + ".dac").read_bytes()
    g_total = len(dacs)
    if not (0 < g_total <= 64):
        raise ValueError(f"Audio group count out of range (1..64): {g_total}")
    starts = [min(i * 144, n) for i in range(g_total)]
    ends = starts[1:] + [n]

    class Asm:
        def __init__(self):
            self.b = bytearray()
            self.labels = {}
            self.fix = []

        def label(self, name):
            self.labels[name] = 0xE000 + len(self.b)

        def emit(self, *v):
            self.b.extend(v)

        def abs(self, op, val):
            self.emit(op)
            if isinstance(val, str):
                self.fix.append((len(self.b), val, "abs"))
                self.emit(0, 0)
            else:
                self.emit(val & 255, val >> 8)

        def branch(self, op, name):
            self.emit(op)
            self.fix.append((len(self.b), name, "rel"))
            self.emit(0)

        def finish(self):
            for pos, name, kind in self.fix:
                val = self.labels[name]
                if kind == "abs":
                    self.b[pos:pos + 2] = val.to_bytes(2, "little")
                else:
                    off = val - (0xE000 + pos + 1)
                    assert -128 <= off <= 127, (name, off)
                    self.b[pos] = off & 255

    a = Asm()
    e, A, B, L = a.emit, a.abs, a.branch, a.label

    def reg(i):
        e(0xA9, 0x40 | i, 0x85, 9)
        A(0x8D, 0x8000)

    def addr(v):
        e(0xA9, v >> 8)
        A(0x8D, 0x2006)
        e(0xA9, v & 255)
        A(0x8D, 0x2006)

    L("reset")
    e(0x78, 0xD8, 0xA2, 0xFF, 0x9A, 0xE8)
    for v in [0x2000, 0x2001, 0x4010, 0x4015, 0xE000, 0xA001, 0x6000, 0x6001, 0x6002, 0x6003]:
        A(0x8E, v)
    e(0xA9, 0x40)
    A(0x8D, 0x4017)
    e(0xA9, 0)
    for z in range(19):
        e(0x85, z)
    A(0x2C, 0x2002)
    for k in range(2):
        L("wait" + str(k))
        A(0x2C, 0x2002)
        B(0x10, "wait" + str(k))
    for i, v in enumerate([0, 2, 4, 5, 6, 7, 60, 0]):
        reg(i)
        e(0xA9, v)
        A(0x8D, 0x8001)
    e(0xA9, 0)
    A(0x8D, 0xA000)
    A(0x2C, 0x2002)
    addr(0)
    e(0xA9, 0, 0xA2, 16, 0xA0, 0)
    L("chr_clear")
    A(0x8D, 0x2007)
    e(0xC8)
    B(0xD0, "chr_clear")
    e(0xCA)
    B(0xD0, "chr_clear")
    reg(0)
    e(0xA9, 4)
    A(0x8D, 0x8001)
    A(0x2C, 0x2002)
    addr(0)
    e(0xA2, 0)
    for i in range(6):
        L("font_copy" + str(i))
        A(0xBD, "font" + str(i))
        A(0x8D, 0x2007)
        e(0xE8)
        B(0xD0, "font_copy" + str(i))
    A(0x20, "draw_menu")
    L("menu_loop")
    A(0x20, "menu_wait")
    A(0x20, "controller")
    L("try_confirm")
    e(0xA5, 15, 0x29, 0x90)
    B(0xF0, "menu_loop")
    e(0xA9, 0, 0x85, 4)
    A(0x4C, "launch")
    L("menu_wait")
    A(0x2C, 0x2002)
    L("menu_wait_loop")
    A(0x2C, 0x2002)
    B(0x10, "menu_wait_loop")
    e(0x60)
    L("controller")
    e(0xA9, 1)
    A(0x8D, 0x4016)
    e(0xA9, 0)
    A(0x8D, 0x4016)
    e(0x85, 14, 0xA2, 8)
    L("read_pad")
    A(0xAD, 0x4016)
    e(0x4A, 0x26, 14, 0xCA)
    B(0xD0, "read_pad")
    e(0xA5, 14, 0x45, 13, 0x25, 14, 0x85, 15, 0xA5, 14, 0x85, 13, 0x60)
    L("draw_menu")
    e(0xA9, 0)
    A(0x8D, 0x2001)
    A(0x8D, 0x2000)
    A(0x2C, 0x2002)
    addr(0x2000)
    e(0xA9, 0, 0xA2, 4, 0xA0, 0)
    L("menu_clear")
    A(0x8D, 0x2007)
    e(0xC8)
    B(0xD0, "menu_clear")
    e(0xCA)
    B(0xD0, "menu_clear")
    addr(0x3F00)
    for v in [15, 32, 15, 15]:
        e(0xA9, v)
        A(0x8D, 0x2007)
    e(0xA5, 11)
    B(0xF0, "rows_main")
    e(0xA2, 1, 0xA9, 2)
    B(0xD0, "rows_begin")
    L("rows_main")
    e(0xA2, 0, 0xA9, 1)
    L("rows_begin")
    e(0x85, 16)
    L("row_loop")
    A(0xBD, "row_hi")
    A(0x8D, 0x2006)
    A(0xBD, "row_lo")
    A(0x8D, 0x2006)
    A(0xBD, "text_lo")
    e(0x85, 0)
    A(0xBD, "text_hi")
    e(0x85, 1, 0xA0, 0)
    L("text_loop")
    e(0xB1, 0, 0xC9, 0xFF)
    B(0xF0, "row_done")
    A(0x8D, 0x2007)
    e(0xC8)
    B(0xD0, "text_loop")
    L("row_done")
    e(0xE8, 0xE4, 16)
    B(0xD0, "row_loop")
    A(0x20, "show_cursor")
    A(0x20, "menu_wait")
    e(0xA9, 0)
    A(0x8D, 0x2005)
    A(0x8D, 0x2005)
    A(0x8D, 0x2000)
    e(0xA9, 0x0A)
    A(0x8D, 0x2001)
    e(0x60)
    L("show_cursor")
    e(0xA9, ord(">") - 32)
    A(0x20, "cursor")
    e(0xA9, 0)
    A(0x8D, 0x2005)
    A(0x8D, 0x2005)
    A(0x8D, 0x2000)
    e(0x60)
    L("cursor")
    e(0x85, 17, 0xA6, 12)
    A(0xBD, "cursor_hi")
    A(0x8D, 0x2006)
    A(0xBD, "cursor_lo")
    A(0x8D, 0x2006)
    e(0xA5, 17)
    A(0x8D, 0x2007)
    e(0x60)
    L("launch")
    e(0x78, 0xA9, 0)
    A(0x8D, 0x2001)
    A(0x8D, 0x2000)
    for z in (2, 3, 5, 6, 7, 8):
        e(0x85, z)
    e(0xA6, 4)
    A(0xBD, "group_reg0")
    A(0x8D, 0x6000)
    A(0xBD, "group_reg1")
    A(0x8D, 0x6001)
    reg(0)
    e(0xA9, 0)
    A(0x8D, 0x8001)
    reg(1)
    e(0xA9, 2)
    A(0x8D, 0x8001)
    A(0x2C, 0x2002)
    for nt in [0x2000, 0x2400]:
        addr(nt)
        e(0xA2, 0)
        for k in range(4):
            L(f"nt{nt}_{k}")
            A(0xBD, f"map{k}")
            A(0x8D, 0x2007)
            e(0xE8)
            B(0xD0, f"nt{nt}_{k}")
    L("preload")
    A(0x20, "stage_load")
    A(0x20, "upload")
    e(0xA5, 3)
    B(0xF0, "preload")
    L("enable_wait")
    A(0x2C, 0x2002)
    B(0x10, "enable_wait")
    e(0xA9, 0)
    A(0x8D, 0x2005)
    A(0x8D, 0x2005)
    e(0xA5, 6, 0x4A, 0x09, 0x80, 0x85, 8)
    A(0x8D, 0x2000)
    e(0xA9, 0x0A)
    A(0x8D, 0x2001)
    A(0x20, "audio_seek")
    e(0x58)
    L("main")
    e(0xA5, 5)
    B(0xD0, "main")
    e(0xA6, 4, 0xA5, 3)
    A(0xDD, "group_counts")
    B(0xD0, "stage_next")
    e(0xE0, g_total - 1)
    B(0xD0, "continue_group")
    A(0x4C, "the_end")
    L("continue_group")
    A(0x20, "group_next")
    L("stage_next")
    A(0x20, "stage_load")
    e(0xA9, 1, 0x85, 5)
    A(0x4C, "main")
    L("the_end")
    e(0xA2, 5)
    L("end_delay")
    A(0x20, "menu_wait")
    e(0xCA)
    B(0xD0, "end_delay")
    e(0x78, 0xA9, 0)
    A(0x8D, 0x4015)
    A(0x8D, 0x4010)
    A(0x8D, 0x2000)
    A(0x8D, 0x2001)
    e(0x85, 8, 0x85, 12, 0x85, 5)
    reg(0)
    e(0xA9, 4)
    A(0x8D, 0x8001)
    e(0xA9, 2, 0x85, 11)
    A(0x20, "draw_menu")
    A(0x20, "controller")
    A(0x4C, "menu_loop")
    L("group_next")
    e(0x78, 0xA9, 0)
    A(0x8D, 0x4015)
    e(0xE6, 4, 0xA5, 4, 0xC9, g_total)
    B(0x90, "group_valid")
    e(0xA9, 0, 0x85, 4)
    L("group_valid")
    e(0xA6, 4)
    A(0xBD, "group_reg0")
    A(0x8D, 0x6000)
    A(0xBD, "group_reg1")
    A(0x8D, 0x6001)
    e(0xA9, 0, 0x85, 2, 0x85, 3)
    A(0x20, "audio_start")
    e(0x58, 0x60)
    L("audio_seek")
    e(0xA5, 4)
    B(0xF0, "audio_start")
    e(0xA6, 4)
    A(0xBD, "seek_dac")
    A(0x8D, 0x4011)
    e(0xA9, 0, 0x85, 7, 0xA9, 0x8A)
    A(0x8D, 0x4010)
    reg(6)
    e(0xA9, 60)
    A(0x8D, 0x8001)
    e(0xA9, 2)
    A(0x8D, 0x4012)
    e(0xA9, 247)
    A(0x8D, 0x4013)
    e(0xA9, 0x10)
    A(0x8D, 0x4015)
    e(0x60)
    L("audio_start")
    e(0xA9, 0, 0x85, 7, 0xA9, 0x40)
    A(0x8D, 0x4011)
    e(0xA9, 0x8A)
    A(0x8D, 0x4010)
    A(0x20, "audio_load")
    e(0x60)
    L("audio_load")
    reg(6)
    e(0xA5, 7, 0x4A, 0x18, 0x69, 60)
    A(0x8D, 0x8001)
    e(0xA5, 7, 0x29, 1)
    B(0xF0, "sample_even")
    e(0xA9, 64)
    B(0xD0, "sample_addr")
    L("sample_even")
    e(0xA9, 0)
    L("sample_addr")
    A(0x8D, 0x4012)
    e(0xA9, 255)
    A(0x8D, 0x4013)
    e(0xA9, 0x10)
    A(0x8D, 0x4015)
    e(0x60)
    L("irq")
    e(0x48, 0xE6, 7, 0xA5, 7, 0xC9, 5)
    B(0xB0, "irq_stop")
    A(0x20, "audio_load")
    e(0x68, 0x40)
    L("irq_stop")
    e(0xA9, 0)
    A(0x8D, 0x4015)
    e(0x68, 0x40)
    L("stage_load")
    e(0x78)
    reg(7)
    e(0xA5, 3, 0x4A, 0x4A)
    A(0x8D, 0x8001)
    e(0x58)
    e(0xA9, 0, 0x85, 0, 0xA5, 3, 0x29, 3, 0x0A, 0x0A, 0x0A, 0x18, 0x65, 2, 0x69, 0xA0, 0x85, 1, 0xA0, 0)
    L("copy_stage")
    e(0xB1, 0)
    A(0x99, 0x0300)
    e(0xC8, 0xC0, 240)
    B(0xD0, "copy_stage")
    e(0x60)
    L("nmi")
    e(0x48, 0x8A, 0x48, 0x98, 0x48, 0xA5, 9, 0x48, 0xA5, 5)
    B(0xF0, "nmi_done")
    A(0x20, "upload")
    L("nmi_done")
    e(0x68, 0x85, 9)
    A(0x8D, 0x8000)
    e(0x68, 0xA8, 0x68, 0xAA, 0x68, 0x40)

    def copy_stage_bytes(start, end):
        for j in range(start, end):
            A(0xAD, 0x300 + j)
            A(0x8D, 0x2007)

    def ntbase(label):
        e(0xA5, 6)
        B(0xF0, label + "one")
        e(0xA9, 0x20)
        B(0xD0, label + "done")
        L(label + "one")
        e(0xA9, 0x24)
        L(label + "done")
        e(0x85, 10)

    def tile_rows(first, count, offset):
        for r in range(first, first + count):
            target = (8 + r) * 32 + 8
            e(0xA5, 10, 0x18, 0x69, target >> 8)
            A(0x8D, 0x2006)
            e(0xA9, target & 255)
            A(0x8D, 0x2006)
            copy_stage_bytes(offset, offset + 16)
            offset += 16

    L("upload")
    A(0x2C, 0x2002)
    e(0xA5, 2, 0xC9, 4)
    B(0xD0, "chr_stage")
    A(0x4C, "stage4")
    L("chr_stage")
    e(0xA6, 2)
    A(0xBD, "dst_hi")
    A(0x8D, 0x2006)
    A(0xBD, "dst_lo")
    A(0x8D, 0x2006)
    copy_stage_bytes(0, 176)
    e(0xA5, 2, 0xC9, 3)
    B(0xF0, "stage3")
    A(0x4C, "nonlast")
    L("stage3")
    ntbase("nt3")
    tile_rows(0, 4, 176)
    e(0xE6, 2)
    A(0x4C, "finish_upload")
    L("nonlast")
    copy_stage_bytes(176, 240)
    e(0xE6, 2)
    A(0x4C, "finish_upload")
    L("stage4")
    ntbase("nt4")
    tile_rows(4, 8, 0)
    e(0xA5, 10, 0x18, 0x69, 3)
    A(0x8D, 0x2006)
    e(0xA9, 0xC0)
    A(0x8D, 0x2006)
    copy_stage_bytes(128, 192)
    addr(0x3F00)
    copy_stage_bytes(192, 208)
    e(0xA5, 6, 0x49, 2, 0x85, 6)
    reg(0)
    e(0xA5, 6)
    A(0x8D, 0x8001)
    reg(1)
    e(0xA5, 6, 0x49, 2)
    A(0x8D, 0x8001)
    e(0xA5, 8)
    B(0xF0, "ctrl_inactive")
    e(0xA5, 6, 0x4A, 0x09, 0x80, 0x85, 8)
    L("ctrl_inactive")
    e(0xA9, 0, 0x85, 2, 0xE6, 3)
    L("finish_upload")
    e(0xA9, 0, 0x85, 5)
    A(0x8D, 0x2005)
    A(0x8D, 0x2005)
    e(0xA5, 8)
    A(0x8D, 0x2000)
    e(0x60)

    L("dst_hi")
    e(*[(0x800 + j * 240) >> 8 for j in range(5)])
    L("dst_lo")
    e(*[(0x800 + j * 240) & 255 for j in range(5)])
    L("group_counts")
    e(*[b - a for a, b in zip(starts, ends)])
    L("group_reg0")
    e(*[((i & 1) << 2) | (i & 0x30) for i in range(64)])
    L("group_reg1")
    e(*[((i & 2) << 3) | (i & 0x0C) for i in range(64)])
    nametable = bytearray([120] * 960 + [0] * 64)
    for i in range(4):
        L(f"map{i}")
        a.b.extend(nametable[i * 256:(i + 1) * 256])
    L("seek_dac")
    a.b.extend(dacs)

    rows = [(12, 13, "START"), (12, 13, "PLAY AGAIN?")]
    curs = [0x2000 + 12 * 32 + 11, 0x2000 + 12 * 32 + 11]
    addrvals = [0x2000 + r * 32 + c for r, c, _ in rows]
    L("row_hi")
    e(*[v >> 8 for v in addrvals])
    L("row_lo")
    e(*[v & 255 for v in addrvals])
    L("cursor_hi")
    e(*[v >> 8 for v in curs])
    L("cursor_lo")
    e(*[v & 255 for v in curs])
    L("text_lo")
    lo = len(a.b)
    e(*([0] * len(rows)))
    L("text_hi")
    hi = len(a.b)
    e(*([0] * len(rows)))
    for i, (_, _, t) in enumerate(rows):
        ptr = 0xE000 + len(a.b)
        a.b[lo + i] = ptr & 255
        a.b[hi + i] = ptr >> 8
        e(*[ord(c) - 32 for c in t], 255)

    font = font_path.read_bytes()
    if len(font) != 1536:
        raise ValueError("font.bin must be exactly 1536 bytes.")
    for i in range(6):
        L("font" + str(i))
        a.b.extend(font[i * 256:(i + 1) * 256])

    a.finish()
    assert len(a.b) < 8186
    a.b.extend(b"\xff" * (0x1FFA - len(a.b)))
    for name in ["nmi", "reset", "irq"]:
        a.b.extend(a.labels[name].to_bytes(2, "little"))

    header = bytes([0x4E, 0x45, 0x53, 0x1A, 0, 0, 0xC1, 0x08, 0x01, 0x08, 0, 12, 0, 0, 0, 0])
    with open(out_rom, "wb") as out:
        out.write(header)
        for g in range(64):
            group = bytearray(b"\xff" * (512 * 1024))
            if g < g_total:
                v = video[starts[g] * 2048:ends[g] * 2048]
                group[:len(v)] = v
                for j in range(5):
                    z = (60 + j // 2) * 8192 + (j % 2) * 4096
                    start = (g * 5 + j) * 4081
                    group[z:z + 4081] = audio[start:start + 4081]
            group[63 * 8192:] = a.b
            out.write(group)
    log_fn(f"ROM built: {out_rom} ({n} frames, {g_total} groups).")


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("NES Video Converter (Mapper 268)")
        self.geometry("820x560")
        self.current_proc = None
        self.cancelled = False
        self.preview_img = None

        base = Path(__file__).resolve().parent
        default_font = resource_path("font.bin")
        if not default_font.is_file():
            default_font = base / "font.bin"

        cfg = self._load_config()
        self.video_var = tk.StringVar()
        self.out_nes_var = tk.StringVar(value=str(base / "output.nes"))
        self.font_var = tk.StringVar(value=str(default_font))
        self.temp_var = tk.StringVar(value=str(base / "_nes_temp"))
        self.mesen_var = tk.StringVar(value=cfg.get("mesen_exe", ""))
        self.keep_temp_var = tk.BooleanVar(value=False)
        self.preview_sec_var = tk.DoubleVar(value=1.0)

        self._build_ui()

    def _load_config(self) -> dict:
        p = config_path()
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_config(self) -> None:
        try:
            config_path().write_text(json.dumps({"mesen_exe": self.mesen_var.get()}, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)

        top = ttk.Frame(root)
        top.pack(fill="x")

        self._row(top, 0, "Input video:", self.video_var, self._pick_video)
        self._row(top, 1, "Output ROM (.nes):", self.out_nes_var, self._pick_output)
        self._row(top, 2, "font.bin (1536 B):", self.font_var, self._pick_font)
        self._row(top, 3, "Temp folder:", self.temp_var, self._pick_temp)
        self._row(top, 4, "Mesen 2 (.exe):", self.mesen_var, self._pick_mesen)

        opts = ttk.Frame(root)
        opts.pack(fill="x", pady=(6, 8))
        ttk.Checkbutton(opts, text="Keep temp files", variable=self.keep_temp_var).pack(side="left")
        ttk.Button(opts, text="Build font.bin from .h", command=self._make_font).pack(side="left", padx=10)
        self.mesen_btn = ttk.Button(opts, text="Open in Mesen 2", command=self._open_mesen, state="disabled")
        self.mesen_btn.pack(side="right")

        body = ttk.PanedWindow(root, orient="horizontal")
        body.pack(fill="both", expand=True)

        left = ttk.Labelframe(body, text="Preview (128x96)", padding=8)
        self.preview_label = tk.Label(left, text="No preview", bg="#141414", fg="#cccccc", width=34, height=12)
        self.preview_label.pack(fill="both", expand=True)
        prev_ctrl = ttk.Frame(left)
        prev_ctrl.pack(fill="x", pady=(6, 0))
        ttk.Label(prev_ctrl, text="Sec:").pack(side="left")
        ttk.Spinbox(prev_ctrl, from_=0.0, to=9999.0, increment=1.0, textvariable=self.preview_sec_var, width=7).pack(side="left", padx=4)
        ttk.Button(prev_ctrl, text="Refresh", command=self._update_preview).pack(side="right")
        body.add(left, weight=1)

        right = ttk.Labelframe(body, text="Process log", padding=6)
        self.log_text = tk.Text(right, state="disabled", wrap="word", height=14)
        self.log_text.pack(fill="both", expand=True)
        body.add(right, weight=2)

        actions = ttk.Frame(root)
        actions.pack(fill="x", pady=(8, 0))
        self.start_btn = ttk.Button(actions, text="Convert to NES", command=self.start)
        self.start_btn.pack(side="left")
        self.cancel_btn = ttk.Button(actions, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=8)
        self.progress = ttk.Progressbar(actions, mode="indeterminate")
        self.progress.pack(side="left", fill="x", expand=True, padx=(8, 0))

    def _row(self, parent, row, label, var, cmd):
        ttk.Label(parent, text=label, width=18).grid(row=row, column=0, sticky="w", pady=3)
        ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew", pady=3, padx=4)
        ttk.Button(parent, text="Browse...", command=cmd).grid(row=row, column=2, pady=3)
        parent.columnconfigure(1, weight=1)

    def _pick_video(self):
        p = filedialog.askopenfilename(filetypes=[("Video", "*.mp4 *.webm *.mkv *.avi *.mov"), ("All", "*.*")])
        if p:
            self.video_var.set(p)
            self._update_preview()

    def _pick_output(self):
        p = filedialog.asksaveasfilename(defaultextension=".nes", filetypes=[("NES ROM", "*.nes")])
        if p:
            self.out_nes_var.set(p)

    def _pick_font(self):
        p = filedialog.askopenfilename(filetypes=[("BIN", "*.bin"), ("All", "*.*")])
        if p:
            self.font_var.set(p)

    def _pick_temp(self):
        p = filedialog.askdirectory()
        if p:
            self.temp_var.set(p)

    def _pick_mesen(self):
        p = filedialog.askopenfilename(filetypes=[("Executable", "*.exe"), ("All", "*.*")])
        if p:
            self.mesen_var.set(p)
            self._save_config()

    def _make_font(self):
        h = filedialog.askopenfilename(filetypes=[("C Header", "*.h"), ("All", "*.*")])
        if not h:
            return
        try:
            out = Path(self.font_var.get())
            extract_font_bin_from_header(Path(h), out)
            self.log(f"Font generated: {out}")
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def _update_preview(self):
        video = Path(self.video_var.get())
        if not video.is_file():
            return
        try:
            ffmpeg = find_ffmpeg()
            tmp_png = Path(self.temp_var.get()) / "preview.png"
            tmp_png.parent.mkdir(parents=True, exist_ok=True)
            sec = max(0.0, float(self.preview_sec_var.get()))
            subprocess.run(
                [ffmpeg, "-y", "-ss", str(sec), "-i", str(video), "-frames:v", "1", "-vf", "scale=256:192:flags=neighbor", str(tmp_png)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            self.preview_img = tk.PhotoImage(file=str(tmp_png))
            self.preview_label.configure(image=self.preview_img, text="", width=256, height=192)
        except Exception as exc:
            self.log(f"Preview failed: {exc}")

    def _open_mesen(self):
        mesen = Path(self.mesen_var.get())
        rom = Path(self.out_nes_var.get())
        if not mesen.is_file():
            messagebox.showwarning("Mesen 2", "Select Mesen 2 executable first.")
            return
        if not rom.is_file():
            messagebox.showwarning("Missing ROM", "Build the .nes ROM first.")
            return
        subprocess.Popen([str(mesen), str(rom)])

    def log(self, msg: str) -> None:
        self.after(0, self._log_ui, msg)

    def _log_ui(self, msg: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _run_cmd(self, cmd: list[str]) -> None:
        self.log("$ " + " ".join(cmd))
        self.current_proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        assert self.current_proc.stdout is not None
        for line in self.current_proc.stdout:
            if self.cancelled:
                break
            self.log(line.rstrip())
        rc = self.current_proc.wait()
        self.current_proc = None
        if self.cancelled:
            raise RuntimeError("Cancelled by user.")
        if rc != 0:
            raise RuntimeError(f"Command failed with exit code {rc}.")

    def start(self):
        video = Path(self.video_var.get())
        font = Path(self.font_var.get())
        out_nes = Path(self.out_nes_var.get())
        temp = Path(self.temp_var.get())

        if not video.is_file():
            messagebox.showwarning("Missing video", "Select a valid video file.")
            return
        if not font.is_file() or font.stat().st_size != 1536:
            messagebox.showwarning("Invalid font", "font.bin must exist and be 1536 bytes.")
            return

        self._save_config()
        self.cancelled = False
        self.start_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.mesen_btn.configure(state="disabled")
        self.progress.start(12)
        threading.Thread(target=self._pipeline, args=(video, font, out_nes, temp), daemon=True).start()

    def cancel(self):
        self.cancelled = True
        if self.current_proc and self.current_proc.poll() is None:
            self.current_proc.terminate()

    def _pipeline(self, video: Path, font: Path, out_nes: Path, temp: Path):
        frames_rgb = temp / "frames.rgb"
        audio_raw = temp / "audio.raw"
        frames_bin = temp / "frames.bin"
        audio_bin = temp / "audio.bin"

        try:
            temp.mkdir(parents=True, exist_ok=True)
            out_nes.parent.mkdir(parents=True, exist_ok=True)
            ffmpeg = find_ffmpeg()

            self._run_cmd([
                ffmpeg, "-y", "-i", str(video),
                "-vf", "fps=12,scale=128:96:flags=lanczos",
                "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", str(frames_rgb),
            ])
            if self.cancelled:
                raise RuntimeError("Cancelled by user.")

            self._run_cmd([
                ffmpeg, "-y", "-i", str(video),
                "-vn", "-ac", "1", "-ar", "12604", "-f", "s16le", str(audio_raw),
            ])
            if self.cancelled:
                raise RuntimeError("Cancelled by user.")

            rgb_size = frames_rgb.stat().st_size
            n_frames = rgb_size // FRAME_BYTES
            if n_frames <= 0 or rgb_size % FRAME_BYTES != 0:
                raise RuntimeError(f"Invalid frames.rgb size: {rgb_size} bytes.")
            self.log(f"Detected frames: {n_frames}")

            encode_video_file(frames_rgb, frames_bin, self.log)
            if self.cancelled:
                raise RuntimeError("Cancelled by user.")

            encode_audio_file(audio_raw, audio_bin, n_frames, self.log)
            if self.cancelled:
                raise RuntimeError("Cancelled by user.")

            build_nes_rom(frames_bin, audio_bin, out_nes, font, self.log)
            self.after(0, lambda: self.mesen_btn.configure(state="normal"))
            self.after(0, lambda: messagebox.showinfo("Done", f"ROM saved to:\n{out_nes}"))
        except Exception as exc:
            self.log(f"ERROR: {exc}")
            self.after(0, lambda: messagebox.showerror("Error", str(exc)))
        finally:
            if not self.keep_temp_var.get() and temp.exists():
                shutil.rmtree(temp, ignore_errors=True)
            self.after(0, self._finish_ui)

    def _finish_ui(self):
        self.progress.stop()
        self.start_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    App().mainloop()