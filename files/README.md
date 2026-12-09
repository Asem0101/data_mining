# ECG Signal Compression with the Discrete Wavelet Transform

> "Wavelength" in the project brief is interpreted as **Wavelet** (DWT). A physical wavelength (λ = v/f) has no role in compressing a voltage-vs-time signal. Confirm this with your supervisor.

## Method (all in `compression.py`, NumPy only)
1. Remove the mean (DC) and pad the signal to a multiple of 2^level.
2. **DWT**: per level, `a[k] = Σ h[j]·x[2k+j]`, `d[k] = Σ g[j]·x[2k+j]`, with `g[j] = (-1)^j h[L-1-j]` (Haar, db2, db3, db4).
3. **Thresholding**: keep the whole approximation band plus the largest detail coefficients until the chosen percentage is reached.
4. **Quantization**: uniform, `q = round(c / scale)` with a chosen number of bits.
5. **Encoding**: bitmap of non-zero positions + their values, compressed with zlib, written as an `.ecgw` file with a 28-byte header.
6. **Decoding** rebuilds the signal from the `.ecgw` bytes only (inverse DWT).

## Metrics
`CR = original bytes / compressed bytes` (original = samples × chosen storage format, default 16-bit), `MSE`, `RMSE`,
`SNR = 10·log10(Σx²/Σe²)`, `PRD = 100·sqrt(Σe²/Σx²)`. SNR and PRD use the mean-removed signal so a DC offset cannot make them look better.

## Files
| File | Purpose |
|---|---|
| `compression.py` | DWT, thresholding, quantization, encoding, decoding, metrics |
| `signal_processing.py` | CSV loading, sampling-rate detection, signal statistics, R-peak detection |
| `app.py` | Flask routes: `/`, `/api/compress`, `/api/download/<id>/<bin|csv>` |
| `templates/index.html`, `static/style.css`, `static/script.js` | Dashboard (Plotly.js) |

## Install and run
```bash
pip install -r requirements.txt
python app.py          # open http://127.0.0.1:5000
```

## Input data
Use a **real** ECG CSV (one signal column, or a time column + signal column). Example from PhysioNet (MIT-BIH, record 208, 360 Hz), exported with SciPy (needs internet once):
```bash
python -c "from scipy.datasets import electrocardiogram as e; import numpy as np; x=e()[:20000]; np.savetxt('ecg.csv', np.c_[np.arange(len(x))/360, x], delimiter=',', header='time,mlii', comments='')"
```
Plotly.js is loaded from a CDN, so the first page load needs internet. Files up to 25 MB are accepted and the first 100,000 samples are processed.
