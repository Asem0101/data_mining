"""Reading and analysing the ECG CSV (no data is ever generated here)."""
import io
import numpy as np, pandas as pd
from scipy.signal import find_peaks

MAX_SAMPLES = 100_000


def load_csv(data, column=None, fs=None):
    """Return signal, fs, column names, chosen column. Detects an optional time column."""
    text = data.decode("utf-8", errors="ignore")
    df = pd.read_csv(io.StringIO(text), sep=None, engine="python", header=None)
    if any(df[c].dtype == object for c in df.columns):           # first row is a header
        df = pd.read_csv(io.StringIO(text), sep=None, engine="python")
    else:
        df.columns = [f"col{i}" for i in range(df.shape[1])]
    df = df.apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all").dropna()
    df.columns = [str(c) for c in df.columns]
    if len(df) < 256:
        raise ValueError("The CSV needs a numeric column with at least 256 samples.")
    chosen, fs_guess = df.columns[0], None
    if df.shape[1] > 1:
        d = np.diff(df.iloc[:, 0].to_numpy())
        if np.all(d > 0) and np.std(d) < 0.01 * np.mean(d):      # first column is time
            step = float(np.mean(d))
            fs_guess, chosen = (1 / step if step < 1 else 1000 / step), df.columns[1]
    chosen = column if column in df.columns else chosen
    return df[chosen].to_numpy(float)[:MAX_SAMPLES], fs or fs_guess or 360.0, list(df.columns), chosen


def analyze(x, fs):
    xc = x - np.mean(x)
    peaks, _ = find_peaks(xc, height=0.5 * xc.max(), distance=max(1, int(0.3 * fs)))
    hr = 60 / np.mean(np.diff(peaks) / fs) if len(peaks) > 1 else None
    return {"samples": len(x), "fs": round(fs, 3), "duration_s": round(len(x) / fs, 2),
            "min": float(x.min()), "max": float(x.max()), "mean": float(x.mean()), "std": float(x.std()),
            "r_peaks": int(len(peaks)), "heart_rate_bpm": None if hr is None else round(hr, 1)}
