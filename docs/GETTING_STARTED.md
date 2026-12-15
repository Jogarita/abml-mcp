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
> **Put the files you want to analyze inside the folder Claude is working in.** In the Claude app, each chat or
> project is tied to a folder on your computer (you can see it as the project folder, for example in
> **Settings → Plugins → In this project**). Claude can only reach files inside that folder.
>
> * **Do not attach or drag files into the chat.** The tools cannot read attachments.
> * **Do not point to files somewhere else** on your computer (another drive, Downloads, a network folder). Copy
>   or move them into Claude's folder first.
> * Subfolders are fine: for example `Hamburg\24-118\wheel_left.txt` inside Claude's folder.

**Before your first question:**

1. Find out which folder Claude is working in (the project folder of the chat). If you are not sure, ask Claude:
   *"Which folder are you working in?"*
2. Copy your test files into that folder, keeping your own subfolders if you like (one folder per mixture or
   per set of specimens works well).
3. Start a new chat and ask in plain words, naming the file or subfolder.

Examples (with the files copied into Claude's folder):

* *"Analyze the Hamburg file Hamburg\24-118\wheel_left.txt. What are the rut depth at 20,000 passes and the
  SIP?"*
* *"Analyze all the Hamburg files in the Hamburg\24-118 folder and tell me which wheels look different."*
* *"What are the carbonyl and sulfoxide indices of FTIR\B7351_Rep1.dpt?"*
* *"Build the dynamic modulus master curve for the specimens in the MixA folder and give me |E\*| at 21.1 °C
  and 10 Hz."*
* *"In my AutoHWTT database HWTT.db, which mixture has the most variable rut depth?"*

If Claude says it cannot find or open a file, check that the file really is inside Claude's folder, then give
its full location (Windows: right-click the file, **Copy as path**; Mac: right-click, hold Option, **Copy as
Pathname**).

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
| Claude says it cannot find or open a file | Most often the file is outside the folder Claude is working in, or it was attached to the chat. Copy the file into Claude's folder (see Step 5) and ask again, naming it with its extension (for example `.txt`, `.dpt`, `.db`). |

To update later, download the new ZIP, unzip it over the old one and run `python install.py` again.

## Other AI apps

Run the installer with `python install.py --no-claude`. It does steps 1 and 2 only and prints the settings to
paste into your app's MCP server settings (look for "MCP" in the app's settings or documentation). For Claude Code,
see the developer notes in the [README](../README.md#for-developers).

*The installer and these steps have been tested on Windows. The Mac steps follow the same pattern; please open an
[issue](https://github.com/Jogarita/abml-mcp/issues) if anything differs.*
