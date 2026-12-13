"""
GUI-free bridge to FHWA TFHRC-ABML AutoFTIR (https://github.com/TFHRC-ABML/AutoFTIR).

Runs AutoFTIR's own automatic pipeline, the same steps its main page runs when a spectrum is imported:
ALS baseline (lambda 1e6, ratio 0.1, 150 iterations) -> normalization method B -> integration-based
carbonyl / sulfoxide indices -> Gaussian deconvolution -> SBS detection model -> rheology prediction model.

In the GUI, a person then reviews the automatic integration ranges and Gaussians and may revise them before
saving. This module returns the automatic first pass and flags results that typically need that review.
"""
from __future__ import annotations

import sqlite3
import warnings
from pathlib import Path

import numpy as np

from ._common import find_repo, stub_pyqt5_if_missing, import_from_repo, num, stats

AUTOFTIR_ROOT = find_repo("AutoFTIR", "scripts/Sub04_FTIR_Analysis_Functions.py")
stub_pyqt5_if_missing()
_f = import_from_repo(AUTOFTIR_ROOT, "scripts.Sub04_FTIR_Analysis_Functions", "autoftir")
_d = import_from_repo(AUTOFTIR_ROOT, "scripts.Sub07_Deconvolution_Analysis", "autoftir")
_rheo = import_from_repo(AUTOFTIR_ROOT, "scripts.Sub10_Rheology_Prediction", "autoftir")
_sbs = import_from_repo(AUTOFTIR_ROOT, "scripts.Sub12_SBSDetection", "autoftir")

# Carbonyl integration ranges saved after review in FHWA's example database (non-outliers):
# median 1668 to 1725 1/cm; 10th to 90th percentile of the limits about 1650 to 1743.
CARBONYL_REVIEW_WINDOW = (1650.0, 1760.0)
CARBONYL_TYPICAL_REVIEWED = (1668.0, 1725.0)


def _load_rheology_model():
    try:
        model, reason = _rheo.Load_Model_File(str(AUTOFTIR_ROOT / "data" / "FTIR_Rheology_Model.npz"))
        return model, reason
    except Exception as e:  # pragma: no cover
        return None, str(e)


def _gauss_area(G):
    G = np.asarray(G, dtype=float).reshape(-1, 3) if np.size(G) else np.zeros((0, 3))
    return float((G[:, 2] * np.sqrt(2 * np.pi) * np.abs(G[:, 1])).sum())


NORMALIZATION = {
    "A": ("Normalization_Method_A", "peak in 600 to 4000 1/cm scaled to 0.25"),
    "B": ("Normalization_Method_B", "peak in 1300 to 1600 1/cm scaled to 0.15 (AutoFTIR default)"),
    "C": ("Normalization_Method_C", "area 600 to 4000 1/cm scaled to 50"),
    "D": ("Normalization_Method_D", "area 600 to 1800 1/cm scaled to 25"),
}


def integration_with_ranges(d, carbonyl, sulfoxide, aliphatic):
    """Integration indices for user-chosen ranges, same arithmetic as AutoFTIR's review page
    (Sub06_FTIR_RevisePage): each limit snaps to the nearest measured wavenumber, baseline area by trapezoid,
    tangential area subtracts the straight line between the range end points."""
    o = np.argsort(d[:, 0])
    X, Y = d[o, 0], d[o, 1]
    areas = {}
    for name, (lo, hi) in (("C", carbonyl), ("S", sulfoxide), ("A", aliphatic)):
        lo, hi = sorted((float(lo), float(hi)))
        lo = X[np.argmin(np.abs(X - lo))]
        hi = X[np.argmin(np.abs(X - hi))]
        idx = np.where((X >= lo) & (X <= hi))[0]
        if len(idx) < 2:
            raise ValueError(f"Range {lo:.0f} to {hi:.0f} 1/cm contains too few data points.")
        base = np.trapz(Y[idx], X[idx])
        tang = base - abs(X[idx[0]] - X[idx[-1]]) * Y[idx[[0, -1]]].mean()
        areas[name] = (base, tang, [float(lo), float(hi)])
    C, S, A = areas["C"], areas["S"], areas["A"]
    return {"ICO_baseline": num(C[0] / A[0]), "ISO_baseline": num(S[0] / A[0]),
            "ICO_tangential": num(C[1] / A[1]), "ISO_tangential": num(S[1] / A[1]),
            "carbonyl_range_1_cm": num(C[2]), "sulfoxide_range_1_cm": num(S[2]),
            "aliphatic_range_1_cm": num(A[2])}


