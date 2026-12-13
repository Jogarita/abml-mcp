"""
Thin, GUI-free bridge to FHWA TFHRC-ABML AutoHWTT.

This module does NOT reimplement any analysis. It loads AutoHWTT's own engine
(scripts/Alg03_HWTT_Analysis_Functions.py) and file readers
(scripts/Alg01_UtilityFunctions.py) from a local clone of
https://github.com/TFHRC-ABML/AutoHWTT and applies the same pre-processing the
AutoHWTT GUI applies before calling HWTT_Analysis().

Set AUTOHWTT_PATH (or ABML_REPOS) to locate your AutoHWTT clone.
"""
from __future__ import annotations

import os
import sys
import types
import sqlite3
import warnings
from pathlib import Path

import numpy as np

from ._common import find_repo, stub_pyqt5_if_missing, import_from_repo, num as _num

AUTOHWTT_ROOT = find_repo("AutoHWTT", "scripts/Alg03_HWTT_Analysis_Functions.py")
stub_pyqt5_if_missing()
_util = import_from_repo(AUTOHWTT_ROOT, "scripts.Alg01_UtilityFunctions", "autohwtt")
_alg = import_from_repo(AUTOHWTT_ROOT, "scripts.Alg03_HWTT_Analysis_Functions", "autohwtt")
Read_HWTT_Text_File = _util.Read_HWTT_Text_File
Read_HWTT_Excel_File = _util.Read_HWTT_Excel_File
Binary_to_Array = _util.Binary_to_Array
HWTT_Analysis = _alg.HWTT_Analysis

