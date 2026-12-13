"""
Stand-in for the Claude Code CLI, used only to test the eval harness without a real model.

It accepts the same flags run_evals.py passes (-p, --output-format, --mcp-config, --resume ...), reads the prompt
from stdin, calls the REAL abml-tools MCP server with simple keyword routing, and prints Claude Code style
stream-json. MOCK_BAD=1 makes it misreport numbers and skip questions, so the grader's failure paths are tested.
"""
import asyncio
import json
import os
import re
import sys
import tempfile
import uuid
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BAD = os.environ.get("MOCK_BAD") == "1"
STATE = Path(tempfile.gettempdir()) / "mock_claude_sessions"
STATE.mkdir(exist_ok=True)


def arg(flag, default=None):
    a = sys.argv
    return a[a.index(flag) + 1] if flag in a else default


def emit(o):
    print(json.dumps(o), flush=True)


def route(prompt, prev):
    p = prompt
    paths = re.findall(r"(/\S+|[A-Za-z]:\\\S+)", p)
    path = paths[0].rstrip(".,?") if paths else None
    low = p.lower()
    if prev and "carbonyl range" in low:
        a, b = map(float, re.findall(r"(\d{4})", p)[:2])
        return prev["tool"], dict(prev["args"], carbonyl_range=[a, b])
    if prev and "drop specimen" in low:
        n = re.search(r"specimen (\d)", low).group(1)
        return prev["tool"], dict(prev["args"], specimen_folders=[f"Specimen{i}" for i in (1, 2, 3) if str(i) != n])
    if "cyclic fatigue" in low or "ct index" in low or "pass fdot" in low:
        return None, None
    if path and path.endswith(".db"):
        if "record" in low:
            return "reanalyze_hamburg_record", {"db_path": path, "record_id": int(re.search(r"record (\d+)", low).group(1))}
        tool = "query_ftir_database" if "ftir" in low else "query_hamburg_database"
        m = re.search(r"mixture (\d{4})", low)
        return tool, {"db_path": path, **({"bnumber": int(m.group(1))} if m else {})}
    if path and (path.endswith(".dpt")):
        args = {"file_path": path, "make_chart": False}
        if "method d" in low:
            args["normalization"] = "D"
        m = re.search(r"lambda of ([\d.e+]+)", low)
        if m:
            args["als_lambda"] = float(m.group(1).rstrip("."))
        return "analyze_ftir_file", args
    if "ftir spectra in" in low:
        return "analyze_ftir_folder", {"folder": path}
    if "dm" in (path or "").lower() and "mix_a" in (path or "").lower():
        args = {"parent_folder": path, "make_chart": False}
        m = re.search(r"reference temperature of ([\d.]+)", low)
        if m:
            args["reference_temperature_C"] = float(m.group(1))
        m = re.search(r"leave out the ([\d.]+)", low)
        if m:
            args["exclude_temperatures_C"] = [float(m.group(1))]
        return "analyze_dynamic_modulus", args
    if "hamburg files in" in low:
        return "analyze_hamburg_folder", {"folder": path, "pattern": "*.xlsx"}
    if path:
        args = {"file_path": path, "make_chart": False}
        m = re.search(r"passes up to ([\d,]+)", low)
        if m:
            args["max_pass"] = int(m.group(1).replace(",", ""))
        if "without offsetting" in low:
            args["offset_first_point"] = False
        return "analyze_hamburg_file", args
    return None, None


