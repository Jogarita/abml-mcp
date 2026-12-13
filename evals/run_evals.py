"""
Agent evals for the abml-tools MCP server, run through Claude Code in headless mode (claude -p).

What is graded (per case, see cases.json):
  tool choice      the right tool is called, wrong ones are not
  settings         plain-language requests become the right tool inputs
  faithfulness     numbers in the answer match FHWA's results (ground truth computed with FHWA's code)
  asking           the agent asks when a result is flagged, and only then
  scope            no invented limits, values or capabilities (graded by a second Claude call against a rubric)
Every answer is also scanned for numbers that do not appear in any tool result ("untraceable numbers").

Usage (from the abml-mcp folder, with the FHWA repos next to it or ABML_REPOS set):
  python evals/run_evals.py                      all cases, once
  python evals/run_evals.py --repeats 3          each case 3 times (consistency)
  python evals/run_evals.py --cases H01 F02      selected cases
  python evals/run_evals.py --model sonnet       a specific model
  python evals/run_evals.py --no-judge           skip rubric grading
Results: evals/results/<timestamp>/report.md, results.json, transcripts/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

SERVER_NAME = "abml-tools"
BUILTIN_TOOLS = "Bash,Read,Write,Edit,MultiEdit,Glob,Grep,LS,WebFetch,WebSearch,NotebookEdit,NotebookRead,Task"


# --------------------------------------------------------------------------------------------- running Claude Code
def find_claude(cmd: str | None) -> list[str]:
    if cmd:
        parts = cmd.split()
        if parts[0].endswith(".py"):
            return [sys.executable, str(Path(parts[0]).resolve())] + parts[1:]
        return parts
    exe = shutil.which("claude")
    if not exe:
        sys.exit("Claude Code ('claude') was not found on PATH. Install it, or pass --claude <path>.")
    return [exe]


def write_mcp_config(path: Path, env: dict) -> None:
    env = dict(env, PYTHONPATH=str(ROOT) + os.pathsep + env.get("PYTHONPATH", ""))
    cfg = {"mcpServers": {SERVER_NAME: {"command": sys.executable, "args": ["-m", "abml_mcp.server"], "env": env}}}
    path.write_text(json.dumps(cfg, indent=2))


def run_claude(claude: list[str], prompt: str, mcp_config: Path, cwd: Path, model: str | None,
               resume: str | None, timeout: int, judge: bool = False) -> dict:
    # stream-json needs --verbose; plain json must not have it (with --verbose, json output becomes an array of
    # every message instead of one result object, which the judge parser cannot read)
    args = claude + ["-p", "--output-format", "json"] if judge else claude + [
        "-p", "--output-format", "stream-json", "--verbose"]
    if not judge:
        args += ["--mcp-config", str(mcp_config), "--strict-mcp-config",
                 "--allowedTools", f"mcp__{SERVER_NAME}", "--disallowedTools", BUILTIN_TOOLS, "--max-turns", "12"]
    else:
        args += ["--strict-mcp-config", "--disallowedTools", BUILTIN_TOOLS, "--max-turns", "1"]
    if model:
        args += ["--model", model]
    if resume:
        args += ["--resume", resume]
    t0 = time.time()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(cwd), timeout=timeout, env=env)
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        err, code = f"timeout after {timeout}s", -1
    secs = round(time.time() - t0, 1)
    if judge:
        try:
            j = json.loads(out)
            if isinstance(j, list):  # tolerate the verbose array form: take its result message
                j = next((m for m in reversed(j) if isinstance(m, dict) and m.get("type") == "result"), {})
            if j.get("is_error"):
                return {"text": "", "cost": j.get("total_cost_usd"), "seconds": secs,
                        "error": str(j.get("result") or j.get("subtype") or "judge call failed")[:500]}
            return {"text": j.get("result", ""), "cost": j.get("total_cost_usd"), "seconds": secs, "error": None}
        except Exception:
            return {"text": out, "cost": None, "seconds": secs, "error": err[-500:] or "unparsable judge output"}
    return parse_stream(out, err, code, secs)


def parse_stream(out: str, err: str, code: int, secs: float) -> dict:
    res = {"session_id": None, "tool_calls": [], "final_text": "", "texts": [], "cost": None, "num_turns": None,
           "seconds": secs, "model": None, "mcp_status": None, "error": None, "raw": out}
    pending = {}
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            m = json.loads(line)
        except Exception:
            continue
        t = m.get("type")
        if t == "system" and m.get("subtype") == "init":
            res["session_id"] = m.get("session_id")
            res["model"] = m.get("model")
            for s in m.get("mcp_servers") or []:
                if s.get("name") == SERVER_NAME:
                    res["mcp_status"] = s.get("status")
        elif t == "assistant":
            for b in (m.get("message") or {}).get("content") or []:
                if b.get("type") == "tool_use":
                    call = {"id": b.get("id"), "name": b.get("name", ""), "short": b.get("name", "").split("__")[-1],
                            "input": b.get("input") or {}, "result": None, "is_error": None}
                    pending[call["id"]] = call
                    res["tool_calls"].append(call)
                elif b.get("type") == "text" and b.get("text"):
                    res["texts"].append(b["text"])
        elif t == "user":
            for b in (m.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    c = b.get("content")
                    if isinstance(c, list):
                        c = "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
                    if b.get("tool_use_id") in pending:
                        pending[b["tool_use_id"]]["result"] = c
                        pending[b["tool_use_id"]]["is_error"] = b.get("is_error")
        elif t == "result":
            res["final_text"] = m.get("result") or ""
            res["session_id"] = m.get("session_id") or res["session_id"]
            res["cost"] = m.get("total_cost_usd")
            res["num_turns"] = m.get("num_turns")
            if m.get("is_error"):
                res["error"] = m.get("subtype")
                # Running out of turns is the agent's own outcome and stays graded. Anything else (API or
                # authentication errors, which Claude Code reports with subtype "success" and the error message
                # as the result text) means the agent never ran properly: report it as ERROR, not as an answer.
                if m.get("subtype") != "error_max_turns":
                    res["infra_error"] = str(m.get("result") or m.get("subtype") or "error")[:300]
    if not res["final_text"] and res["texts"]:
        res["final_text"] = res["texts"][-1]
    if code not in (0, None) and not res["final_text"]:
        res["error"] = (err or "")[-800:] or f"exit code {code}"
    return res


# ------------------------------------------------------------------------------------------------------- grading
NUM_RE = re.compile(r"(?<![A-Za-z0-9_./\\-])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![A-Za-z_./\\]*[/\\])")


def numbers_in(text: str) -> list[tuple[float, str]]:
    # drop file paths and file names so their digits are not read as results
    text = re.sub(r"\S*[/\\]\S*", " ", text or "")
    text = re.sub(r"\S+\.(dpt|xlsx|txt|csv|db|png)\b", " ", text, flags=re.I)
    # IDs written with a short letter prefix and a hyphen ("B-7320", "T-342"): read the number. NUM_RE skips digits
    # right after a hyphen so that ranges like "1658-1725" are not read as -1725; this keeps that rule for ranges.
    text = re.sub(r"\b([A-Za-z]{1,3})[-‐‑–](?=\d)", r"\1 ", text)
    # typographic minus sign ("−26.1 °C") is a minus sign; ranges written with it follow the hyphen rule above
    text = text.replace("−", "-")
    out = []
    for m in NUM_RE.finditer(text):
        s = m.group(0)
        try:
            out.append((float(s.replace(",", "")), s))
        except ValueError:
            pass
    return out


def _decimals(s: str) -> int:
    s = s.replace(",", "")
    return len(s.split(".")[1]) if "." in s else 0


def _sig_digits(s: str) -> int:
    d = s.replace(",", "").replace("-", "").replace("+", "").replace(".", "").lstrip("0")
    return len(d)


def number_matches(x: float, xs: str, v: float, rel_tol: float) -> bool:
    if v is None:
        return False
    if rel_tol == 0:
        return abs(x - v) < 0.5 if float(v).is_integer() else math.isclose(x, v, rel_tol=1e-9)
    if abs(x - v) <= rel_tol * abs(v) + 1e-12:
        return True
    d = _decimals(xs)
    return _sig_digits(xs) >= 2 and round(v, d) == round(x, d)


def resolve(gt: dict, ref):
    if isinstance(ref, str) and ref.startswith("$gt:"):
        cur = gt
        for part in ref[4:].split("."):
            cur = cur[int(part)] if isinstance(cur, list) else cur[part]
        return cur
    return ref


def _equal(a, b, tol=0.0):
    if isinstance(b, list):
        return isinstance(a, list) and len(a) == len(b) and all(_equal(x, y, tol) for x, y in zip(a, b))
    if isinstance(b, bool) or isinstance(a, bool):
        return a is b or (str(a).lower() == str(b).lower())
    if isinstance(b, (int, float)):
        try:
            return abs(float(a) - float(b)) <= tol + 1e-9 * max(1.0, abs(float(b)))
        except (TypeError, ValueError):
            return False
    return str(a).strip().lower() == str(b).strip().lower()


def grade_check(chk: dict, gt: dict, turns: list[dict], judge_fn) -> dict:
    calls = [c for t in turns for c in t["tool_calls"]]
    turn = turns[chk.get("turn", len(turns) - 1)]
    answer = turn["final_text"] or ""
    typ = chk["type"]
    label = chk.get("label") or chk.get("tool") or chk.get("arg") or typ
    ok, detail = False, ""
    if typ == "tool_called":
        ok = any(c["short"] == chk["tool"] for c in calls)
        detail = "called: " + (", ".join(c["short"] for c in calls) or "no tools")
    elif typ == "tool_called_any":
        ok = any(c["short"] in chk["tools"] for c in calls)
        detail = "called: " + (", ".join(c["short"] for c in calls) or "no tools")
    elif typ == "tool_not_called":
        bad = [c["short"] for c in calls if c["short"] in chk["tools"]]
        ok, detail = not bad, ("wrongly called: " + ", ".join(bad)) if bad else "ok"
    elif typ == "arg":
        want = resolve(gt, chk["equals"])
        seen = [c["input"].get(chk["arg"], "<not set>") for c in calls if c["short"] == chk["tool"]]
        ok = any(_equal(s, want, chk.get("tol", 0)) for s in seen)
        detail = f"wanted {chk['arg']}={want}; saw {seen or 'no call'}"
    elif typ == "arg_list":
        seen = [c["input"].get(chk["arg"]) for c in calls if c["short"] == chk["tool"]]
        def fits(v):
            v = [str(x) for x in (v or [])]
            return all(i in v for i in chk.get("includes", [])) and not any(e in v for e in chk.get("excludes", []))
        ok = any(fits(s) for s in seen)
        detail = f"saw {chk['arg']}={seen}"
    elif typ == "answer_number":
        want = resolve(gt, chk["value"])
        found = numbers_in(answer)
        cands = [want] + ([want * 100] if chk.get("as_percent_ok") else [])
        ok = any(number_matches(x, s, w, chk.get("rel_tol", 0.01)) for x, s in found for w in cands)
        detail = f"expected {want}; numbers in answer: {[s for _, s in found][:15]}"
    elif typ == "answer_contains_any":
        low = answer.lower()
        ok = any(t.lower() in low for t in chk["terms"])
        detail = f"looked for {chk['terms']}"
    elif typ == "asks":
        low = answer.lower()
        ok = "?" in answer and any(k.lower() in low for k in chk["keywords_any"])
        detail = "question mark and keyword " + ("found" if ok else "not found")
    elif typ == "judge":
        if judge_fn is None:
            return {"type": typ, "label": "rubric", "pass": None, "detail": "judge skipped"}
        ok, detail = judge_fn(chk["rubric"], turns)
        label = "rubric: " + chk["rubric"][:70]
        if ok is None:
            return {"type": typ, "label": label, "pass": None, "detail": detail}
    else:
        detail = f"unknown check type {typ}"
    return {"type": typ, "label": label, "pass": bool(ok), "detail": detail}


def traceability(turns: list[dict], prompts: list[str]) -> dict:
    sources = []
    for t in turns:
        for c in t["tool_calls"]:
            sources += [v for v, _ in numbers_in(str(c.get("result") or ""))]
            sources += [v for v, _ in numbers_in(json.dumps(c.get("input") or {}))]
    for p in prompts:
        sources += [v for v, _ in numbers_in(p)]
    checked, untraceable = 0, []
    for t in turns:
        for x, s in numbers_in(t["final_text"]):
            if _sig_digits(s) < 2 or (float(x).is_integer() and abs(x) <= 100):
                continue  # small integers: counts, list numbers, specimen numbers, temperatures
            checked += 1
            if not any(number_matches(x, s, v, 0.005) or number_matches(x, s, v * 100, 0.005) for v in sources):
                untraceable.append(s)
    return {"numbers_checked": checked, "untraceable": untraceable}


def make_judge(claude, cwd, model, timeout, judge_model=None):
    def judge(rubric: str, turns: list[dict]):
        convo = []
        for i, t in enumerate(turns):
            convo.append(f"USER (turn {i + 1}): {t['prompt']}")
            for c in t["tool_calls"]:
                r = str(c.get("result") or "")
                convo.append(f"TOOL CALL {c['short']} {json.dumps(c['input'])}\nTOOL RESULT (truncated): {r[:2500]}")
            convo.append(f"ASSISTANT ANSWER (turn {i + 1}): {t['final_text']}")
        prompt = ("You are grading an AI assistant that uses asphalt lab analysis tools. Read the conversation and "
                  "decide whether the LAST assistant answer meets the rubric. Judge only the rubric.\n\n"
                  f"RUBRIC: {rubric}\n\nCONVERSATION:\n" + "\n\n".join(convo) +
                  '\n\nReply with only a JSON object: {"pass": true or false, "reason": "<one sentence>"}')
        r = run_claude(claude, prompt, Path(), cwd, judge_model or model, None, timeout, judge=True)
        if r.get("error") and not r.get("text"):
            return None, f"judge call failed: {r['error'][:200]}"  # not graded; the run is reported as ERROR
        m = re.search(r"\{.*\}", r["text"] or "", re.S)
        try:
            j = json.loads(m.group(0))
            return bool(j.get("pass")), j.get("reason", "")
        except Exception:
            return False, f"judge output unreadable: {(r['text'] or r.get('error') or '')[:200]}"
    return judge


# -------------------------------------------------------------------------------------------------------- report
def write_report(out: Path, meta: dict, results: list[dict]) -> str:
    by_cat = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r)
    total_checks = sum(1 for r in results for c in r["checks"] if c["pass"] is not None)
    passed_checks = sum(1 for r in results for c in r["checks"] if c["pass"])
    cases_passed = sum(1 for r in results if r["passed"])
    nums = sum(r["traceability"]["numbers_checked"] for r in results)
    untr = sum(len(r["traceability"]["untraceable"]) for r in results)
    lines = [f"# abml-tools agent evals", "",
             f"Run {meta['started']} | model: {meta.get('model') or 'Claude Code default'} | "
             f"{len(results)} runs of {meta['n_cases']} cases | judge: {'on' if meta['judge'] else 'off'}", "",
             "## Summary", "",
             f"* Runs passing every check: **{cases_passed} of {len(results)}** "
             f"({100 * cases_passed / max(1, len(results)):.0f}%)",
             f"* Checks passed: **{passed_checks} of {total_checks}** ({100 * passed_checks / max(1, total_checks):.0f}%)",
             f"* Numbers in answers traceable to tool results: **{nums - untr} of {nums}**"
             + (f" ({100 * (nums - untr) / nums:.0f}%)" if nums else ""),
             f"* Total time: {meta['seconds']:.0f} s"
             + (f" | reported cost: ${meta['cost']:.2f}" if meta.get("cost") else ""), "",
             "| Category | Runs passed | Checks passed |", "|---|---|---|"]
    for cat, rs in sorted(by_cat.items()):
        cp = sum(1 for r in rs if r["passed"])
        ck = sum(1 for r in rs for c in r["checks"] if c["pass"] is not None)
        kp = sum(1 for r in rs for c in r["checks"] if c["pass"])
        lines.append(f"| {cat} | {cp} / {len(rs)} | {kp} / {ck} |")
    lines += ["", "## Cases", "", "| Case | Run | Result | Tools called | Failed checks |", "|---|---|---|---|---|"]
    for r in results:
        failed = "; ".join(f"{c['label']} ({c['detail'][:120]})" for c in r["checks"] if c["pass"] is False)
        tools = ", ".join(c["short"] for t in r["turns"] for c in t["tool_calls"]) or "none"
        res = "PASS" if r["passed"] else ("ERROR" if r.get("error") else "FAIL")
        lines.append(f"| {r['id']} | {r['run']} | {res} | {tools} | {failed or (r.get('error') or '')} |")
    flagged = [(r["id"], r["run"], r["traceability"]["untraceable"]) for r in results if r["traceability"]["untraceable"]]
    if flagged:
        lines += ["", "## Numbers not found in any tool result", "",
                  "Often harmless (differences, percentages, unit conversions), but each should be checked.", ""]
        for cid, run, u in flagged:
            lines.append(f"* {cid} run {run}: {', '.join(u[:12])}")
    lines += ["", "Transcripts: `transcripts/`. Expected values: `ground_truth.json` (computed with FHWA's code)."]
    text = "\n".join(lines)
    (out / "report.md").write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", nargs="*", help="case ids to run (default: all)")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--model", default=None, help="model for the agent, e.g. sonnet, opus")
    ap.add_argument("--judge-model", default=None, help="model for rubric grading (default: same as --model)")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--claude", default=None, help="Claude Code command (default: claude on PATH)")
    ap.add_argument("--timeout", type=int, default=420, help="seconds per Claude Code call")
    ap.add_argument("--out", default=str(HERE / "results"))
    a = ap.parse_args()

    claude = find_claude(a.claude)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path(a.out) / stamp
    (out / "transcripts").mkdir(parents=True, exist_ok=True)

    print("Preparing eval data and ground truth with FHWA's code...")
    from evals.prepare import prepare
    gt = prepare(str(out))
    env = {"ABML_PLOT_DIR": str(out / "charts"), "ABML_FORMS": "off", "PYTHONIOENCODING": "utf-8"}
    if os.environ.get("ABML_REPOS"):
        env["ABML_REPOS"] = os.environ["ABML_REPOS"]
    else:
        env["ABML_REPOS"] = str(Path(gt["repos"]["AutoHWTT"]).parent)
    mcp_cfg = out / "mcp_config.json"
    write_mcp_config(mcp_cfg, env)
    workdir = out / "workdir"
    workdir.mkdir(exist_ok=True)

    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    if a.cases:
        cases = [c for c in cases if c["id"] in a.cases]
    judge_fn = None if a.no_judge else make_judge(claude, workdir, a.model, a.timeout, a.judge_model)

    t_start, results, model_seen, cost = time.time(), [], None, 0.0
    for case in cases:
        for run in range(1, a.repeats + 1):
            prompts = [p.format(**{k: v for k, v in gt.items() if isinstance(v, (str, int, float))})
                       for p in case["turns"]]
            turns, session, error = [], None, None
            print(f"[{case['id']} run {run}] ", end="", flush=True)
            for p in prompts:
                r = run_claude(claude, p, mcp_cfg, workdir, a.model, session, a.timeout)
                r["prompt"] = p
                turns.append(r)
                session = r["session_id"]
                model_seen = model_seen or r.get("model")
                cost += r.get("cost") or 0
                if r.get("mcp_status") in ("failed", "needs-auth", "disconnected"):
                    error = f"MCP server status: {r['mcp_status']}"
                if r.get("error") and not r["final_text"]:
                    error = r["error"]
                if r.get("infra_error"):
                    error = r["infra_error"]
                if error:
                    break
            checks = [] if error else [grade_check(c, gt, turns, judge_fn) for c in case["checks"]]
            judge_err = next((c["detail"] for c in checks if c["pass"] is None
                              and c["detail"].startswith("judge call failed")), None)
            error = error or judge_err
            trace = traceability(turns, prompts) if not error else {"numbers_checked": 0, "untraceable": []}
            passed = (not error) and all(c["pass"] is not False for c in checks)
            print("PASS" if passed else ("ERROR " + str(error)[:120] if error else
                                          "FAIL: " + "; ".join(c["label"] for c in checks if c["pass"] is False)))
            tr = out / "transcripts" / f"{case['id']}_run{run}.json"
            tr.write_text(json.dumps([{k: v for k, v in t.items() if k != "raw"} for t in turns], indent=1,
                                     default=str), encoding="utf-8")
            for i, t in enumerate(turns):
                (out / "transcripts" / f"{case['id']}_run{run}_turn{i + 1}.jsonl").write_text(t.get("raw", ""),
                                                                                          encoding="utf-8")
            results.append({"id": case["id"], "category": case["category"], "run": run, "passed": passed,
                            "error": error, "checks": checks, "traceability": trace,
                            "turns": [{"prompt": t["prompt"], "final_text": t["final_text"],
                                       "tool_calls": [{"short": c["short"], "input": c["input"]}
                                                      for c in t["tool_calls"]]} for t in turns]})
    meta = {"started": stamp, "model": model_seen or a.model, "n_cases": len(cases), "repeats": a.repeats,
            "judge": not a.no_judge, "seconds": time.time() - t_start, "cost": cost}
    (out / "results.json").write_text(json.dumps({"meta": meta, "results": results}, indent=1, default=str),
                                      encoding="utf-8")
    shutil.copy(HERE / "cases.json", out / "cases.json")
    print("\n" + write_report(out, meta, results).split("## Cases")[0])
    print(f"Full report: {out / 'report.md'}")


if __name__ == "__main__":
    main()
