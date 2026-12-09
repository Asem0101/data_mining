const $ = id => document.getElementById(id);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let last = null;

[["level", "levelV", v => v], ["keep", "keepV", v => v + " %"], ["bits", "bitsV", v => v]].forEach(([i, o, f]) =>
  $(i).addEventListener("input", e => $(o).textContent = f(e.target.value)));

/* file selection / drag & drop */
const pick = f => { if (f) { $("fname").textContent = f.name; $("run").disabled = false; $("status").textContent = "File ready"; } };
$("file").onchange = e => pick(e.target.files[0]);
["dragover", "dragenter"].forEach(t => $("drop").addEventListener(t, e => { e.preventDefault(); $("drop").classList.add("over"); }));
["dragleave", "drop"].forEach(t => $("drop").addEventListener(t, e => { e.preventDefault(); $("drop").classList.remove("over"); }));
$("drop").addEventListener("drop", e => { $("file").files = e.dataTransfer.files; pick(e.dataTransfer.files[0]); });

$("run").onclick = async () => {
  const fd = new FormData();
  fd.append("file", $("file").files[0]);
  [["wavelet", "wavelet"], ["level", "level"], ["keep", "keep"], ["bits", "bits"], ["sbits", "storage_bits"], ["fs", "fs"], ["column", "column"]]
    .forEach(([i, k]) => fd.append(k, $(i).value));
  $("run").disabled = true; $("err").hidden = true; $("status").textContent = "Compressing…";
  try {
    const r = await fetch("/api/compress", { method: "POST", body: fd }), d = await r.json();
    if (!r.ok) throw new Error(d.error);
    last = d; render(d);
  } catch (e) { $("err").textContent = e.message; $("err").hidden = false; $("status").textContent = "Error"; }
  $("run").disabled = false;
};

const num = (v, p = 2) => v === null ? "∞" : Number(v).toFixed(p);

function render(d) {
  const m = d.metrics;
  $("status").textContent = `Done · ${d.settings.wavelet}, level ${d.settings.level}`; $("status").classList.add("ok");
  $("kpis").innerHTML = [["Compression ratio", num(m.CR) + " : 1", "main"], ["PRD", num(m.PRD) + " %"], ["SNR", num(m.SNR) + " dB"],
    ["MSE", m.MSE.toExponential(2)], ["RMSE", num(m.RMSE, 4)], ["Coefficients kept", `${d.info.retained} / ${d.info.total}`]]
    .map(([k, v, c]) => `<div class="kpi ${c || ""}"><small>${k}</small><b>${v}</b></div>`).join("");
  $("dl").hidden = false;
  $("dlBin").href = `/api/download/${d.id}/bin`; $("dlCsv").href = `/api/download/${d.id}/csv`;
  $("sizes").textContent = `Original ${m.original_bytes.toLocaleString()} bytes → compressed ${m.compressed_bytes.toLocaleString()} bytes. The reconstruction was decoded from the compressed file itself.`;
  $("ana").hidden = false;
  const a = d.analysis, rows = [["Samples", a.samples], ["Sampling rate", a.fs + " Hz"], ["Duration", a.duration_s + " s"],
    ["Min", a.min.toFixed(3)], ["Max", a.max.toFixed(3)], ["Mean", a.mean.toFixed(3)], ["Std", a.std.toFixed(3)],
    ["R-peaks found", a.r_peaks], ["Heart rate (est.)", a.heart_rate_bpm ? a.heart_rate_bpm + " bpm" : "n/a"]];
  $("stats").innerHTML = rows.map(([k, v]) => `<div><span>${k}</span><b>${v}</b></div>`).join("");
  $("column").innerHTML = d.columns.map(c => `<option ${c === d.column ? "selected" : ""}>${c}</option>`).join("");
  if (!$("fs").value) $("fs").placeholder = d.fs;
  draw(d);
}

function draw(d) {
  if (typeof Plotly === "undefined") throw new Error("Plotly did not load. Run the download command from the README (static/plotly.min.js) or check your internet connection.");
  const t = d.original.map((_, i) => i / d.fs), K = css("--text"), A = css("--accent"), R = css("--accent2"), L = css("--line"), M = css("--muted");
  const base = (y, extra = {}) => ({ margin: { l: 48, r: 12, t: 6, b: 38 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { color: M, size: 11 }, xaxis: { title: "Time (s)", gridcolor: L }, yaxis: { title: y, gridcolor: L }, legend: { orientation: "h", y: 1.12 }, ...extra });
  const cfg = { responsive: true, displaylogo: false };
  const tr = (y, name, color, dash) => ({ x: t, y, name, type: "scattergl", mode: "lines", line: { color, width: 1.2, dash } });
  Plotly.newPlot("p1", [tr(d.original, "Original", K)], base("Amplitude"), cfg);
  Plotly.newPlot("p2", [tr(d.reconstructed, "Reconstructed", A)], base("Amplitude"), cfg);
  Plotly.newPlot("p3", [tr(d.original, "Original", K), tr(d.reconstructed, "Reconstructed", R, "dash")],
    base("Amplitude", { xaxis: { title: "Time (s)", gridcolor: L, rangeslider: { visible: true, thickness: .08 } } }), cfg);
  Plotly.newPlot("p4", [tr(d.error, "Error", M)], base("Error"), cfg);
  const edges = d.band_sizes.reduce((a, s) => (a.push((a.at(-1) || 0) + s), a), []);
  const lines = edges.slice(0, -1).map(x => ({ type: "line", x0: x, x1: x, yref: "paper", y0: 0, y1: 1, line: { color: L, width: 1, dash: "dot" } }));
  const notes = d.band_names.map((n, i) => ({ x: (edges[i] - d.band_sizes[i] / 2), y: 1, yref: "paper", text: n, showarrow: false, font: { size: 9, color: M } }));
  const cl = (y, color) => [{ y, type: "scattergl", mode: "lines", line: { color, width: 1 }, showlegend: false }];
  const cb = (title) => base("Coefficient value", { xaxis: { title, gridcolor: L }, shapes: lines, annotations: notes, showlegend: false });
  Plotly.newPlot("p5", cl(d.coef_before, M), cb("Coefficient index (low → high frequency)"), cfg);
  Plotly.newPlot("p6", cl(d.coef_after, A), cb("Coefficient index (low → high frequency)"), cfg);
}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => last && draw(last));
