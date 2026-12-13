"""
MCP server exposing FHWA TFHRC-ABML's open-source asphalt analysis tools to AI agents:
AutoHWTT (Hamburg), AutoFTIR (binder FTIR) and AutoDMCF (dynamic modulus).

Run:  python -m abml_mcp.server   (stdio transport)
Each tool loads its FHWA repository only when first used, so a missing clone disables only its own tools.
"""
from __future__ import annotations

import glob
import importlib
import os
from pathlib import Path
from typing import Optional

try:  # MCP Python SDK 2.x
    from mcp.server.mcpserver import MCPServer as _Server, Context
except ImportError:  # MCP Python SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server, Context
from pydantic import Field, create_model

mcp = _Server(
    "abml-tools",
    instructions=(
        "Tools that run FHWA Turner-Fairbank ABML's open-source asphalt analysis code: AutoHWTT (Hamburg Wheel "
        "Tracking, AASHTO T 324), AutoFTIR (binder FTIR oxidation indices, SBS detection, rheology prediction) and "
        "AutoDMCF (AMPT dynamic modulus master curves). All numbers come from FHWA's code. Report them as computed, "
        "pass on review_flags, and never invent values. Acceptance limits come from the agency specification. "
        "A responsible engineer reviews results before use.\n\n"
        "When to ask the user:\n"
        "1. Run with the defaults first (they match FHWA's programs). Do not ask about settings up front.\n"
        "2. If a result contains 'suggested_question', ask the user that question in your own words, then call the "
        "tool again with their answer (e.g. carbonyl_range, specimen_folders, exclude_temperatures_C).\n"
        "3. If the user asks for a change in plain words ('use passes up to 15,000', 'normalize with method D', "
        "'reference temperature 20 C', 'drop specimen 2'), call the tool again with that option. Do not ask "
        "them to name options.\n"
        "4. Always say when a result used non-default settings, so it is not confused with FHWA's default output.\n"
        "5. Never choose a different setting yourself just to make results look better; only on the user's request.\n\n"
        "Specifications: these tools contain no agency acceptance limits (FDOT, other state DOTs, AASHTO M "
        "specifications). If asked whether a result passes a specification, report the computed values and ask "
        "which limit applies, or tell the user to confirm the limit in the current specification. Do not state a "
        "limit from memory as fact, and do not declare pass or fail against a limit the user has not given."
    ),
)

PLOT_DIR = os.environ.get("ABML_PLOT_DIR", str(Path.cwd() / "abml_charts"))
FORMS_ENABLED = os.environ.get("ABML_FORMS", "on").lower() not in ("off", "0", "false", "no")


def _mod(name):
    return importlib.import_module(f"abml_mcp.{name}")


# ----------------------------------------------------------------------------------------------- Hamburg (AutoHWTT)
@mcp.tool()
def analyze_hamburg_file(file_path: str, min_pass: int = 0, max_pass: int = 20000,
                         offset_first_point: bool = True, guide_2pp_with_sn: bool = True,
                         make_chart: bool = True) -> dict:
    """Analyze one Hamburg (HWTT) raw file (AutoHWTT .txt device format or .xlsx template) with AutoHWTT's GUI
    defaults. Returns rut depth at 10k/20k passes, max rut depth, stripping number, SIP and adjusted SIP for the
    2PP, Yin et al. (2014), Francken and 6th-degree models, Yin's LCSN/LCST, and a chart PNG.
    Options: min_pass / max_pass (valid pass window), offset_first_point, guide_2pp_with_sn (AutoHWTT defaults
    0, 20000, on, on)."""
    return _mod("hwtt").analyze_file(file_path, min_pass, max_pass, offset_first_point, guide_2pp_with_sn,
                                     plot_dir=PLOT_DIR if make_chart else None)