MODEL_NAMES = {
    "2PP": "Two-Part Power model (FHWA TFHRC-ABML)",
    "Yin": "Yin et al. (2014) three-step model",
    "Fnk": "Francken model",
    "6deg": "6th-degree polynomial",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def read_file(file_path: str):
    """Read raw HWTT data with AutoHWTT's own readers (.txt from the TFHRC device
    format, or .xlsx following AutoHWTT's Excel template)."""
    p = Path(file_path).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext == ".txt":
        passes, rut, temp, props = Read_HWTT_Text_File(str(p))
    elif ext in (".xlsx", ".xls"):
        passes, rut, temp, props = Read_HWTT_Excel_File(str(p))
        if isinstance(passes, Exception):
            raise ValueError(f"AutoHWTT could not read the Excel file: {passes}")
    else:
        raise ValueError("Unsupported file type. Use AutoHWTT .txt or .xlsx template formats.")
    if passes is None or len(passes) == 0:
        raise ValueError("No pass / rut depth data found in the file.")
    return np.asarray(passes), np.asarray(rut, dtype=float), np.asarray(temp, dtype=float), props


def prepare(passes, rut, min_pass=0, max_pass=20000, offset_first_point=True):
    """Same steps as AutoHWTT GUI02_MainPage before HWTT_Analysis():
    valid pass window, offset first rut depth to zero, drop NaN."""
    idx = np.where((passes >= min_pass) & (passes <= max_pass))[0]
    X = passes[idx].astype(np.int64)
    Y = rut[idx].astype(np.float64).copy()
    if offset_first_point and len(Y):
        Y = Y - Y[0]
    ok = np.where((~np.isnan(X)) & (~np.isnan(Y)))[0]
    return X[ok].copy(), Y[ok].copy()


def run_analysis(X, Y, guide_2pp=True):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return HWTT_Analysis(X, Y, 1 if guide_2pp else 0)


def summarize(res: dict) -> dict:
    """Pick the engineering outputs of each model (drops plotting arrays)."""
    out = {}
    p = res["2PP"]
    out["2PP"] = {
        "max_rut_depth_mm": _num(p["Maximum_Rutting_mm"]),
        "max_passes": _num(p["Maximum_Passes"]),
        "rut_at_10k_mm": _num(p["Rutting@10k_mm"]),
        "rut_at_20k_mm": _num(p["Rutting@20k_mm"]),
        "stripping_number": _num(p["Stripping_Number"]),
        "SIP": _num(p["SIP"]),
        "SIP_adjusted_12_5mm": _num(p["SIP_Adj"]),
        "stripping_rut_mm": _num(p["Stripping_Rutting_mm"]),
        "coefficients": {
            "a": _num(p["Rutting_PowerModel_Coeff"][0]),
            "b": _num(p["Rutting_PowerModel_Coeff"][1]),
            "alpha": _num(p["Rutting_PowerModel_Part2_Coeff"][0]),
            "beta": _num(p["Rutting_PowerModel_Part2_Coeff"][1]),
            "gamma": _num(p["Rutting_PowerModel_Part2_Coeff"][2]),
            "Phi": _num(p["Rutting_PowerModel_Part2_Coeff"][3]),
        },
    }
    y = res["Yin"]
    out["Yin"] = {
        "rut_at_10k_mm": _num(y["Rutting@10k_mm"]),
        "rut_at_20k_mm": _num(y["Rutting@20k_mm"]),
        "stripping_number": _num(y["Stripping_Number"]),
        "SIP": _num(y["SIP"]),
        "SIP_adjusted_12_5mm": _num(y["SIP_Adj"]),
        "LCSN": _num(y["LCSN"]),
        "LCST": _num(y["LCST"]),
        "delta_eps_at_10k": _num(y["DeltaEps@10k"]),
        "stripping_rut_mm": _num(y["Stripping_Rutting_mm"]),
    }
    f = res["Fnk"]
    out["Fnk"] = {
        "rut_at_10k_mm": _num(f["Rutting@10k_mm"]),
        "rut_at_20k_mm": _num(f["Rutting@20k_mm"]),
        "stripping_number": _num(f["Stripping_Number"]),
        "SIP": _num(f["SIP"]),
        "SIP_adjusted_12_5mm": _num(f["SIP_Adj"]),
        "stripping_rut_mm": _num(f["Stripping_Rutting_mm"]),
    }
    d = res["6deg"]
    out["6deg"] = {
        "rut_at_10k_mm": _num(d["Rutting@10k_mm"]),
        "rut_at_20k_mm": _num(d["Rutting@20k_mm"]),
        "stripping_number": _num(d["Stripping_Number"]),
        "stripping_rut_mm": _num(d["Stripping_Rutting_mm"]),
    }
    return out


def plot(X, Y, res, out_png: str, title: str = "", models=("2PP", "Yin")) -> str:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"2PP": "#1f6feb", "Yin": "#d1495b", "Fnk": "#2a9d8f", "6deg": "#8d6a9f"}
    fig, ax = plt.subplots(figsize=(7.5, 4.6), dpi=130)
    step = max(1, len(X) // 400)
    ax.plot(X[::step], Y[::step], "o", ms=2.2, color="#9aa4b2", label="Raw data", zorder=1)
    for m in models:
        r = res[m]
        ax.plot(r["Xmodel"], r["Ymodel"], lw=2, color=colors[m], label=MODEL_NAMES[m], zorder=3)
    ax.invert_yaxis()
    sip = res["2PP"]["SIP"]
    if sip is not None and np.isfinite(sip) and 0 < sip < X.max() * 1.05:
        ax.axvline(sip, ls="--", lw=1, color=colors["2PP"])
        ax.annotate(f"SIP (2PP) = {sip:,.0f}", (sip, ax.get_ylim()[0]), xytext=(4, 8),
                    textcoords="offset points", fontsize=8, color=colors["2PP"])
    ax.set_xlabel("Number of passes")
    ax.set_ylabel("Rut depth (mm)")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8, loc="lower left")
    if title:
        ax.set_title(title, fontsize=10)
    fig.text(0.99, 0.01, "Analysis engine: FHWA TFHRC-ABML AutoHWTT", ha="right", fontsize=6.5, color="#6b7280")
    fig.tight_layout()
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)
    return str(Path(out_png).resolve())


