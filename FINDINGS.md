# Notes from testing AutoHWTT, AutoFTIR and AutoDMCF headless

Josue Garita, December 2026. Tested against the public repositories (AutoHWTT and AutoFTIR as of their latest
commits, AutoDMCF commit c890322) and the example data they ship. Scripts to reproduce every number are in this
repository (`validate_hwtt.py`, `validate_ftir.py`, `test_dmcf_synthetic.py`). Offered as feedback; happy to
send pull requests for any of the small fixes.

## Summary

| Tool | Result |
|---|---|
| AutoHWTT | Re-running all 83 non-outlier tests in `PTF5_DB_New.db` reproduces the stored results exactly (rut depth at 20k, SN, LCSN identical; SIP within 0.01% because it is stored rounded). |
| AutoFTIR | Stored indices are 100% reproducible from the stored ranges and Gaussians. The automatic first pass differs from the reviewed values mainly in the integration ICO; the deconvolution ICO is robust (median 1.4% from reviewed). |
| AutoDMCF | On synthetic AMPT files with known 2S2P1D parameters, the 2S2P1D master curve is recovered within about 1% and the AASHTO T 342 check catches a planted violation. The sigmoid fit stops before converging. |

## AutoHWTT

1. **Legacy records and default settings.** Records saved before the "offset first point" and "guide 2PP" options
   existed have empty `IsOffset` / `Is2PPGuided`. They reproduce exactly only when re-run with **no offset and no
   guidance**, while the GUI now defaults both to on. Re-analyzing an old record with today's defaults changes
   its results (for record 2: rut at 20k 3.343 to 3.320 mm, SIP 14,852 to 15,235). Filling the empty flags with
   0 in existing databases would make this explicit.
2. **Yin model run-to-run variation.** `differential_evolution` in `Alg03_HWTT_Analysis_Functions.py` (lines
   430, 456) has no `seed`, so Yin rut depth at 20k varies by up to about 0.2% between runs. Passing `seed=` would
   make results repeatable.

## AutoFTIR

1. **Pre-processing changed over time.** With the current code, only the 27 newest records (ids 330 to 356)
   reproduce their stored pre-processed spectra; for the rest the normalization coefficient differs by a median of
   6.8%. Storing the AutoFTIR version with each record would let users know which code produced it.
2. **Automatic integration ranges vs reviewed ranges.** On those 26 non-outlier records, the automatic
   integration ICO differs from the saved (reviewed) value by a median of 19% (max 53%); in 5 records the
   automatic carbonyl range extends outside about 1650 to 1760 1/cm (e.g. 1641 to 1815). The automatic aliphatic
   upper limit is 1495 where nearly all saved records use 1505. The deconvolution ICO is much steadier: median
   1.4%, 90th percentile 4.4% from the saved values. Useful to know for any unattended use.
3. **NumPy compatibility.** The pinned environment (Python 3.8, NumPy 1.24) works, but with current NumPy:
   * `np.trapz` was removed in NumPy 2.4 (`np.trapezoid` since 2.0): `Sub04_FTIR_Analysis_Functions.py` lines
     196, 270, 295, 402, 506, 602, and `Sub06_FTIR_RevisePage.py`.
   * `MovingAvg_Bound_Modify` line 776: when no point passes the 1% test, `RemoveIndex` stays an empty array and
     `if RemoveIndex != 0` raises in newer NumPy (older NumPy silently evaluated it as False). Line 784
     (`[0][0]`) raises IndexError in any version when no point passes. In the GUI these are caught and the
     carbonyl range falls back to 1670 to 1690. This affects 3 example spectra (ids 263, 295, 297).
4. **Docs vs code.** README and the `Normalization_Method_B` docstring say the normalizing peak is taken in 600 to
   1800 1/cm; the code uses 1300 to 1600. Same result on the example data (the aliphatic peak governs), but worth
   aligning.

## AutoDMCF (dynamic modulus)

1. **Sigmoid fit does not converge.** `Fit_2S2P1D_Sigmoid_Models` (line 568) calls Nelder-Mead with default
   iteration limits. On the synthetic data the sigmoid ends at a mean absolute log10 error of 0.060 (|E*| off by
   10 to 13% at 21.1 °C, 1 and 0.1 Hz); continuing from the same solution with `options={'maxiter': 20000,
   'maxfev': 20000}` reaches 0.009 (about 2%). The 2S2P1D fit is fine.
2. **Metric label.** The sigmoid `MALE_Estar` (line 572) is a mean absolute error in MPa, while the 2S2P1D one is in
   log10 units; the same key holds two different measures.
3. **Repeatability.** The 2S2P1D restart loop (line 469) draws unseeded random starting points.
4. **Small items.** Warning text "Phase Angle Uniformity > 3%" (line 197) is in degrees; the `__main__` example
   passes CSV file names where `Analyze_DM` expects specimen folders; no example data in the repo;
   `Alg02_Analyze_CF.py` does not yet compute C vs S or Nf (expected, since it is in development).

## What the AI-agent layer adds

The MCP server in this repository lets any agent (Claude, Codex, Copilot, local models) call these tools by name:
analyze a file or a folder, query an existing database with replicate statistics, re-run a stored record as an
audit, and build a dynamic modulus master curve. Results carry review flags (e.g. wide automatic carbonyl range,
sigmoid much worse than 2S2P1D, T 342 warnings) so the agent hands questionable cases to a person instead of
reporting them as final. No FHWA analysis code is modified or reimplemented.

How well an agent actually uses the tools is measured by 26 graded cases in `evals/` (expected values computed with
FHWA's code). In the published run all 26 passed: the right tool and settings were used, numbers matched FHWA's
results, the agent asked about the wide carbonyl range and the T 342 warning before going on, and it did not invent
agency limits, fatigue results or CT index values. See `evals/RESULTS.md`.
