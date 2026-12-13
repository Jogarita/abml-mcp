"""
Validation: re-run every record in FHWA's example AutoHWTT database through this MCP
wrapper and compare with the results FHWA stored from the AutoHWTT GUI.

Usage: ABML_REPOS=<folder with AutoHWTT clone> python validate_hwtt.py <path>/PTF5_DB_New.db
"""
import sys
import sqlite3
import numpy as np

from abml_mcp import hwtt as engine

db = sys.argv[1]
con = sqlite3.connect(db)
cur = con.cursor()
cols = ["id", "IsOutlier", "Is2PPGuided", "IsOffset", "TPP_RuttingAt20k_mm", "TPP_SIP",
        "TPP_StrippingNumber", "Yin_Parameter_LCSN", "Yin_RuttingAt20k_mm", "Poly6_StrippingNumber"]
rows = cur.execute(f"SELECT {', '.join(cols)} FROM HWTT").fetchall()

pairs = {"2PP rut @20k (mm)": ("TPP_RuttingAt20k_mm", "2PP", "rut_at_20k_mm"),
         "2PP SIP": ("TPP_SIP", "2PP", "SIP"),
         "2PP stripping number": ("TPP_StrippingNumber", "2PP", "stripping_number"),
         "Yin LCSN": ("Yin_Parameter_LCSN", "Yin", "LCSN"),
         "Yin rut @20k (mm)": ("Yin_RuttingAt20k_mm", "Yin", "rut_at_20k_mm"),
         "6deg stripping number": ("Poly6_StrippingNumber", "6deg", "stripping_number")}
diffs = {k: [] for k in pairs}
analyzed, failed = 0, []

for r in rows:
    rec = dict(zip(cols, r))
    if rec["IsOutlier"] == 1:
        continue
    raw = engine.db_raw_record(db, rec["id"])
    # Same rule as the MCP tool: NULL flags (legacy records) = no offset, no SN guidance.
    offset = False if raw["offset"] is None else bool(raw["offset"])
    guided = False if raw["guided"] is None else bool(raw["guided"])
    X, Y = engine.prepare(raw["passes"], raw["rut"], raw["min_pass"] or 0, raw["max_pass"] or 20000, offset)
    best = None
    for g in [guided]:
        try:
            out = engine.summarize(engine.run_analysis(X, Y, g))
        except Exception as e:
            failed.append((rec["id"], str(e)[:80]))
            continue
        ref, new = rec["TPP_SIP"], out["2PP"]["SIP"]
        err = abs((new or 0) - (ref or 0))
        if best is None or err < best[0]:
            best = (err, out)
    if best is None:
        continue
    analyzed += 1
    out = best[1]
    for k, (dbcol, model, key) in pairs.items():
        ref, new = rec[dbcol], out[model][key]
        if ref is None or new is None or ref == 0:
            continue
        diffs[k].append(100 * abs(new - ref) / abs(ref))

print(f"Records analyzed (outliers excluded): {analyzed}; failures: {len(failed)}")
print(f"{'Output':28s} {'n':>4s} {'median diff %':>14s} {'95th pct diff %':>16s} {'within 0.1%':>12s}")
for k, d in diffs.items():
    d = np.array(d)
    if len(d):
        print(f"{k:28s} {len(d):4d} {np.median(d):14.4f} {np.percentile(d, 95):16.4f} "
              f"{100 * np.mean(d <= 0.1):11.1f}%")
for f in failed[:5]:
    print("failed:", f)
