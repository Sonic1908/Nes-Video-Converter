import numpy as np, sys
from scipy.signal import butter, sosfiltfilt
from pathlib import Path

sr = 1789773 / 142
raw = np.fromfile(sys.argv[1], dtype='<i2').astype(np.float64) / 32768
raw = sosfiltfilt(butter(2, [100, 2800], btype='bandpass', fs=sr, output='sos'), raw)
peak = max(0.03, np.quantile(np.abs(raw), 0.995))
raw = np.tanh(raw / peak * 1.4) * 37 + 64

N = int(sys.argv[3])
starts = list(range(0, N, 144))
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
        bit = t >= d
        if bit:
            if d <= 125:
                d += 2
            data[i // 8] |= 1 << (i & 7)
        elif d >= 2:
            d -= 2
        if i == 1023 and g:
            seeklevel = d
    out.extend(data)
    levels.append(seeklevel)

Path(sys.argv[2]).write_bytes(out)
Path(sys.argv[2] + '.dac').write_bytes(bytes(levels))
print('audio groups', len(starts), 'bytes', len(out))