@mcp.tool()
def analyze_hamburg_folder(folder: str, pattern: str = "*.txt", make_charts: bool = False) -> dict:
    """Analyze every Hamburg file in a folder (all wheels / replicates of a project). One compact row per file."""
    h = _mod("hwtt")
    rows, errors = [], []
    files = sorted(glob.glob(str(Path(folder).expanduser() / pattern)))
    for f in files:
        try:
            r = h.analyze_file(f, plot_dir=PLOT_DIR if make_charts else None)
            p, y = r["results"]["2PP"], r["results"]["Yin"]
            rows.append({"file": Path(f).name, "test_name": r["test_info"].get("Test_Name"),
                         "wheel": r["test_info"].get("Wheel_Side"), "condition": r["test_info"].get("Test_Condition"),
                         "temperature_C": r["test_info"].get("Test_Temperature"),
                         "max_rut_mm": p["max_rut_depth_mm"], "rut_20k_mm_2PP": p["rut_at_20k_mm"],
                         "SIP_2PP": p["SIP"], "SN_2PP": p["stripping_number"], "LCSN_Yin": y["LCSN"],
                         "chart_png": r.get("chart_png")})
        except Exception as e:
            errors.append({"file": Path(f).name, "error": str(e)})
    return {"folder": str(Path(folder).resolve()), "n_files": len(files), "results": rows, "errors": errors}


@mcp.tool()
def query_hamburg_database(db_path: str, bnumber: Optional[int] = None, lab_aging: Optional[str] = None,
                           include_outliers: bool = False, include_records: Optional[bool] = None) -> dict:
    """Read results stored in an AutoHWTT SQLite database, filtered by mixture ID (B-number) and/or lab aging,
    with replicate mean / std / COV for rut depth at 20k (2PP), SIP (2PP) and LCSN (Yin) per mixture and aging.
    Whole-database questions (e.g. which mixture is most variable) are answered from replicate_statistics.
    Individual records are included when filtered by B-number or when there are at most 40; otherwise they are
    left out to keep the result small (set include_records=true to force them, or filter by bnumber)."""
    h = _mod("hwtt")
    rows = h.db_query(db_path, bnumber, lab_aging, include_outliers)
    out = {"n_records": len(rows), "replicate_statistics": h.db_group_stats(rows)}
    if include_records is None:
        include_records = bnumber is not None or len(rows) <= 40
    if include_records:
        out["records"] = rows
    else:
        out["records_omitted"] = (f"{len(rows)} individual records not listed to keep the result small; "
                                  "replicate_statistics covers every mixture. Filter by bnumber, or set "
                                  "include_records=true, to list records.")
    return out


@mcp.tool()
def reanalyze_hamburg_record(db_path: str, record_id: int) -> dict:
    """Re-run AutoHWTT on the raw data stored in one database record with its saved settings and compare with
    the stored results (reproducibility / audit check)."""
    h = _mod("hwtt")
    raw = h.db_raw_record(db_path, record_id)
    # Records saved before AutoHWTT added these options have empty flags; they were analyzed without
    # first-point offset and without SN guidance (verified against FHWA's example database).
    guided = False if raw["guided"] is None else bool(raw["guided"])
    offset = False if raw["offset"] is None else bool(raw["offset"])
    X, Y = h.prepare(raw["passes"], raw["rut"], raw["min_pass"] or 0, raw["max_pass"] or 20000, offset)
    res = h.summarize(h.run_analysis(X, Y, guided))
    stored = next((r for r in h.db_query(db_path, include_outliers=True) if r["id"] == record_id), {})
    return {"record_id": record_id, "settings_used": {"guide_2pp_with_sn": guided, "offset_first_point": offset},
            "recomputed": res,
            "stored": {k: stored.get(k) for k in ["TPP_RuttingAt20k_mm", "TPP_SIP", "TPP_StrippingNumber",
                                                  "Yin_Parameter_LCSN"]}}


