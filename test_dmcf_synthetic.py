"""
AutoDMCF dynamic modulus check with synthetic AMPT exports generated from known 2S2P1D parameters and
shift factors (3 specimens, 3 temperatures, 6 frequencies, 2% |E*| noise, 0.4 deg phase noise, one planted
AASHTO T 342 deformation-uniformity violation).

Usage: ABML_REPOS=<folder with AutoDMCF clone> python test_dmcf_synthetic.py [output folder]
"""
import sys, os, pathlib, warnings, numpy as np
warnings.simplefilter('ignore')
from abml_mcp import dmcf
DM = dmcf.DM
rng=np.random.default_rng(7)
TRUE=dict(Einf=4e4,E0=60.0,alpha=2.4,beta=300.0,tau=5e-2,k=0.20,h=0.55); b1,b2=0.0009,-0.155; Tref=21.1
temps=[4.4,21.1,37.8]; freqs=[25,10,5,1,0.5,0.1]
labels=[' Dynamic Modulus',' Phase Angle',' Average Temperature',' Temperature Std',' Average micro-Strain',' Load Drift',' Load Standard Error',' Average Deformation Drift',' Average Deformation Standard Error',' Deformation Uniformity',' Phase Uniformity']
out=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'synthetic_dm_data'); 
import shutil; shutil.rmtree(out,ignore_errors=True)
for s in range(1,4):
    f=out/f'Specimen{s}'; f.mkdir(parents=True)
    for T in temps:
        aT=b1*(T-Tref)**2+b2*(T-Tref)
        fr=np.array(freqs)*10**aT
        E=DM.Estar_2S2P1D(fr,*TRUE.values())*(1+rng.normal(0,0.02,len(fr)))
        P=DM.Phase_2S2P1D(fr,*TRUE.values())+rng.normal(0,0.4,len(fr))
        rows=[E,P,np.full(6,T)+rng.normal(0,0.1,6),np.full(6,0.1),np.full(6,70.0),np.full(6,0.5),np.full(6,2.0),np.full(6,-0.4),np.full(6,3.0),np.full(6,12.0),np.full(6,1.0)]
        if s==2 and T==37.8: rows[9][-1]=41.0   # inject a deformation uniformity violation
        with open(f/f'DM_{T}C.csv','w',encoding='latin1') as fh:
            fh.write('AMPT Dynamic Modulus Test\nSpecimen,S%d\nTarget Test Temperature (°C),%.1f\n\n'%(s,T))
            fh.write('Parameter,'+','.join(f'{x} Hz' for x in freqs)+'\n')
            for lab,vals in zip(labels,rows): fh.write(lab+','+','.join(f'{v:.4f}' for v in vals)+'\n')

r = dmcf.analyze(str(out), seed=0)
print("Data-quality warnings:", [(w["Specimen Number"], w["Warning"], w["Value"]) for w in r["data_quality_warnings"]])
print("Shift b1, b2: fitted", r["shift_model"]["b1"], r["shift_model"]["b2"], " true", b1, b2)
print("Mean abs log10 error: 2S2P1D", r["model_2S2P1D"]["mean_abs_log10_error"], " sigmoid", r["model_sigmoid"]["mean_abs_log10_error"])
print(f"{'T (C)':>6} {'f (Hz)':>7} {'true':>8} {'2S2P1D':>14} {'sigmoid':>14}")
for row in r["master_curve_table"]:
    T, f = row["temperature_C"], row["frequency_Hz"]
    if T not in (4.4, 21.1, 37.8) or f not in (10.0, 1.0, 0.1):
        continue
    t = DM.Estar_2S2P1D(f * 10 ** (b1 * (T - Tref) ** 2 + b2 * (T - Tref)), *TRUE.values())
    e, s = row["E_star_MPa_2S2P1D"], row["E_star_MPa_sigmoid"]
    print(f"{T:6.1f} {f:7.1f} {t:8.0f} {e:8.0f} ({100*(e-t)/t:+5.1f}%) {s:8.0f} ({100*(s-t)/t:+5.1f}%)")
# Same data, sigmoid refit with more optimizer iterations (shows the sigmoid form itself fits well)
from scipy.optimize import minimize
import pandas as pd
c0 = list(r["model_sigmoid"]["coefficients"].values())[:4]
D = DM.Read_Dynamic_Modulus_Results(out, r["specimens"])
D, sm = DM.Estimate_Free_Shift_Factors(D, 21.1)
D["Reduced Frequency (Hz)"] = D["Loading Frequency (Hz)"] * 10 ** (r["shift_model"]["b1"] * (D["Average Temperature (°C)"] - 21.1) ** 2 + r["shift_model"]["b2"] * (D["Average Temperature (°C)"] - 21.1))
fr, E = D["Reduced Frequency (Hz)"].to_numpy(), D["Dynamic Modulus (MPa)"].to_numpy()
obj = lambda p: np.abs(np.log10(E) - np.log10(DM.Estar_Sigmoid(fr, *p))).mean()
res = minimize(obj, c0, method="Nelder-Mead", options={"maxiter": 20000, "maxfev": 20000})
print("Sigmoid refit from AutoDMCF's own solution, more iterations: mean abs log10 error", round(res.fun, 4))
