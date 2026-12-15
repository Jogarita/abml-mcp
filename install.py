"""
One-step setup for abml-mcp. Run it once from the abml-mcp folder:

    python install.py

It will:
  1. download FHWA's AutoHWTT, AutoFTIR and AutoDMCF into abml-mcp/fhwa-tools (or use copies already next to
     the abml-mcp folder);
  2. create a private Python environment in abml-mcp/.venv and install abml-mcp into it;
  3. add "abml-tools" to the Claude desktop app's settings (a backup of the settings file is kept).

Then fully quit the Claude desktop app and open it again. Running it again is safe: finished steps are skipped
or refreshed.

AI assistants running this for a user: use no options for the Claude desktop app. Add --claude-code only if the
user asked for Claude Code (it changes Claude Code's settings for all their projects). Afterwards, tell the user to
fully quit and reopen the Claude app, and that the files to analyze must be inside the folder Claude is working in
(the chat's project folder); files attached to a chat, or kept elsewhere, cannot be read.

Options:
  --claude-code      also register abml-tools with Claude Code (all projects); only when the user asks for it
  --no-claude        skip the Claude desktop app (for other AI apps; the settings to use are printed at the end)
  --config PATH      write to this Claude settings file instead of the usual one
  --charts PATH      folder for chart images (default: Documents/abml-charts in your user folder)
"""
from __future__ import annotations

import argparse
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
REPOS = {"AutoHWTT": "Main_GUI.py", "AutoFTIR": "Main_GUI.py", "AutoDMCF": "Alg01_Analyze_DM.py"}
WINDOWS = platform.system() == "Windows"


def step(msg: str) -> None:
    print(f"\n== {msg}")


def tools_dir() -> Path:
    """Where the FHWA tools live: existing copies next to abml-mcp (developer layout), else abml-mcp/fhwa-tools."""
    if all((PARENT / n / m).exists() for n, m in REPOS.items()):
        return PARENT
    return HERE / "fhwa-tools"


def download_repos(where: Path) -> None:
    step("1/3  FHWA tools (AutoHWTT, AutoFTIR, AutoDMCF)")
    where.mkdir(parents=True, exist_ok=True)
    for name, marker in REPOS.items():
        dest = where / name
        if (dest / marker).exists():
            print(f"   {name}: already in {dest}")
            continue
        url = f"https://github.com/TFHRC-ABML/{name}/archive/refs/heads/main.zip"
        print(f"   {name}: downloading from github.com/TFHRC-ABML/{name} ...")
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            top = z.namelist()[0].split("/")[0]  # e.g. AutoHWTT-main
            z.extractall(where)
        if dest.exists():  # a partial copy from an interrupted run
            shutil.rmtree(dest)
        shutil.move(str(where / top), str(dest))
        print(f"   {name}: saved to {dest}")


def venv_python() -> Path:
    return HERE / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def install_package(repos: Path) -> Path:
    step("2/3  Python environment and abml-mcp (a few minutes the first time)")
    py = venv_python()
    if not py.exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(HERE / ".venv")])
    subprocess.check_call([str(py), "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
    # a regular (not editable) install; run install.py again after updating abml-mcp
    subprocess.check_call([str(py), "-m", "pip", "install", "--quiet", "--upgrade", str(HERE)])
    env = dict(os.environ, ABML_REPOS=str(repos))
    check = ("from abml_mcp._common import find_repo; "
             "[find_repo(n, m) for n, m in [('AutoHWTT', 'Main_GUI.py'), ('AutoFTIR', 'Main_GUI.py'), "
             "('AutoDMCF', 'Alg01_Analyze_DM.py')]]; import abml_mcp.server")
    subprocess.check_call([str(py), "-c", check], env=env, cwd=str(Path.home()))
    print(f"   installed; server check passed")
    return py


def claude_config_path() -> Path:
    if WINDOWS:
        appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        candidates = [appdata / "Claude"]
        candidates += [p / "LocalCache/Roaming/Claude" for p in (local / "Packages").glob("Claude_*")]
    elif platform.system() == "Darwin":
        candidates = [Path.home() / "Library/Application Support/Claude"]
    else:
        candidates = [Path.home() / ".config/Claude"]
    for c in candidates:  # use the settings file the app already has, if any
        if (c / "claude_desktop_config.json").exists():
            return c / "claude_desktop_config.json"
    for c in candidates:
        if c.exists():
            return c / "claude_desktop_config.json"
    return candidates[0] / "claude_desktop_config.json"


def server_entry(py: Path, repos: Path, charts: Path) -> dict:
    return {"command": py.as_posix(), "args": ["-m", "abml_mcp.server"],
            "env": {"ABML_REPOS": repos.as_posix(), "ABML_PLOT_DIR": charts.as_posix()}}


def add_to_claude_code(entry: dict) -> None:
    step("Claude Code")
    exe = shutil.which("claude")
    if not exe:
        print("   Claude Code ('claude') was not found; skipped.")
        return
    subprocess.run([exe, "mcp", "remove", "abml-tools", "--scope", "user"], capture_output=True)
    subprocess.check_call([exe, "mcp", "add-json", "abml-tools", json.dumps({"type": "stdio", **entry}),
                           "--scope", "user"])
    print("   registered abml-tools for all Claude Code projects (start a new Claude Code session to use it)")


def add_to_claude(entry: dict, cfg: Path) -> None:
    step("3/3  Claude desktop app settings")
    data = {}
    if cfg.exists():
        text = cfg.read_text(encoding="utf-8").strip()
        data = json.loads(text) if text else {}
        backup = cfg.with_name("claude_desktop_config.before-abml.json")
        shutil.copy2(cfg, backup)
        print(f"   backup of your settings: {backup}")
    else:
        cfg.parent.mkdir(parents=True, exist_ok=True)
    data.setdefault("mcpServers", {})["abml-tools"] = entry
    cfg.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    json.loads(cfg.read_text(encoding="utf-8"))  # still valid
    print(f"   added abml-tools to {cfg}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-claude", action="store_true")
    ap.add_argument("--claude-code", action="store_true")
    ap.add_argument("--config", default=None)
    ap.add_argument("--charts", default=str(Path.home() / "Documents" / "abml-charts"))
    a = ap.parse_args()
    if sys.version_info < (3, 10):
        sys.exit(f"Python 3.10 or newer is needed; this is {platform.python_version()}. Install it from python.org.")

    repos = tools_dir()
    download_repos(repos)
    py = install_package(repos)
    charts = Path(a.charts).expanduser()
    charts.mkdir(parents=True, exist_ok=True)
    entry = server_entry(py, repos, charts)
    if a.claude_code:
        add_to_claude_code(entry)
    if a.no_claude:
        step("Settings for your AI app (MCP server)")
        print(json.dumps({"abml-tools": entry}, indent=2))
        print("\nDone.")
    else:
        add_to_claude(entry, Path(a.config) if a.config else claude_config_path())
        print("\nDone. Fully quit the Claude desktop app (on Windows: right-click the Claude icon near the clock,")
        print("then Quit), open it again, and start a new chat. Charts will be saved in:", charts)
        print("To check it is connected: Settings -> Plugins in Claude should list abml-tools under Connectors.")
        print("IMPORTANT: the files to analyze must be inside the folder Claude is working in (the chat's project")
        print("folder). Copy them there, then name them in the chat. Files attached to the chat, or kept elsewhere")
        print("on the computer, cannot be read.")


if __name__ == "__main__":
    main()