def analyze_file(file_path: str, predict_rheology: bool = True, detect_sbs: bool = True, plot_dir=None,
                 als_lambda: float = 1e6, als_ratio: float = 0.1, als_iterations: int = 150,
                 normalization: str = "B", carbonyl_range=None, sulfoxide_range=None,
                 aliphatic_range=None) -> dict:
    """Ranges are [min, max] in 1/cm. Any range left as None is found automatically by AutoFTIR."""
    p = Path(file_path).expanduser()
    normalization = (normalization or "B").upper()
    if normalization not in NORMALIZATION:
        raise ValueError("normalization must be one of A, B, C, D")
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        raw = _f.Read_FTIR_Data(str(p))
        d = _f.Baseline_Adjustment_ALS(raw.copy(), float(als_lambda), float(als_ratio), int(als_iterations))
        d, norm_coeff = getattr(_f, NORMALIZATION[normalization][0])(d)

        defaults = (float(als_lambda) == 1e6 and float(als_ratio) == 0.1 and int(als_iterations) == 150
                    and normalization == "B")
        out = {"file": str(p.resolve()), "n_points": int(len(raw)),
               "preprocessing": {"baseline": f"ALS (lambda {als_lambda:g}, ratio {als_ratio:g}, "
                                             f"{int(als_iterations)} iterations)",
                                 "normalization": f"Method {normalization}: {NORMALIZATION[normalization][1]}",
                                 "normalization_coeff": num(norm_coeff),
                                 "matches_autoftir_import_defaults": defaults}}
        flags = []

        # Integration-based indices (automatic ranges)
        try:
            I = _f.Calc_ICO_ISO_Indices(d)
            c_rng = [float(I["Carbonyl_XY"][0].min()), float(I["Carbonyl_XY"][0].max())]
            s_rng = [float(I["Sulfoxide_XY"][0].min()), float(I["Sulfoxide_XY"][0].max())]
            a_rng = [float(I["Aliphatic_XY"][0].min()), float(I["Aliphatic_XY"][0].max())]
            out["integration"] = {
                "ICO_baseline": num(I["ICO_Baseline"]), "ISO_baseline": num(I["ISO_Baseline"]),
                "ICO_tangential": num(I["ICO_Tangential"]), "ISO_tangential": num(I["ISO_Tangential"]),
                "carbonyl_range_1_cm": num(c_rng), "sulfoxide_range_1_cm": num(s_rng),
                "aliphatic_range_1_cm": num(a_rng),
            }
            out["integration"]["range_source"] = {"carbonyl": "automatic", "sulfoxide": "automatic",
                                                  "aliphatic": "automatic"}
            lo, hi = CARBONYL_REVIEW_WINDOW
            if carbonyl_range is None and (c_rng[0] < lo or c_rng[1] > hi):
                flags.append(f"Automatic carbonyl range {c_rng[0]:.0f} to {c_rng[1]:.0f} 1/cm extends beyond the "
                             f"usual {lo:.0f} to {hi:.0f}; the integration ICO likely needs review.")
                out["suggested_question"] = (
                    f"The automatic carbonyl range is {c_rng[0]:.0f} to {c_rng[1]:.0f} 1/cm, wider than usual. "
                    f"Keep it, or recompute with a range you choose? (The median range saved after review in "
                    f"FHWA's example data is {CARBONYL_TYPICAL_REVIEWED[0]:.0f} to "
                    f"{CARBONYL_TYPICAL_REVIEWED[1]:.0f}.)")
            auto_ranges = {"carbonyl": c_rng, "sulfoxide": s_rng, "aliphatic": a_rng}
        except Exception as e:
            out["integration"] = None
            auto_ranges = {}
            if not (carbonyl_range and sulfoxide_range and aliphatic_range):
                flags.append(f"Automatic integration ranges could not be found ({str(e)[:100]}); give the "
                             f"carbonyl, sulfoxide and aliphatic ranges to compute the integration indices.")
                out["suggested_question"] = ("AutoFTIR could not find the integration ranges automatically for "
                                             "this spectrum. Which carbonyl, sulfoxide and aliphatic ranges "
                                             "(1/cm) should I use?")

        # User-chosen ranges override the automatic ones (missing ones fall back to automatic).
        if carbonyl_range or sulfoxide_range or aliphatic_range:
            chosen = {"carbonyl": carbonyl_range or auto_ranges.get("carbonyl"),
                      "sulfoxide": sulfoxide_range or auto_ranges.get("sulfoxide"),
                      "aliphatic": aliphatic_range or auto_ranges.get("aliphatic")}
            if all(chosen.values()):
                user = integration_with_ranges(d, chosen["carbonyl"], chosen["sulfoxide"], chosen["aliphatic"])
                user["range_source"] = {"carbonyl": "user" if carbonyl_range else "automatic",
                                        "sulfoxide": "user" if sulfoxide_range else "automatic",
                                        "aliphatic": "user" if aliphatic_range else "automatic"}
                if out.get("integration"):
                    out["integration_automatic"] = out["integration"]
                out["integration"] = user
            else:
                flags.append("Some integration ranges are missing; give all three ranges.")

        # Gaussian deconvolution
        try:
            dc = _d.Run_Deconvolution(d[:, 0], d[:, 1])
            out["deconvolution"] = {
                "ICO": num(dc["ICO"]), "ISO": num(dc["ISO"]),
                "n_gaussians": int(len(dc["Gaussian_List"])),
                "carbonyl_area": num(_gauss_area(dc["Carbonyl_Gaussians"])),
                "sulfoxide_area": num(_gauss_area(dc["Sulfoxide_Gaussians"])),
                "aliphatic_area": num(_gauss_area(dc["Aliphatic_Gaussians"])),
            }
            gl = dc["Gaussian_List"]
        except Exception as e:
            out["deconvolution"] = None
            gl = None
            flags.append(f"Deconvolution failed: {str(e)[:120]}")

        if detect_sbs and gl is not None:
            try:
                s = _sbs.Predict_SBS_Probability(gl)
                out["sbs_detection"] = {"probability_modified": num(s["Probability"]),
                                        "warnings": s.get("Warnings", []), "model_version": s.get("ModelVersion")}
            except Exception as e:
                out["sbs_detection"] = {"error": str(e)[:160]}

        if predict_rheology:
            model, reason = _load_rheology_model()
            if model is None:
                out["rheology_prediction"] = {"error": reason}
            else:
                r = model.Predict(raw[:, 0], raw[:, 1])
                out["rheology_prediction"] = {
                    k: {"value": num(v[0]), "network_std": num(v[1])} for k, v in r["Values"].items()}
                out["rheology_prediction"]["in_training_domain"] = bool(r["InDomain"])
                out["rheology_prediction"]["model_version"] = r.get("ModelVersion")
                out["rheology_prediction"]["scope_note"] = (
                    "Preliminary, for information only (AutoFTIR's own note). HTPG is for unaged and RTFO binders; "
                    "CTOD and LTPG are for PAV20 binders. Other aging levels are outside the trained scope.")
                if not r["InDomain"]:
                    flags.append("Spectrum is outside the rheology model's training domain.")

    out["review_flags"] = flags
    out["status"] = "needs_review" if flags else "automatic_pass_ok"
    out["engine"] = "FHWA TFHRC-ABML AutoFTIR (GPL-3.0), automatic pipeline"
    if plot_dir and out.get("deconvolution"):
        out["chart_png"] = _plot(d, gl, out, Path(plot_dir) / f"{p.stem}_FTIR.png", p.stem)
    return out


