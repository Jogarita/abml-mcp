"""
AutoFTIR checks against FHWA's example database (AutoFTIR/example/PTF5_DB.db, 356 spectra).

1. Stored indices are reproducible from the stored integration ranges and stored Gaussians.
2. Pre-processing (ALS baseline + normalization B) of the stored raw spectra, with the current code, against the
   stored pre-processed spectra.
3. Automatic first pass (current code) against the saved (reviewed) indices, on the records whose pre-processing
   reproduces exactly.

Usage: ABML_REPOS=<folder with AutoFTIR clone> python validate_ftir.py <path>/PTF5_DB.db
"""
import sys
import sqlite3
import warnings
import numpy as np

from abml_mcp import ftir

warnings.simplefilter("ignore")
F, D = ftir._f, ftir._d
db = sys.argv[1]
cur = sqlite3.connect(db).cursor()
cols = ["id", "IsOutlier",
        "RawWavenumber", "RawWavenumber_shape", "RawWavenumber_dtype",
        "RawAbsorbance", "RawAbsorbance_shape", "RawAbsorbance_dtype",
        "Wavenumber", "Wavenumber_shape", "Wavenumber_dtype",
        "Absorption", "Absorption_shape", "Absorption_dtype",
        "ICO_Baseline", "ISO_Baseline", "Deconv_ICO", "Deconv_ISO", "Normalization_Coeff",
        "Carbonyl_Min_Wavenumber", "Carbonyl_Max_Wavenumber", "Sulfoxide_Min_Wavenumber",
        "Sulfoxide_Max_Wavenumber", "Aliphatic_Min_Wavenumber", "Aliphatic_Max_Wavenumber",
        "Deconv_CarbonylList", "Deconv_CarbonylList_shape", "Deconv_CarbonylList_dtype",
        "Deconv_AliphaticList", "Deconv_AliphaticList_shape", "Deconv_AliphaticList_dtype"]
rows = [dict(zip(cols, r)) for r in cur.execute(f"SELECT {', '.join(cols)} FROM FTIR").fetchall()]
arr = lambda r, k: F.Binary_to_Array(r[k], r[k + "_shape"], r[k + "_dtype"])
pct = lambda a, b: 100 * abs(a - b) / abs(b)

# 1. reproduce stored indices from stored ranges / Gaussians
e_ico, e_iso, e_dec = [], [], []
for r in rows:
    X, Y = arr(r, "Wavenumber"), arr(r, "Absorption")
    o = np.argsort(X); X, Y = X[o], Y[o]
    area = lambda lo, hi: np.trapz(Y[(X >= lo) & (X <= hi)], X[(X >= lo) & (X <= hi)])
    A = area(r["Aliphatic_Min_Wavenumber"], r["Aliphatic_Max_Wavenumber"])
    e_ico.append(pct(area(r["Carbonyl_Min_Wavenumber"], r["Carbonyl_Max_Wavenumber"]) / A, r["ICO_Baseline"]))
    e_iso.append(pct(area(r["Sulfoxide_Min_Wavenumber"], r["Sulfoxide_Max_Wavenumber"]) / A, r["ISO_Baseline"]))
    C, Al = arr(r, "Deconv_CarbonylList"), arr(r, "Deconv_AliphaticList")
    if C.size and Al.size and r["Deconv_ICO"] > 0:
        g = lambda G: (G[:, 2] * np.sqrt(2 * np.pi) * np.abs(G[:, 1])).sum()
        e_dec.append(pct(g(C) / g(Al), r["Deconv_ICO"]))
print("1) Stored indices recomputed from stored ranges / Gaussians")
for n, e in [("ICO baseline", e_ico), ("ISO baseline", e_iso), ("Deconvolution ICO", e_dec)]:
    e = np.array(e); print(f"   {n:20s} n={len(e):3d}  exact (<0.01%): {100 * np.mean(e < 0.01):.0f}%")

# 2. pre-processing reproducibility
exact_ids, coeff_err = [], []
for r in rows:
    raw = np.column_stack([arr(r, "RawWavenumber"), arr(r, "RawAbsorbance")]); raw = raw[np.argsort(raw[:, 0])]
    try:
        d, c = F.Normalization_Method_B(F.Baseline_Adjustment_ALS(raw.copy(), 1e6, 1e-1, 150))
    except Exception:
        continue
    err = pct(c, r["Normalization_Coeff"]); coeff_err.append(err)
    if err < 1e-6:
        exact_ids.append(r["id"])
coeff_err = np.array(coeff_err)
print("2) Pre-processing of stored raw spectra with the current code")
print(f"   normalization coefficient identical: {len(exact_ids)} of {len(coeff_err)} records "
      f"(ids {min(exact_ids)} to {max(exact_ids)}); others differ by median {np.median(coeff_err[coeff_err > 1e-6]):.1f}%")

# 3. automatic first pass vs saved values, records with identical pre-processing
auto_ico, auto_dec, wide, fails = [], [], 0, 0
for r in rows:
    if r["id"] not in exact_ids or r["IsOutlier"] == 1:
        continue
    X, Y = arr(r, "Wavenumber"), arr(r, "Absorption"); o = np.argsort(X); d = np.column_stack([X[o], Y[o]])
    try:
        I = F.Calc_ICO_ISO_Indices(d)
        auto_ico.append(pct(I["ICO_Baseline"], r["ICO_Baseline"]))
        lo, hi = I["Carbonyl_XY"][0].min(), I["Carbonyl_XY"][0].max()
        wide += int(lo < 1650 or hi > 1760)
    except Exception:
        fails += 1
    dc = D.Run_Deconvolution(d[:, 0], d[:, 1])
    if r["Deconv_ICO"] > 0:
        auto_dec.append(pct(dc["ICO"], r["Deconv_ICO"]))
a, b = np.array(auto_ico), np.array(auto_dec)
print(f"3) Automatic pass vs saved (reviewed) values, {len(a) + fails} records with identical pre-processing")
print(f"   integration ICO: median diff {np.median(a):.1f}%, max {a.max():.1f}%; automatic carbonyl range outside "
      f"1650 to 1760 1/cm in {wide} records; integration failed in {fails}")
print(f"   deconvolution ICO: median diff {np.median(b):.1f}%, 90th pct {np.percentile(b, 90):.1f}%")
