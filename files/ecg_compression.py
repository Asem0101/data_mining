"""Wavelet (DWT) ECG compression written from scratch with NumPy.
Pipeline: remove mean -> DWT -> keep largest coefficients -> quantize -> bitmap + zlib.
"""
import struct, zlib
import numpy as np

# Orthonormal low-pass analysis filters (Daubechies family).
FILTERS = {
    "haar": [0.7071067811865476, 0.7071067811865476],
    "db2": [0.4829629131445341, 0.8365163037378079, 0.2241438680420134, -0.1294095225512604],
    "db3": [0.3326705529500825, 0.8068915093110924, 0.4598775021184914,
            -0.1350110200102546, -0.0854412738820267, 0.0352262918857095],
    "db4": [0.2303778133088964, 0.7148465705529154, 0.6308807679398587, -0.0279837694168599,
            -0.1870348117190931, 0.0308413818355607, 0.0328830116668852, -0.0105974017850690],
}
NAMES = list(FILTERS)
HEADER = "<4sBBBBIIfff"            # magic, wavelet id, level, bits, pad, n, M, scale, mean, fs


def _filters(name):
    h = np.array(FILTERS[name])
    g = h[::-1] * (-1.0) ** np.arange(len(h))          # g[j] = (-1)^j h[L-1-j]
    return h, g


def max_level(n, name):
    L, lvl = len(FILTERS[name]), 0
    while lvl < 8 and n // 2 ** (lvl + 1) >= L:
        lvl += 1
    return max(1, lvl)


def dwt_step(x, h, g):
    """One analysis level (periodic): returns approximation, detail."""
    n, k = len(x), np.arange(len(x) // 2)
    a, d = np.zeros(len(k)), np.zeros(len(k))
    for j in range(len(h)):
        v = x[(2 * k + j) % n]
        a += h[j] * v
        d += g[j] * v
    return a, d


def idwt_step(a, d, h, g):
    """One synthesis level (transpose of the orthonormal analysis)."""
    n, k = 2 * len(a), np.arange(len(a))
    x = np.zeros(n)
    for j in range(len(h)):
        x[(2 * k + j) % n] += h[j] * a + g[j] * d
    return x


def wavedec(x, name, level):
    h, g = _filters(name)
    a = np.pad(x, (0, (-len(x)) % 2 ** level), mode="symmetric")
    details = []
    for _ in range(level):
        a, d = dwt_step(a, h, g)
        details.append(d)
    return np.concatenate([a] + details[::-1])           # [cA_L, cD_L, ..., cD_1]


def waverec(c, name, level):
    h, g = _filters(name)
    a, pos = c[:len(c) >> level], len(c) >> level
    for _ in range(level):
        d = c[pos:pos + len(a)]
        pos += len(a)
        a = idwt_step(a, d, h, g)
    return a


def compress(x, name, level, keep_pct, bits, fs=0.0):
    """Returns (compressed bytes, info dict, coefficients before, coefficients after)."""
    level = min(level, max_level(len(x), name))
    mean = float(np.mean(x))
    c = wavedec(x - mean, name, level)
    na = len(c) >> level                                  # approximation band is always kept
    kd = max(0, int(round(keep_pct / 100 * len(c))) - na)
    keep = np.ones(len(c), bool)
    keep[na:] = False
    if kd > 0:
        keep[na + np.argpartition(-np.abs(c[na:]), kd - 1)[:kd]] = True
    cm = np.where(keep, c, 0.0)
    qmax = 2 ** (bits - 1) - 1
    scale = float(np.max(np.abs(cm))) / qmax or 1.0
    q = np.clip(np.round(cm / scale), -qmax, qmax).astype(np.int16)
    nz = q != 0
    payload = zlib.compress(np.packbits(nz).tobytes() + q[nz].astype(np.int8 if bits <= 8 else np.int16).tobytes(), 9)
    blob = struct.pack(HEADER, b"ECGW", NAMES.index(name), level, bits, 0, len(x), len(c), scale, mean, fs) + payload
    return blob, {"level": level, "retained": int(nz.sum()), "total": len(c)}, c, q * scale


def decompress(blob):
    """Rebuild the signal using ONLY the compressed bytes."""
    size = struct.calcsize(HEADER)
    magic, wid, level, bits, _, n, m, scale, mean, fs = struct.unpack(HEADER, blob[:size])
    if magic != b"ECGW":
        raise ValueError("Not an ECGW file")
    raw = zlib.decompress(blob[size:])
    nb = (m + 7) // 8
    nz = np.unpackbits(np.frombuffer(raw[:nb], np.uint8))[:m].astype(bool)
    q = np.zeros(m)
    q[nz] = np.frombuffer(raw[nb:], np.int8 if bits <= 8 else np.int16)
    return waverec(q * scale, NAMES[wid], level)[:n] + mean, fs


def metrics(x, xr, original_bytes, compressed_bytes):
    """All metrics on the real signals. SNR/PRD use the mean-removed signal (no DC flattering)."""
    e, xc = x - xr, x - np.mean(x)
    se, sx = float(np.sum(e ** 2)), float(np.sum(xc ** 2))
    mse = se / len(x)
    return {"CR": original_bytes / compressed_bytes, "MSE": mse, "RMSE": mse ** .5,
            "SNR": 10 * np.log10(sx / se) if se > 0 else None, "PRD": 100 * (se / sx) ** .5 if sx > 0 else None,
            "original_bytes": int(original_bytes), "compressed_bytes": int(compressed_bytes)}