def _plot(d, gl, out, png, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.5, 4.4), dpi=130)
    m = (d[:, 0] >= 600) & (d[:, 0] <= 1900)
    ax.plot(d[m, 0], d[m, 1], color="#334155", lw=1.4, label="Pre-processed spectrum")
    if out.get("integration"):
        for key, col, lab in [("carbonyl_range_1_cm", "#d1495b", "Carbonyl"),
                              ("sulfoxide_range_1_cm", "#2a9d8f", "Sulfoxide"),
                              ("aliphatic_range_1_cm", "#1f6feb", "Aliphatic")]:
            lo, hi = out["integration"][key]
            ax.axvspan(lo, hi, color=col, alpha=0.13, label=f"{lab} range (auto)")
    ax.invert_xaxis()
    ax.set_xlabel("Wavenumber (1/cm)")
    ax.set_ylabel("Normalized absorbance")
    t = f"{title}   ICO(deconv) {out['deconvolution']['ICO']:.4f}   ISO(deconv) {out['deconvolution']['ISO']:.4f}"
    ax.set_title(t, fontsize=9)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=7.5, loc="upper left")
    fig.text(0.99, 0.01, "Analysis engine: FHWA TFHRC-ABML AutoFTIR", ha="right", fontsize=6.5, color="#6b7280")
    fig.tight_layout()
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png)
    plt.close(fig)
    return str(png.resolve())