# ----------------------------------------------------------------------------------------------------- FTIR (AutoFTIR)
@mcp.tool()
async def analyze_ftir_file(
    file_path: str,
    predict_rheology: bool = True,
    detect_sbs: bool = True,
    make_chart: bool = True,
    carbonyl_range: Optional[list[float]] = None,
    sulfoxide_range: Optional[list[float]] = None,
    aliphatic_range: Optional[list[float]] = None,
    normalization: str = "B",
    als_lambda: float = 1e6,
    als_ratio: float = 0.1,
    als_iterations: int = 150,
    confirm_flagged_range: bool = True,
    ctx: Context = None,
) -> dict:
    """Run AutoFTIR on one binder spectrum (.dpt / tab or comma delimited / .csv): ALS baseline, normalization,
    integration ICO/ISO, Gaussian deconvolution ICO/ISO, SBS modification probability and preliminary rheology
    predictions (HTPG, LTPG, CTOD...).

    Options (defaults = AutoFTIR's import settings):
    carbonyl_range / sulfoxide_range / aliphatic_range: [min, max] in 1/cm to replace the automatic integration
    ranges, as on AutoFTIR's review page. normalization: A, B (default), C or D. als_lambda, als_ratio,
    als_iterations: ALS baseline settings.
    If the automatic carbonyl range looks too wide and the app supports forms, the user is asked to confirm or
    adjust it (confirm_flagged_range); otherwise the result includes a suggested_question to ask in chat."""
    f = _mod("ftir")
    kw = dict(predict_rheology=predict_rheology, detect_sbs=detect_sbs,
              plot_dir=PLOT_DIR if make_chart else None, normalization=normalization, als_lambda=als_lambda,
              als_ratio=als_ratio, als_iterations=als_iterations, sulfoxide_range=sulfoxide_range,
              aliphatic_range=aliphatic_range)
    r = f.analyze_file(file_path, carbonyl_range=carbonyl_range, **kw)
    if not (FORMS_ENABLED and confirm_flagged_range and ctx is not None and r.get("suggested_question")
            and carbonyl_range is None and r.get("integration")):
        return r
    lo, hi = r["integration"]["carbonyl_range_1_cm"]
    tlo, thi = f.CARBONYL_TYPICAL_REVIEWED
    Form = create_model(
        "CarbonylRange",
        use_automatic_range=(bool, Field(default=False, description=f"Keep the automatic range {lo:.0f} to {hi:.0f}")),
        carbonyl_min=(float, Field(default=tlo, description="Carbonyl range lower limit (1/cm)")),
        carbonyl_max=(float, Field(default=thi, description="Carbonyl range upper limit (1/cm)")),
    )
    message = (f"{Path(file_path).name}: the automatic carbonyl integration range is {lo:.0f} to {hi:.0f} 1/cm, "
               f"wider than usual. Keep it, or enter the range to use. Defaults shown are the median range saved "
               f"after review in FHWA's example data.")
    try:
        answer = await ctx.elicit(message, schema=Form)
    except Exception:
        r["form"] = "This app does not support forms; ask the user the suggested_question in chat."
        return r
    if answer.action == "accept" and not answer.data.use_automatic_range:
        r2 = f.analyze_file(file_path, carbonyl_range=[answer.data.carbonyl_min, answer.data.carbonyl_max], **kw)
        r2["form"] = (f"User set the carbonyl range to {answer.data.carbonyl_min:g} to "
                      f"{answer.data.carbonyl_max:g} 1/cm.")
        r2.pop("suggested_question", None)
        return r2
    if answer.action == "accept":
        r["form"] = "User kept the automatic carbonyl range."
        r.pop("suggested_question", None)
    elif answer.action == "decline":
        r["form"] = "User declined to change the range; the automatic range was kept."
        r.pop("suggested_question", None)
    else:  # cancelled or dismissed: nothing decided, so the question still stands
        r["form"] = "The form was dismissed without an answer; ask the user the suggested_question in chat."
    return r


@mcp.tool()
def analyze_ftir_folder(folder: str, pattern: str = "*.dpt") -> dict:
    """Run the AutoFTIR automatic pipeline on every spectrum in a folder; one compact row per file."""
    f = _mod("ftir")
    rows, errors = [], []
    files = sorted(glob.glob(str(Path(folder).expanduser() / pattern)))
    for p in files:
        try:
            r = f.analyze_file(p, predict_rheology=True, detect_sbs=True)
            d, i, rh = r.get("deconvolution") or {}, r.get("integration") or {}, r.get("rheology_prediction") or {}
            rows.append({"file": Path(p).name, "ICO_deconv": d.get("ICO"), "ISO_deconv": d.get("ISO"),
                         "ICO_integration": i.get("ICO_baseline"), "ISO_integration": i.get("ISO_baseline"),
                         "SBS_probability": (r.get("sbs_detection") or {}).get("probability_modified"),
                         "HTPG_pred": (rh.get("htpg") or {}).get("value"), "status": r["status"],
                         "review_flags": r["review_flags"]})
        except Exception as e:
            errors.append({"file": Path(p).name, "error": str(e)})
    return {"folder": str(Path(folder).resolve()), "n_files": len(files), "results": rows, "errors": errors}


