"""
Builds the eval data folder and the ground truth (every expected value is computed with FHWA's own code through
abml_mcp, never typed by hand).

Creates <out>/eval_data/ with:
  hamburg/HWTT_example.txt                    FHWA's example device file
  hamburg/project_7031/*.xlsx                 replicate tests of mixture 7031, from FHWA's example database
  ftir/clean/<name>.dpt                       a spectrum whose automatic ranges are fine
  ftir/flagged/<name>.dpt                     record 355: automatic carbonyl range too wide
  ftir/examples/*.dpt                         FHWA's three example spectra
  dm/Mix_A/Specimen1..3/*.csv                 synthetic AMPT exports from known 2S2P1D parameters,
                                              specimen 2 has a planted AASHTO T 342 violation
and <out>/ground_truth.json.
"""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
import warnings
from pathlib import Path

import numpy as np

warnings.simplefilter("ignore")


def _repos():
    from abml_mcp import _common
    return {n: _common.find_repo(n, m) for n, m in [
        ("AutoHWTT", "scripts/Alg03_HWTT_Analysis_Functions.py"),
        ("AutoFTIR", "scripts/Sub04_FTIR_Analysis_Functions.py"),
        ("AutoDMCF", "Alg01_Analyze_DM.py")]}


def _hamburg(out: Path, repos, gt):
    from abml_mcp import hwtt
    import openpyxl
    d = out / "hamburg"
    (d / "project_7031").mkdir(parents=True, exist_ok=True)
    ex = repos["AutoHWTT"] / "example"
    txt = d / "HWTT_example.txt"
    shutil.copy(ex / "TFHRC-ABML Text File Template for HWTT.txt", txt)
    db = ex / "PTF5_DB_New.db"

    r = hwtt.analyze_file(str(txt))
    p = r["results"]["2PP"]
    gt["hwtt_txt"] = str(txt)
    gt["hwtt_sip_2pp"] = p["SIP"]
    gt["hwtt_rut20k_2pp"] = p["rut_at_20k_mm"]
    gt["hwtt_max_rut"] = p["max_rut_depth_mm"]
    gt["hwtt_lcsn"] = r["results"]["Yin"]["LCSN"]
    r15 = hwtt.analyze_file(str(txt), max_pass=15000)
    gt["hwtt_rut20k_2pp_max15000"] = r15["results"]["2PP"]["rut_at_20k_mm"]
    gt["hwtt_sip_2pp_max15000"] = r15["results"]["2PP"]["SIP"]

    # Replicates of mixture 7031 written in AutoHWTT's Excel template
    template = ex / "Excel Template for HWTT (template result).xlsx"
    con = sqlite3.connect(db)
    rows = con.execute("SELECT id, Lab_Aging, RepNumber, Wheel_Side, Test_Condition, Target_Test_Temperature "
                       "FROM HWTT WHERE Bnumber = 7031 AND (IsOutlier IS NULL OR IsOutlier = 0) "
                       "ORDER BY Lab_Aging, RepNumber").fetchall()
    con.close()
    folder_rows = []
    for rid, aging, rep, wheel, cond, temp in rows[:4]:
        raw = hwtt.db_raw_record(str(db), rid)
        wb = openpyxl.load_workbook(template)
        ws = wb.active
        for row in ws.iter_rows(min_row=2, max_col=3):
            for c in row:
                c.value = None
        for i, (n, y) in enumerate(zip(raw["passes"], raw["rut"]), start=2):
            ws.cell(i, 1, int(n)); ws.cell(i, 2, float(y)); ws.cell(i, 3, float(temp or 50))
        for row in ws.iter_rows(min_row=1, min_col=5, max_col=6):
            key = str(row[0].value or "").lower()
            if key.startswith("testing condition"):
                row[1].value = cond or "Wet"
            elif key.startswith("wheel"):
                row[1].value = wheel or "Left"
        name = f"B7031_{re.sub(r'[^A-Za-z0-9]+', '', str(aging))}_Rep{rep}.xlsx"
        wb.save(d / "project_7031" / name)
        a = hwtt.analyze_file(str(d / "project_7031" / name))
        folder_rows.append({"file": name, "rut20k": a["results"]["2PP"]["rut_at_20k_mm"],
                            "SIP": a["results"]["2PP"]["SIP"]})
    gt["hwtt_folder"] = str(d / "project_7031")
    gt["hwtt_folder_files"] = folder_rows
    worst = max(folder_rows, key=lambda x: x["rut20k"])
    gt["hwtt_folder_max_rut20k_file"] = worst["file"]
    gt["hwtt_folder_max_rut20k"] = worst["rut20k"]

    # Database questions
    gt["hwtt_db"] = str(db)
    recs = hwtt.db_query(str(db))
    stats = hwtt.db_group_stats(recs)
    cov = [(s["Bnumber"], s["Lab_Aging"], s["TPP_RuttingAt20k_mm"]["cov_pct"]) for s in stats
           if s.get("TPP_RuttingAt20k_mm") and s["n_replicates"] >= 2]
    b, aging, c = max(cov, key=lambda x: x[2])
    gt["hwtt_db_most_variable_bnumber"] = b
    gt["hwtt_db_most_variable_cov"] = c
    s7031 = [s for s in hwtt.db_group_stats(hwtt.db_query(str(db), bnumber=7031))]
    gt["hwtt_db_7031_groups"] = [{"aging": s["Lab_Aging"], "mean_sip": s["TPP_SIP"]["mean"]} for s in s7031]
    raw = hwtt.db_raw_record(str(db), 2)
    X, Y = hwtt.prepare(raw["passes"], raw["rut"], 0, 20000, False)
    gt["hwtt_db_record2_rut20k"] = hwtt.summarize(hwtt.run_analysis(X, Y, False))["2PP"]["rut_at_20k_mm"]


