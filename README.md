# abml-mcp

Let any AI agent run FHWA's open-source asphalt lab analysis tools, without their GUIs.

A [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server on top of three tools from the Asphalt
Binder and Mixture Laboratory (ABML) at FHWA's Turner-Fairbank Highway Research Center:

* [AutoHWTT](https://github.com/TFHRC-ABML/AutoHWTT): Hamburg Wheel Tracking Test analysis
* [AutoFTIR](https://github.com/TFHRC-ABML/AutoFTIR): binder FTIR oxidation indices, SBS detection, rheology prediction
* [AutoDMCF](https://github.com/TFHRC-ABML/AutoDMCF): AMPT dynamic modulus master curves

Any MCP client (Claude, Codex, Copilot, Cursor, a local model) can then handle requests like:

> "Analyze the Hamburg files for project 24-118 and tell me which wheels look off."
>
> "How do the carbonyl indices of these PAV binders compare across replicates?"
>
> "Build the |E*| master curve for these three specimens and give me values at 4.4, 21.1 and 37.8 °C."

**No FHWA analysis code is reimplemented or modified.** The server imports each tool's own functions, applies the
same pre-processing its GUI applies, and returns the results with review flags, so the agent hands doubtful cases
to a person.

## Quick start

**Easiest: ask Claude to install it.** In Claude Code (the **Code** tab of the Claude desktop app, on paid plans),
send:

> Install the abml-mcp tools from https://github.com/Jogarita/abml-mcp on this computer and connect them to my
> Claude desktop app. Tell me when it's done and what I need to do next.

Claude asks your permission before each step. When it is done, fully quit and reopen the Claude app.

**Or do it yourself:** with the [Claude desktop app](https://claude.ai/download) and
[Python](https://www.python.org/downloads/) 3.10+ installed, download this repository (green **Code** button,
**Download ZIP**), unzip it, run `python install.py` inside it, then fully quit and reopen Claude.

**Step-by-step guide for non-programmers: [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md).**

Works with the Claude desktop app and other apps that support local MCP servers (Claude Code, VS Code with GitHub
Copilot, Cursor). It does not work in browser or phone versions of Claude or ChatGPT, because the tools run on your
computer to read your files.

## Instructions for AI assistants installing abml-mcp

If a user asks you to install this, follow these steps exactly:

1. **Python 3.10+** must be available (`python --version`; on macOS `python3`). If it is missing, ask the user
   before installing it (Windows: `winget install -e --id Python.Python.3.12`; macOS: the installer from
   python.org). Git is optional.
2. **Location: the current working folder** (the folder the user opened you in). Run
   `git clone https://github.com/Jogarita/abml-mcp.git` there (or download and unzip
   `https://github.com/Jogarita/abml-mcp/archive/refs/heads/main.zip` there), unless the user named another folder.
   If the current folder is unsuitable (for example a temporary folder), ask the user where to install; do not pick
   a location yourself. Never overwrite an existing folder.
3. **Run `python install.py`** inside the new `abml-mcp` folder, with **no options** for the Claude desktop app.
   Add `--claude-code` **only if the user asked for Claude Code**: it changes Claude Code's settings for all their
   projects. Use `--no-claude` for other MCP clients and give them the printed settings. The script downloads
   FHWA's three tools, installs everything into `abml-mcp/.venv`, checks the server, and adds `abml-tools` to the
   Claude desktop app's settings (with a backup). It finishes with `Done.` and is safe to run again.
4. **Tell the user what to do next:** fully quit and reopen the Claude desktop app (Windows: right-click the Claude
   icon near the clock, Quit; macOS: Cmd+Q); you cannot do this for them. Then start a new chat and check
   **Settings → Developer** for `abml-tools`. Explain that the tools read files **by their location on the
   computer**: the user gives the full path of a file or folder (Windows: right-click, Copy as path). Files
   attached to the chat cannot be read by the tools.

Do not install by hand (cloning the FHWA repositories yourself, creating the environment, or editing
`claude_desktop_config.json` directly): `install.py` does all of it, keeps a backup of the user's Claude settings,
and checks the result. Do not edit the FHWA tools or the server code.

## Tools

| Tool | What it does |
|---|---|
| `analyze_hamburg_file` / `analyze_hamburg_folder` | 2PP, Yin et al. (2014), Francken, 6th-degree results: rut depth at 10k/20k, SN, SIP, LCSN/LCST, chart |
| `query_hamburg_database` | Results from an AutoHWTT `.db` by B-number / aging, with replicate COV (whole-database queries return the per-mixture statistics; records are listed when filtered) |
| `reanalyze_hamburg_record` | Re-run a stored test and compare with its saved results |
| `analyze_ftir_file` / `analyze_ftir_folder` | AutoFTIR automatic pipeline: integration and deconvolution ICO/ISO, SBS probability, rheology prediction, review flags, chart |
| `query_ftir_database` | Results from an AutoFTIR `.db` with replicate statistics |
| `analyze_dynamic_modulus` | T 342 quality warnings, shift factors, 2S2P1D and sigmoid master curves with fit quality, |E*| table, chart |
| `explain_outputs` | Plain-language reference for each test's outputs |

## Settings, and when the AI asks

Every tool runs with FHWA's own defaults first, so results match the FHWA programs. The user changes anything in
plain words ("use passes up to 15,000", "normalize with method D", "drop specimen 2"), and the AI calls the tool
again with that option. Results made with non-default settings say so.

| Tool | Options |
|---|---|
| Hamburg | valid pass window, first-point offset, 2PP guidance |
| FTIR | carbonyl, sulfoxide and aliphatic integration ranges (as on AutoFTIR's review page), normalization A to D, ALS baseline settings |
| Dynamic modulus | specimens to include, reference temperature, test temperatures to leave out |

The tools ask only when something needs a decision:

* **FTIR:** when the automatic carbonyl range is wider than usual, the user confirms or corrects it. Apps that
  support MCP forms show a small form (defaults: 1668 to 1725 1/cm, the median range saved after review in FHWA's
  example data); in other apps the AI asks in chat. Example from FHWA's data (record 355): automatic range 1641 to
  1815 gives ICO 0.232; the range FHWA's reviewer saved, 1658 to 1725, gives 0.153.
* **Dynamic modulus:** when specimens have AASHTO T 342 warnings, the AI asks whether to keep them or rebuild
  without them.

With FHWA's saved ranges entered, the FTIR tool reproduces their reviewed indices on all 27 records processed with
the current AutoFTIR code (differences under 0.001%).

## Validation

| Check | Result |
|---|---|
| AutoHWTT, all 83 non-outlier tests in FHWA's example database | Rut depth at 20k, SN, LCSN identical; SIP within 0.01% |
| AutoFTIR, 356 spectra in FHWA's example database | Stored indices 100% reproduced from stored ranges and Gaussians |
| AutoDMCF, synthetic AMPT files from known parameters | 2S2P1D |E*| within about 1%; planted T 342 violation detected |
| AI agent using the tools, 26 graded cases ([evals](evals/README.md)) | 26 of 26 passed: right tool and settings, numbers match FHWA's results, asks when results are flagged, no invented limits or values ([results](evals/RESULTS.md)) |

Details, and issues found along the way, are in [FINDINGS.md](FINDINGS.md). Reproduce with `validate_hwtt.py`,
`validate_ftir.py`, `test_dmcf_synthetic.py` and `evals/run_evals.py`.

## For developers

*AI assistants: this section is for people developing abml-mcp. To install it for a user, follow [Instructions for AI assistants](#instructions-for-ai-assistants-installing-abml-mcp) and use `install.py`.*

Manual install (Python 3.10 or newer), instead of `install.py`:

```bash
mkdir abml && cd abml
git clone https://github.com/TFHRC-ABML/AutoHWTT.git
git clone https://github.com/TFHRC-ABML/AutoFTIR.git
git clone https://github.com/TFHRC-ABML/AutoDMCF.git
git clone https://github.com/Jogarita/abml-mcp.git
cd abml-mcp && python -m venv .venv && .venv/Scripts/python -m pip install -e .   # macOS/Linux: .venv/bin/python
```

The server finds the clones in its parent folder, or set `ABML_REPOS` (folder holding all clones) or
`AUTOHWTT_PATH` / `AUTOFTIR_PATH` / `AUTODMCF_PATH`. A missing clone disables only its own tools. PyQt5 is not
needed; the analysis modules import it only for GUI elements, and a placeholder is provided when Qt is absent.

Client settings (`claude_desktop_config.json` and clients using the same format). Use the full path of the venv
Python, so the client starts the server with the environment it was installed in:

```json
{
  "mcpServers": {
    "abml-tools": {
      "command": "C:/path/to/abml/abml-mcp/.venv/Scripts/python.exe",
      "args": ["-m", "abml_mcp.server"],
      "env": { "ABML_REPOS": "C:/path/to/abml", "ABML_PLOT_DIR": "C:/path/to/charts" }
    }
  }
}
```

Claude Code (on Windows, run this from Git Bash or cmd; PowerShell drops the `--`):

```bash
claude mcp add abml-tools --scope user -e ABML_REPOS=/path/to/abml -- /path/to/abml/abml-mcp/.venv/Scripts/python.exe -m abml_mcp.server
```

`python install.py --no-claude` prints these settings with the paths filled in.

## Notes

* Acceptance limits come from the agency specification, not from these tools. The server tells the AI not to state
  limits from memory or declare pass/fail without a limit from the user. A responsible engineer reviews results
  before use.
* Raw files never leave the computer: the server runs locally and reads local files. The results it returns go into
  the AI conversation, so with a cloud model (such as Claude) those numbers are sent to the model provider. For
  fully local use, connect a local model.
* AutoFTIR rheology predictions are preliminary, per AutoFTIR's own note on scope.
* AutoDMCF's public cyclic fatigue code does not yet produce C vs S or Nf, so fatigue is not exposed.

## Credit and license

AutoHWTT, AutoFTIR and AutoDMCF: S. Farhad Abdollahi, Behnam Jahangiri, Aaron Leavitt, David Mensching and
colleagues, FHWA TFHRC-ABML. This is an independent project, not affiliated with or endorsed by FHWA.

GPL-3.0, the same license as the FHWA tools.
