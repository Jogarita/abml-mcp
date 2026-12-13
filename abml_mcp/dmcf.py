"""
GUI-free bridge to FHWA TFHRC-ABML AutoDMCF (https://github.com/TFHRC-ABML/AutoDMCF), dynamic modulus part.

Uses AutoDMCF's Analyze_DM(): reads AMPT dynamic modulus CSV exports (one folder per specimen, one CSV per
temperature), runs AASHTO T 342 data-quality checks, free polynomial shifting, 2S2P1D and sigmoid master curves,
and a Prony series. This wrapper adds a master-curve table, an independent fit-quality check and a chart.

The public AutoDMCF cyclic fatigue code (Alg02_Analyze_CF.py) does not yet compute damage characteristic curves
(C vs S) or Nf, so cyclic fatigue is not exposed here.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np

from ._common import find_repo, import_from_repo, num

AUTODMCF_ROOT = find_repo("AutoDMCF", "Alg01_Analyze_DM.py")
DM = import_from_repo(AUTODMCF_ROOT, "Alg01_Analyze_DM", "autodmcf")

STD_TEMPS_C = [-10.0, 4.4, 21.1, 37.8, 54.4]
STD_FREQS_HZ = [25.0, 10.0, 5.0, 1.0, 0.5, 0.1]


def _specimen_folders(parent: Path, specimen_folders):
    if specimen_folders:
        return list(specimen_folders)
    subs = sorted([p.name for p in parent.iterdir() if p.is_dir() and any(p.glob("*.csv"))])
    if not subs:
        raise ValueError("Expected one sub-folder per specimen, each with the AMPT dynamic modulus CSV files "
                         "(one per temperature).")
    return subs


def _run_analyze_dm(parent: Path, folders, tref: float, exclude_temps):
    """Same five steps as AutoDMCF's Analyze_DM(), which fixes Tref at 21.1 C, with the reference temperature
    as an option and the possibility of leaving out test temperatures before shifting."""
    data = DM.Read_Dynamic_Modulus_Results(parent, folders)
    if exclude_temps:
        keep = ~data["Target Temperature (°C)"].round(1).isin([round(float(t), 1) for t in exclude_temps])
        data = data[keep].reset_index(drop=True)
        if data["Target Temperature (°C)"].nunique() < 2:
            raise ValueError("At least two test temperatures are needed to build a master curve.")
    quality = DM.Check_Data_Quality(data)
    data, shift = DM.Estimate_Free_Shift_Factors(data, tref)
    data, models = DM.Fit_2S2P1D_Sigmoid_Models(data, shift, tref)
    models = DM.Fit_Prony_Series(models)
    return {"Data": data, "Data_Quality": quality, "Models": models}


def analyze(parent_folder: str, specimen_folders=None, plot_dir=None, seed: int = 0,
            reference_temperature_C: float = 21.1, exclude_temperatures_C=None) -> dict:
    parent = Path(parent_folder).expanduser()
    folders = _specimen_folders(parent, specimen_folders)
    # AutoDMCF re-starts the 2S2P1D fit from random points when the phase-angle fit is poor; fixing the seed
    # makes repeated runs give identical results.
    np.random.seed(seed)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        R = _run_analyze_dm(parent, folders, float(reference_temperature_C), exclude_temperatures_C)
    data, models = R["Data"], R["Models"]
    c2 = models["2S2P1D"]["Coefficients"]
    cs = models["Sigmoid"]["Coefficients"]
    b1, b2 = models["Shift"]["Coefficients"]
    tref = models["Shift"]["Reference Temperature (°C)"]

    fr = data["Reduced Frequency (Hz)"].to_numpy()
    E = data["Dynamic Modulus (MPa)"].to_numpy()
    male_2s = float(np.mean(np.abs(np.log10(E) - np.log10(DM.Estar_2S2P1D(fr, *c2)))))
    male_sig = float(np.mean(np.abs(np.log10(E) - np.log10(DM.Estar_Sigmoid(fr, *cs[:4])))))

    tested_temps = sorted(set(round(t, 1) for t in data["Target Temperature (°C)"]))
    table = []
    for T in STD_TEMPS_C:
        aT = b1 * (T - tref) ** 2 + b2 * (T - tref)
        for f in STD_FREQS_HZ:
            table.append({"temperature_C": T, "frequency_Hz": f,
                          "E_star_MPa_2S2P1D": num(DM.Estar_2S2P1D(f * 10 ** aT, *c2)),
                          "phase_deg_2S2P1D": num(DM.Phase_2S2P1D(f * 10 ** aT, *c2)),
                          "E_star_MPa_sigmoid": num(DM.Estar_Sigmoid(f * 10 ** aT, *cs[:4])),
                          "extrapolated": bool(T < min(tested_temps) - 0.5 or T > max(tested_temps) + 0.5)})
    flags = []
    if male_sig > 2 * male_2s and male_sig > 0.02:
        flags.append(f"Sigmoid master curve fits the data much worse than 2S2P1D (mean abs log10 error "
                     f"{male_sig:.3f} vs {male_2s:.3f}); use the 2S2P1D values.")
    q = R["Data_Quality"]
    if len(q):
        flags.append(f"{len(q)} data-quality warning(s) against AASHTO T 342 criteria.")
    suggested = None
    if len(q):
        specs = sorted(set(int(v) for v in q["Specimen Number"]))
        who = (f"Specimen {specs[0]} has" if len(specs) == 1 else
               "Specimens " + ", ".join(map(str, specs[:-1])) + f" and {specs[-1]} have")
        them = "it" if len(specs) == 1 else "them"
        suggested = (f"{who} AASHTO T 342 data-quality warnings. Keep {them}, or rebuild the master curve "
                     f"without {them}?")
    out = {
        "parent_folder": str(parent.resolve()), "specimens": folders, "tested_temperatures_C": tested_temps,
        "settings": {"reference_temperature_C": float(reference_temperature_C),
                     "excluded_temperatures_C": list(exclude_temperatures_C or []),
                     "matches_autodmcf_defaults": float(reference_temperature_C) == 21.1
                     and not exclude_temperatures_C},
        "n_datapoints": int(len(data)),
        "data_quality_warnings": [{k: num(v) for k, v in row.items()} for row in q.to_dict("records")],
        "shift_model": {"form": "log aT = b1 (T - Tref)^2 + b2 (T - Tref)", "b1": num(b1), "b2": num(b2),
                        "Tref_C": tref},
        "model_2S2P1D": {"coefficients": dict(zip(["Einf", "E0", "alpha", "beta", "tau", "k", "h"], num(c2))),
                         "mean_abs_log10_error": num(male_2s),
                         "phase_mae_deg": num(models["2S2P1D"]["MAE_Phase"])},
        "model_sigmoid": {"coefficients": dict(zip(["c1", "c2", "c3", "c4", "d1", "d2", "d3"], num(cs))),
                          "mean_abs_log10_error": num(male_sig)},
        "relaxation_max_slope": num(models.get("Relaxation", {}).get("Maximum Slope")),
        "master_curve_table": table,
        "review_flags": flags,
        "suggested_question": suggested,
        "engine": "FHWA TFHRC-ABML AutoDMCF (GPL-3.0), Analyze_DM() steps",
    }
    if plot_dir:
        out["chart_png"] = _plot(data, c2, cs, Path(plot_dir) / f"{parent.name}_DM_mastercurve.png", parent.name,
                                 tref)
    return out


def _plot(data, c2, cs, png, title, tref=21.1):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.5, 4.6), dpi=130)
    cols = {}
    palette = ["#1f6feb", "#2a9d8f", "#e9a23b", "#d1495b", "#8d6a9f"]
    for i, (T, g) in enumerate(data.groupby("Target Temperature (°C)")):
        cols[T] = palette[i % len(palette)]
        ax.loglog(g["Reduced Frequency (Hz)"], g["Dynamic Modulus (MPa)"], "o", ms=4, color=cols[T],
                  label=f"{T:g} °C data")
    w = np.logspace(np.log10(data["Reduced Frequency (Hz)"].min()) - 1,
                    np.log10(data["Reduced Frequency (Hz)"].max()) + 1, 300)
    ax.loglog(w, DM.Estar_2S2P1D(w, *c2), color="#111827", lw=2, label="2S2P1D")
    ax.loglog(w, DM.Estar_Sigmoid(w, *cs[:4]), color="#9ca3af", lw=1.5, ls="--", label="Sigmoid (AutoDMCF fit)")
    ax.set_xlabel(f"Reduced frequency at {tref:g} °C (Hz)")
    ax.set_ylabel("|E*| (MPa)")
    ax.set_title(f"{title}: dynamic modulus master curve", fontsize=10)
    ax.grid(alpha=0.25, which="both")
    ax.legend(fontsize=7.5)
    fig.text(0.99, 0.01, "Analysis engine: FHWA TFHRC-ABML AutoDMCF", ha="right", fontsize=6.5, color="#6b7280")
    fig.tight_layout()
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png)
    plt.close(fig)
    return str(png.resolve())
