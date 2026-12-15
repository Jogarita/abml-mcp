# Getting started (no programming needed)

This guide sets up abml-mcp so you can ask an AI assistant things like *"Analyze the Hamburg file in my Downloads
folder and give me the SIP"*, and the assistant answers by running FHWA's AutoHWTT, AutoFTIR and AutoDMCF on your
computer. It takes about 15 minutes, once.

## Which AI apps work

| App | Works? |
|---|---|
| **Claude desktop app** (Windows or Mac) | **Yes. This guide uses it.** |
| Claude Code, VS Code with GitHub Copilot, Cursor, and other apps that support "local MCP servers" | Yes (see [Other AI apps](#other-ai-apps)) |
| Claude or ChatGPT **in a web browser**, or on a **phone** | No. These cannot run programs on your computer. |
| ChatGPT desktop app | Not for ordinary chats, as far as I know (December 2026) |

The tools run on your own computer because they read your own lab files. That is why browser and phone versions
cannot use them.

## The easiest way: ask Claude to install it

If your Claude plan includes **Claude Code** (the **Code** tab in the Claude desktop app, on paid plans), you can
skip Steps 1 and 2. Open the Code tab, choose any folder (for example Documents), and send:

> Install abml-mcp from https://github.com/Jogarita/abml-mcp in this folder, following the "Instructions for AI
> assistants" in its README (it has an install.py that does everything). Connect it to my Claude desktop app and
> tell me what I need to do next.

Claude asks your permission before running each step; read what it is about to do and click **Allow**. If Python
is missing, it offers to install it. When it says it is done, go to [Step 3](#step-3-restart-claude-completely).

Otherwise, follow the steps below.

## What you need

* A Windows or Mac computer.
* The **Claude desktop app**, signed in: download it from [claude.ai/download](https://claude.ai/download).
* **Python** 3.10 or newer (free): download it from [python.org/downloads](https://www.python.org/downloads/).
  On Windows, on the first screen of the Python installer, **tick "Add python.exe to PATH"** before clicking
  Install.

## Step 1: Download abml-mcp

1. Make a new, empty folder, for example `Documents\abml`. Everything will go in it.
2. Open [github.com/Jogarita/abml-mcp](https://github.com/Jogarita/abml-mcp), click the green **Code** button, then
   **Download ZIP**.
3. Unzip it **into the folder from step 1**. You will get a folder such as `Documents\abml\abml-mcp-main`.

## Step 2: Run the installer

**Windows**

1. Open the `abml-mcp-main` folder in File Explorer.
2. Click the address bar at the top (where the folder path is), type `cmd` and press Enter. A black window opens.
3. Type this and press Enter:
   ```
   python install.py
   ```

**Mac**

1. Open the **Terminal** app.
2. Type `cd ` (with a space after it), drag the `abml-mcp-main` folder onto the Terminal window, and press Enter.
3. Type this and press Enter:
   ```
   python3 install.py
   ```

The installer downloads FHWA's three tools from their official GitHub pages, installs everything into a private
folder (nothing else on your computer changes), and adds the tools to the Claude desktop app. It ends with
**Done.** The first time takes a few minutes.

## Step 3: Restart Claude completely

Closing the window is not enough:

* **Windows:** right-click the Claude icon near the clock (bottom right; click **^** if you don't see it) and
  choose **Quit**.
* **Mac:** with Claude open, press **Cmd + Q**.

Then open Claude again.

## Step 4: Check it is connected

1. Click your name at the bottom left of Claude, then **Settings**.

   <img src="images/claude-settings-menu.png" alt="Account menu with Settings highlighted" width="300">

2. In the Settings menu on the left, click **Plugins**.

   <img src="images/claude-settings-plugins.png" alt="Settings menu with Plugins highlighted" width="180">

3. Under **Active → Connectors** you should see **abml-tools** (Local MCP server).

   <img src="images/claude-plugins-abml-tools.png" alt="Plugins page listing abml-tools as a local MCP server" width="700">

In older versions of the Claude app, look in **Settings → Developer** instead.

## Step 5: Ask

> [!IMPORTANT]
> **Tell Claude where the file is on your computer. Do not attach it to the chat.**
> The tools open your files from their location on your computer. A file attached or dragged into the chat is
> not on that path, so the tools cannot read it. Type or paste the file's (or folder's) location in your message
> instead.

**To copy a file's location:**

* **Windows:** in File Explorer, right-click the file or folder and choose **Copy as path** (on Windows 10, hold
  **Shift** while right-clicking). Paste it into your message.
* **Mac:** in Finder, right-click the file or folder, hold **Option**, and choose **Copy "…" as Pathname**.

Then start a new chat and ask in plain words, including that location. Examples:

* *"Analyze the Hamburg file C:\Lab\24-118\wheel_left.txt. What are the rut depth at 20,000 passes and the
  SIP?"*
* *"Analyze all the Hamburg files in C:\Lab\24-118 and tell me which wheels look different."*
* *"What are the carbonyl and sulfoxide indices of C:\Lab\FTIR\B7351_Rep1.dpt?"*
* *"Build the dynamic modulus master curve for the specimens in C:\Lab\MixA and give me |E\*| at 21.1 °C and
  10 Hz."*
* *"In my AutoHWTT database C:\Lab\HWTT.db, which mixture has the most variable rut depth?"*

If Claude says it cannot find or open a file, check the location you gave (including the file name and its
extension, such as `.txt`, `.dpt` or `.db`) and that you did not attach the file instead.

Claude may ask your permission the first time it uses a tool. Choose **Allow**.

**Changing settings:** just say it. *"Redo it using passes only up to 15,000"*, *"use normalization method D"*,
*"leave out specimen 2"*. Claude will say when a result used settings different from FHWA's defaults.

**When something looks doubtful** (for example, an FTIR carbonyl range that is wider than usual, or a dynamic
modulus specimen with AASHTO T 342 warnings), Claude stops and asks you what to do before going on.

**Charts** are saved as pictures in `Documents\abml-charts`. Claude tells you the file name of each one.

## Good to know

* Every number comes from FHWA's own code; the AI only runs it and explains the results. An engineer should still
  review results before using them.
* The tools do not contain agency specification limits. If you ask "does this pass?", Claude will ask you which
  limit applies.
* **Privacy:** your files stay on your computer, but the results Claude reads (the numbers) are sent to Anthropic
  as part of the chat, like anything else you type in Claude.
* **Use FHWA's programs** for what this does not do: interactive plots, saving results and marking outliers in
  your AutoHWTT / AutoFTIR database, and Excel exports.

## If something goes wrong

| Problem | What to do |
|---|---|
| `'python' is not recognized` (Windows) | Python was installed without "Add python.exe to PATH". Run the Python installer again, choose **Modify** or reinstall, and tick that box. Then close the black window and start Step 2 again. |
| `command not found: python3` (Mac) | Install Python from python.org, then repeat Step 2. |
| The installer stops with an error | Check your internet connection and run it again. It skips what is already done. |
| abml-tools does not appear in Claude | Make sure you **quit** Claude completely (Step 3), not just closed the window. If Settings → Plugins (older versions: Settings → Developer) shows an error, the details are in the log file `mcp-server-abml-tools.log` (Windows: type `%APPDATA%\Claude\logs` in the File Explorer address bar; Mac: `~/Library/Logs/Claude`). |
| Claude says it cannot find or open a file | Most often the file was attached to the chat instead of giving its location. Copy the file's location (see Step 5) and paste it in your message, including the file name and extension (for example `.txt`, `.dpt`, `.db`). |

To update later, download the new ZIP, unzip it over the old one and run `python install.py` again.

## Other AI apps

Run the installer with `python install.py --no-claude`. It does steps 1 and 2 only and prints the settings to
paste into your app's MCP server settings (look for "MCP" in the app's settings or documentation). For Claude Code,
see the developer notes in the [README](../README.md#for-developers).

*The installer and these steps have been tested on Windows. The Mac steps follow the same pattern; please open an
[issue](https://github.com/Jogarita/abml-mcp/issues) if anything differs.*
