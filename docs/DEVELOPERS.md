# For developers

This page is for people developing or testing abml-mcp. **To install it for use, run `install.py` (see the [README](../README.md#quick-start)); AI assistants installing it for a user should follow the README's instructions for AI assistants, not this page.**

## Manual install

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

## Validation and evals

`validate_hwtt.py`, `validate_ftir.py` and `test_dmcf_synthetic.py` check the tools against FHWA's example data; `evals/run_evals.py` grades an AI agent using them (see [evals/README.md](../evals/README.md)).
