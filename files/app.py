"""Flask server:  python app.py  ->  http://127.0.0.1:5000"""
import io, uuid
import numpy as np
from flask import Flask, jsonify, render_template, request, send_file
import ecg_compression as comp
import signal_processing as sp

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
_store = {}                                   # id -> (compressed bytes, reconstructed CSV text)


@app.route("/")
def index():
    return render_template("index.html", wavelets=comp.NAMES)


@app.route("/api/compress", methods=["POST"])
def api_compress():
    f = request.files.get("file")
    if not f:
        return jsonify(error="Please upload an ECG CSV file."), 400
    try:
        name = request.form.get("wavelet", "db4")
        level = int(request.form.get("level", 6))
        keep = float(request.form.get("keep", 10))
        bits = int(request.form.get("bits", 8))
        sbits = int(request.form.get("storage_bits", 16))
        fs = float(request.form["fs"]) if request.form.get("fs") else None
        assert name in comp.NAMES and 2 <= bits <= 16 and 0.5 <= keep <= 100 and sbits in (16, 32, 64)
        x, fs, cols, col = sp.load_csv(f.read(), request.form.get("column"), fs)
        level = max(1, min(level, comp.max_level(len(x), name)))
        blob, info, c_before, c_after = comp.compress(x, name, level, keep, bits, fs)
        xr, _ = comp.decompress(blob)                         # rebuilt from the compressed bytes only
    except (ValueError, AssertionError, KeyError) as e:
        return jsonify(error=f"Invalid input: {e}"), 400
    m = comp.metrics(x, xr, len(x) * sbits // 8, len(blob))
    rid = uuid.uuid4().hex[:12]
    if len(_store) > 20:
        _store.pop(next(iter(_store)))
    _store[rid] = (blob, "time_s,original,reconstructed\n" + "\n".join(
        f"{i / fs:.5f},{a:.6g},{b:.6g}" for i, (a, b) in enumerate(zip(x, xr))))
    r = lambda a: np.round(a, 5).tolist()
    na = len(c_before) >> info["level"]
    sizes = [na] + [na << i for i in range(info["level"])]            # cA_L, cD_L, ..., cD_1
    names = [f"cA{info['level']}"] + [f"cD{info['level'] - i}" for i in range(info["level"])]
    return jsonify(id=rid, column=col, columns=cols, analysis=sp.analyze(x, fs), metrics=m, info=info,
                   settings=dict(wavelet=name, level=info["level"], keep=keep, bits=bits, storage_bits=sbits),
                   coef_before=r(c_before), coef_after=r(c_after), band_sizes=sizes, band_names=names,
                   original=r(x), reconstructed=r(xr), error=r(x - xr), fs=fs)


@app.route("/api/download/<rid>/<kind>")
def download(rid, kind):
    if rid not in _store:
        return jsonify(error="Result expired, run the compression again."), 404
    blob, csv = _store[rid]
    if kind == "csv":
        return send_file(io.BytesIO(csv.encode()), "text/csv", as_attachment=True, download_name="reconstructed_ecg.csv")
    return send_file(io.BytesIO(blob), "application/octet-stream", as_attachment=True, download_name="ecg_compressed.ecgw")


if __name__ == "__main__":
    app.run(debug=False, port=5000)