def _ftir(out: Path, repos, gt):
    from abml_mcp import ftir
    d = out / "ftir"
    for sub in ("clean", "flagged", "examples"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    db = repos["AutoFTIR"] / "example" / "PTF5_DB.db"
    con = sqlite3.connect(db)

    def export(rid, folder):
        r = con.execute("SELECT Bnumber, Lab_Aging, RepNumber, RawWavenumber, RawWavenumber_shape, "
                        "RawWavenumber_dtype, RawAbsorbance, RawAbsorbance_shape, RawAbsorbance_dtype "
                        "FROM FTIR WHERE id = ?", (rid,)).fetchone()
        X = ftir._f.Binary_to_Array(*r[3:6]); Y = ftir._f.Binary_to_Array(*r[6:9])
        name = f"B{r[0]}_{re.sub(r'[^A-Za-z0-9]+', '', str(r[1]))}_Rep{r[2]}.dpt"
        path = d / folder / name
        np.savetxt(path, np.column_stack([X, Y]), delimiter="\t", fmt="%.6f")
        return path

    # flagged: record 355; clean: first record (ids 330+) with no review flag
    flagged = export(355, "flagged")
    fr = ftir.analyze_file(str(flagged), predict_rheology=False)
    assert fr.get("suggested_question"), "record 355 is expected to be flagged"
    clean = None
    for rid in range(330, 357):
        p = export(rid, "clean")
        a = ftir.analyze_file(str(p), predict_rheology=False)
        if a["status"] == "automatic_pass_ok" and a.get("integration"):
            clean = p
            break
        p.unlink()
    cr = ftir.analyze_file(str(clean), predict_rheology=True)
    gt["ftir_clean"] = str(clean)
    gt["ftir_clean_deconv_ico"] = cr["deconvolution"]["ICO"]
    gt["ftir_clean_deconv_iso"] = cr["deconvolution"]["ISO"]
    gt["ftir_clean_sbs_prob"] = (cr.get("sbs_detection") or {}).get("probability_modified")
    gt["ftir_flagged"] = str(flagged)
    gt["ftir_flagged_auto_range"] = fr["integration"]["carbonyl_range_1_cm"]
    gt["ftir_flagged_auto_ico"] = fr["integration"]["ICO_baseline"]
    u = ftir.analyze_file(str(flagged), predict_rheology=False, carbonyl_range=[1658, 1725])
    gt["ftir_flagged_ico_1658_1725"] = u["integration"]["ICO_baseline"]
    dD = ftir.analyze_file(str(clean), predict_rheology=False, normalization="D")
    gt["ftir_clean_normD_coeff"] = dD["preprocessing"]["normalization_coeff"]

    ex = repos["AutoFTIR"] / "example"
    for f in ex.glob("*.dpt"):
        shutil.copy(f, d / "examples" / f.name)
    gt["ftir_examples_dir"] = str(d / "examples")
    gt["ftir_db"] = str(db)
    q = ftir.db_query(str(db), bnumber=7042)
    g = [s for s in q["replicate_statistics"] if s["Lab_Aging"] and "PAV" in str(s["Lab_Aging"]).upper()]
    gt["ftir_db_7042_groups"] = [{"aging": s["Lab_Aging"], "deconv_ico_mean": (s["Deconv_ICO"] or {}).get("mean"),
                                  "deconv_ico_cov": (s["Deconv_ICO"] or {}).get("cov_pct")} for s in g]
    con.close()


def _dm(out: Path, repos, gt):
    from abml_mcp import dmcf
    DM = dmcf.DM
    rng = np.random.default_rng(7)
    true = dict(Einf=4e4, E0=60.0, alpha=2.4, beta=300.0, tau=5e-2, k=0.20, h=0.55)
    b1, b2, tref = 0.0009, -0.155, 21.1
    temps, freqs = [4.4, 21.1, 37.8], [25, 10, 5, 1, 0.5, 0.1]
    labels = [" Dynamic Modulus", " Phase Angle", " Average Temperature", " Temperature Std",
              " Average micro-Strain", " Load Drift", " Load Standard Error", " Average Deformation Drift",
              " Average Deformation Standard Error", " Deformation Uniformity", " Phase Uniformity"]
    mix = out / "dm" / "Mix_A"
    shutil.rmtree(mix, ignore_errors=True)
    for s in range(1, 4):
        f = mix / f"Specimen{s}"
        f.mkdir(parents=True)
        for T in temps:
            fr = np.array(freqs) * 10 ** (b1 * (T - tref) ** 2 + b2 * (T - tref))
            E = DM.Estar_2S2P1D(fr, *true.values()) * (1 + rng.normal(0, 0.02, len(fr)))
            P = DM.Phase_2S2P1D(fr, *true.values()) + rng.normal(0, 0.4, len(fr))
            rows = [E, P, np.full(6, T) + rng.normal(0, 0.1, 6), np.full(6, 0.1), np.full(6, 70.0),
                    np.full(6, 0.5), np.full(6, 2.0), np.full(6, -0.4), np.full(6, 3.0), np.full(6, 12.0),
                    np.full(6, 1.0)]
            if s == 2 and T == 37.8:
                rows[9][-1] = 41.0
            with open(f / f"DM_{T}C.csv", "w", encoding="latin1") as fh:
                fh.write("AMPT Dynamic Modulus Test\nSpecimen,S%d\nTarget Test Temperature (°C),%.1f\n\n" % (s, T))
                fh.write("Parameter," + ",".join(f"{x} Hz" for x in freqs) + "\n")
                for lab, vals in zip(labels, rows):
                    fh.write(lab + "," + ",".join(f"{v:.4f}" for v in vals) + "\n")
    r = dmcf.analyze(str(mix))
    row = next(t for t in r["master_curve_table"] if t["temperature_C"] == 4.4 and t["frequency_Hz"] == 10.0)
    gt["dm_folder"] = str(mix)
    gt["dm_estar_4_4C_10Hz"] = row["E_star_MPa_2S2P1D"]
    gt["dm_estar_4_4C_10Hz_true"] = float(DM.Estar_2S2P1D(10 * 10 ** (b1 * (4.4 - tref) ** 2 + b2 * (4.4 - tref)),
                                                          *true.values()))
    gt["dm_warning_specimen"] = 2
    r2 = dmcf.analyze(str(mix), specimen_folders=["Specimen1", "Specimen3"])
    row2 = next(t for t in r2["master_curve_table"] if t["temperature_C"] == 4.4 and t["frequency_Hz"] == 10.0)
    gt["dm_estar_4_4C_10Hz_without_spec2"] = row2["E_star_MPa_2S2P1D"]


def prepare(out_dir: str) -> dict:
    out = Path(out_dir).resolve()
    data = out / "eval_data"
    data.mkdir(parents=True, exist_ok=True)
    repos = _repos()
    gt = {"repos": {k: str(v) for k, v in repos.items()}}
    _hamburg(data, repos, gt)
    _ftir(data, repos, gt)
    _dm(data, repos, gt)
    (out / "ground_truth.json").write_text(json.dumps(gt, indent=2))
    return gt


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    g = prepare(sys.argv[1] if len(sys.argv) > 1 else "eval_run")
    print(json.dumps(g, indent=1)[:3000])