# ---------------------------------------------------------------------------
# AutoFTIR database (SQLite)
# ---------------------------------------------------------------------------
def db_query(db_path, bnumber=None, lab_aging=None, include_outliers=False):
    con = sqlite3.connect(Path(db_path).expanduser())
    cur = con.cursor()
    cols = ["id", "Bnumber", "Lab_Aging", "RepNumber", "FileName", "IsOutlier", "ICO_Baseline", "ISO_Baseline",
            "Deconv_ICO", "Deconv_ISO", "Carbonyl_Min_Wavenumber", "Carbonyl_Max_Wavenumber"]
    where, args = [], []
    if bnumber is not None:
        where.append("Bnumber = ?"); args.append(bnumber)
    if lab_aging:
        where.append("Lab_Aging LIKE ?"); args.append(f"%{lab_aging}%")
    if not include_outliers:
        where.append("(IsOutlier IS NULL OR IsOutlier = 0)")
    sql = f"SELECT {', '.join(cols)} FROM FTIR" + (" WHERE " + " AND ".join(where) if where else "")
    sql += " ORDER BY Bnumber, Lab_Aging, RepNumber"
    rows = [dict(zip(cols, [num(v) for v in r])) for r in cur.execute(sql, args).fetchall()]
    con.close()
    issues = []
    for r in rows:
        # AutoFTIR stores -1 when the deconvolution could not be completed.
        for k in ("Deconv_ICO", "Deconv_ISO"):
            if r[k] is not None and r[k] < 0:
                issues.append(f"Record {r['id']} (B{r['Bnumber']} {r['Lab_Aging']} rep {r['RepNumber']}): {k} = "
                              f"{r[k]} (deconvolution not completed); excluded from statistics.")
                r[k] = None
    groups = {}
    for r in rows:
        groups.setdefault((r["Bnumber"], r["Lab_Aging"]), []).append(r)
    summary = []
    for (b, aging), rs in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        summary.append({"Bnumber": b, "Lab_Aging": aging, "n_replicates": len(rs),
                        "Deconv_ICO": stats([r["Deconv_ICO"] for r in rs]),
                        "Deconv_ISO": stats([r["Deconv_ISO"] for r in rs]),
                        "ICO_Baseline": stats([r["ICO_Baseline"] for r in rs]),
                        "ISO_Baseline": stats([r["ISO_Baseline"] for r in rs])})
    return {"n_records": len(rows), "records": rows, "replicate_statistics": summary, "data_issues": issues}