def analyze_file(file_path, min_pass=0, max_pass=20000, offset_first_point=True,
                 guide_2pp=True, plot_dir=None):
    passes, rut, temp, props = read_file(file_path)
    X, Y = prepare(passes, rut, min_pass, max_pass, offset_first_point)
    res = run_analysis(X, Y, guide_2pp)
    out = {
        "file": str(Path(file_path).resolve()),
        "test_info": {k: (str(v).strip() if v is not None else None) for k, v in props.items()},
        "data_points_used": int(len(X)),
        "avg_test_temperature_C": _num(np.nanmean(temp)) if len(temp) and not np.all(np.isnan(temp)) else None,
        "settings": {"min_pass": min_pass, "max_pass": max_pass,
                     "offset_first_point": offset_first_point, "guide_2pp_with_SN": guide_2pp},
        "results": summarize(res),
        "engine": "FHWA TFHRC-ABML AutoHWTT (GPL-3.0), HWTT_Analysis()",
    }
    if plot_dir:
        name = Path(file_path).stem
        out["chart_png"] = plot(X, Y, res, str(Path(plot_dir) / f"{name}_HWTT.png"),
                                title=out["test_info"].get("Test_Name") or name)
    return out


# ---------------------------------------------------------------------------
# AutoHWTT database (SQLite) access
# ---------------------------------------------------------------------------
DB_SUMMARY_COLS = [
    "id", "Bnumber", "Lane_Num", "Lab_Aging", "RepNumber", "Wheel_Side", "Test_Condition",
    "Target_Test_Temperature", "IsOutlier", "TPP_Max_Rut_mm", "TPP_RuttingAt10k_mm",
    "TPP_RuttingAt20k_mm", "TPP_StrippingNumber", "TPP_SIP", "TPP_SIP_Adj",
    "Yin_Parameter_LCSN", "Yin_Parameter_LCST", "Yin_SIP",
]


def db_query(db_path, bnumber=None, lab_aging=None, include_outliers=False):
    con = sqlite3.connect(Path(db_path).expanduser())
    cur = con.cursor()
    where, args = [], []
    if bnumber is not None:
        where.append("Bnumber = ?"); args.append(bnumber)
    if lab_aging:
        where.append("Lab_Aging LIKE ?"); args.append(f"%{lab_aging}%")
    if not include_outliers:
        where.append("(IsOutlier IS NULL OR IsOutlier = 0)")
    sql = f"SELECT {', '.join(DB_SUMMARY_COLS)} FROM HWTT"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY Bnumber, Lab_Aging, RepNumber"
    rows = [dict(zip(DB_SUMMARY_COLS, [_num(v) for v in r])) for r in cur.execute(sql, args).fetchall()]
    con.close()
    return rows


def db_group_stats(rows, metrics=("TPP_RuttingAt20k_mm", "TPP_SIP", "Yin_Parameter_LCSN")):
    """Mean, std and COV per mixture (Bnumber) and aging level, across replicates."""
    groups = {}
    for r in rows:
        groups.setdefault((r["Bnumber"], r["Lab_Aging"]), []).append(r)
    out = []
    for (b, aging), rs in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        g = {"Bnumber": b, "Lab_Aging": aging, "n_replicates": len(rs)}
        for m in metrics:
            vals = np.array([r[m] for r in rs if r[m] is not None], dtype=float)
            if len(vals):
                mean = vals.mean()
                std = vals.std(ddof=1) if len(vals) > 1 else 0.0
                g[m] = {"mean": _num(mean), "std": _num(std),
                        "cov_pct": _num(100 * std / mean) if mean else None}
        out.append(g)
    return out


def db_raw_record(db_path, record_id):
    con = sqlite3.connect(Path(db_path).expanduser())
    cur = con.cursor()
    cols = ["Data", "Data_shape", "Data_dtype", "Valid_Min_Pass", "Valid_Max_Pass",
            "Is2PPGuided", "IsOffset"]
    row = cur.execute(f"SELECT {', '.join(cols)} FROM HWTT WHERE id = ?", (record_id,)).fetchone()
    con.close()
    if row is None:
        raise KeyError(f"No record with id {record_id}")
    arr = Binary_to_Array(row[0], row[1], row[2])
    return {
        "passes": arr[0, :].astype(np.int64),
        "rut": arr[1, :].astype(np.float64),
        "min_pass": row[3], "max_pass": row[4],
        "guided": row[5], "offset": row[6],
    }