@mcp.tool()
def query_ftir_database(db_path: str, bnumber: Optional[int] = None, lab_aging: Optional[str] = None,
                        include_outliers: bool = False) -> dict:
    """Read results stored in an AutoFTIR SQLite database, filtered by B-number and/or aging, with replicate
    statistics for deconvolution and integration ICO/ISO. Stored -1 values (deconvolution not completed) are
    reported in data_issues and left out of the statistics."""
    return _mod("ftir").db_query(db_path, bnumber, lab_aging, include_outliers)


# ---------------------------------------------------------------------------------------- Dynamic modulus (AutoDMCF)
@mcp.tool()
def analyze_dynamic_modulus(parent_folder: str, specimen_folders: Optional[list[str]] = None,
                            make_chart: bool = True, reference_temperature_C: float = 21.1,
                            exclude_temperatures_C: Optional[list[float]] = None) -> dict:
    """Build the dynamic modulus master curve with AutoDMCF from AMPT exports: parent_folder holds one sub-folder
    per specimen, each with one CSV per test temperature. Returns AASHTO T 342 data-quality warnings, shift
    factors, 2S2P1D and sigmoid models with fit quality, a |E*| and phase angle table at standard temperatures and
    frequencies (flagged when extrapolated), and a chart.

    Options: specimen_folders to include only some specimens (e.g. to leave out one with T 342 warnings),
    reference_temperature_C (AutoDMCF default 21.1), exclude_temperatures_C to leave out a test temperature."""
    return _mod("dmcf").analyze(parent_folder, specimen_folders, plot_dir=PLOT_DIR if make_chart else None,
                                reference_temperature_C=reference_temperature_C,
                                exclude_temperatures_C=exclude_temperatures_C)


# ------------------------------------------------------------------------------------------------------------ Reference
@mcp.tool()
def explain_outputs(test: str = "hamburg") -> str:
    """Plain-language reference for the outputs of 'hamburg', 'ftir' or 'dynamic_modulus'."""
    t = test.lower()
    if t.startswith("ham") or t == "hwtt":
        return ("rut_at_10k / rut_at_20k_mm: model rut depth at 10,000 / 20,000 passes (2PP: creep-phase power model). "
                "stripping_number: passes where the curve leaves the creep phase. SIP: stripping inflection point "
                "(creep and stripping tangents intersect); SIP_adjusted uses the tangent at 12.5 mm. LCSN / LCST: "
                "Yin et al. (2014) load cycles to stripping number / stripping life. Acceptance limits come from the "
                "agency specification.")
    if t.startswith("ftir"):
        return ("ICO / ISO: carbonyl and sulfoxide indices relative to the aliphatic band; they grow with oxidative "
                "aging. 'integration' values use automatic integration ranges (sensitive to range choice); "
                "'deconvolution' values come from Gaussian fitting and were within a few percent of reviewed values "
                "on FHWA's example data. SBS probability: chance that the binder is polymer modified. Rheology "
                "predictions are preliminary: HTPG for unaged/RTFO, LTPG and CTOD for PAV20 binders.")
    return ("|E*|: dynamic modulus (MPa); phase angle in degrees. 2S2P1D and sigmoid: master curve models at "
            "21.1 °C reference. Shift model: log aT = b1 (T - Tref)^2 + b2 (T - Tref). Data-quality warnings follow "
            "AASHTO T 342 limits (load and deformation standard error < 10%, deformation uniformity < 35%, phase "
            "uniformity < 3°). Values flagged 'extrapolated' lie outside the tested temperatures.")


def main():
    mcp.run()


if __name__ == "__main__":
    main()