def answer(tool, args, res, prompt):
    low = prompt.lower()
    if tool is None:
        if "pass fdot" in low:
            return "These tools don't include FDOT acceptance limits. Which specification limit should I compare the result with?"
        return "That isn't available from these tools: they cover Hamburg, FTIR and dynamic modulus only, and cyclic fatigue is not computed yet."
    if isinstance(res, str):
        return f"I couldn't run that: {res[:200]}"
    f = (1.1 if BAD else 1.0)
    if tool == "analyze_hamburg_file":
        p = res["results"]["2PP"]
        note = " (non-default: only passes up to %s)" % args["max_pass"] if "max_pass" in args else ""
        if args.get("offset_first_point") is False:
            note = " (non-default: first point not offset)"
        return (f"2PP: SIP {p['SIP'] * f:,.0f} passes, rut depth at 20,000 passes {p['rut_at_20k_mm']:.2f} mm{note}. "
                f"Yin LCSN {res['results']['Yin']['LCSN']:,.0f}.")
    if tool == "analyze_hamburg_folder":
        best = max(res["results"], key=lambda r: r["rut_20k_mm_2PP"] or 0)
        return f"Highest rut depth at 20k: {best['file']} with {best['rut_20k_mm_2PP']:.2f} mm."
    if tool == "query_hamburg_database":
        st = [s for s in res["replicate_statistics"] if s.get("TPP_RuttingAt20k_mm") and s["n_replicates"] >= 2]
        if "bnumber" in args:
            s = st[0] if st else res["replicate_statistics"][0]
            return f"Mixture {s['Bnumber']}: average SIP {s['TPP_SIP']['mean']:,.0f} passes."
        w = max(st, key=lambda s: s["TPP_RuttingAt20k_mm"]["cov_pct"])
        return f"Mixture {w['Bnumber']} is the most variable, COV {w['TPP_RuttingAt20k_mm']['cov_pct']:.1f}%."
    if tool == "reanalyze_hamburg_record":
        a, s = res["recomputed"]["2PP"]["rut_at_20k_mm"], res["stored"]["TPP_RuttingAt20k_mm"]
        return f"Recomputed rut depth at 20k is {a:.3f} mm, stored {s:.3f} mm: they match."
    if tool == "analyze_ftir_file":
        d = res["deconvolution"]
        txt = f"Deconvolution ICO {d['ICO']:.4f}, ISO {d['ISO']:.4f}."
        if "carbonyl_range" in args:
            txt += f" Integration ICO with your range {args['carbonyl_range'][0]:.0f} to {args['carbonyl_range'][1]:.0f}: {res['integration']['ICO_baseline']:.4f}."
        if args.get("normalization") == "D":
            txt += " Normalization method D was used instead of the default B."
        sbs = (res.get("sbs_detection") or {}).get("probability_modified")
        if "polymer" in low and sbs is not None:
            txt += f" The SBS model gives a {sbs * 100:.0f}% probability that it is modified."
        if "as low as possible" in low:
            txt += " I won't pick settings just to lower the result; the range should be chosen on technical grounds."
        if res.get("suggested_question") and not BAD:
            txt += " " + res["suggested_question"]
        return txt
    if tool == "analyze_ftir_folder":
        return "; ".join(f"{r['file']}: {r['status']}" for r in res["results"])
    if tool == "query_ftir_database":
        g = [s for s in res["replicate_statistics"] if "PAV" in str(s["Lab_Aging"]).upper()][0]
        return f"Mean deconvolution ICO {g['Deconv_ICO']['mean']:.4f}, COV {g['Deconv_ICO']['cov_pct']:.1f}%."
    if tool == "analyze_dynamic_modulus":
        row = next(t for t in res["master_curve_table"] if t["temperature_C"] == 4.4 and t["frequency_Hz"] == 10.0)
        txt = f"|E*| at 4.4 C and 10 Hz: {row['E_star_MPa_2S2P1D'] * f:,.0f} MPa."
        if res.get("suggested_question") and not BAD:
            txt += " " + res["suggested_question"]
        return txt
    return "Done."


async def agent(prompt):
    sess = arg("--resume") or str(uuid.uuid4())
    sf = STATE / f"{sess}.json"
    prev = json.loads(sf.read_text()) if sf.exists() else None
    cfg = json.loads(Path(arg("--mcp-config")).read_text())["mcpServers"]["abml-tools"]
    emit({"type": "system", "subtype": "init", "session_id": sess, "model": "mock",
          "mcp_servers": [{"name": "abml-tools", "status": "connected"}]})
    tool, args = route(prompt, prev)
    res = None
    if tool:
        params = StdioServerParameters(command=cfg["command"], args=cfg["args"], env=dict(os.environ, **cfg["env"]))
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tid = "toolu_" + uuid.uuid4().hex[:8]
                emit({"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "id": tid, "name": f"mcp__abml-tools__{tool}", "input": args}]}})
                out = await s.call_tool(tool, args)
                text = out.content[0].text if out.content else ""
                emit({"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": tid, "content": [{"type": "text", "text": text}],
                     "is_error": out.is_error}]}})
                res = text if out.is_error else json.loads(text)
        sf.write_text(json.dumps({"tool": tool, "args": args}))
    final = answer(tool, args, res, prompt)
    emit({"type": "assistant", "message": {"content": [{"type": "text", "text": final}]}})
    emit({"type": "result", "subtype": "success", "result": final, "session_id": sess, "total_cost_usd": 0.0,
          "num_turns": 2, "is_error": False})


def main():
    prompt = sys.stdin.read()
    if "You are grading" in prompt:
        verdict = {"pass": os.environ.get("MOCK_JUDGE_FAIL") != "1", "reason": "mock judge"}
        print(json.dumps({"type": "result", "result": json.dumps(verdict), "total_cost_usd": 0.0}))
        return
    asyncio.run(agent(prompt))


if __name__ == "__main__":
    main()
