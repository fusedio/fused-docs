---
name: fused-render-install
description: Use when installing, reinstalling or starting Fused Render, the desktop app that opens Fused Workbench canvases locally with a coding agent. Detects the operating system and, on Windows, asks whether to install with PowerShell or WSL.
---

# Install Fused Render

Fused Render opens Workbench canvases on the user's machine, with the live Workbench next to an AI chat. Guide with screenshots: https://docs.fused.io/workbench/fused-render.md

## 1. Detect the operating system

Check the OS before running anything, then follow only its section below.

- **macOS**: `uname -s` prints `Darwin`. The app needs Apple silicon (`uname -m` prints `arm64`) and macOS 11 or later.
- **Linux**: `uname -s` prints `Linux` and `/proc/version` does not mention `microsoft`.
- **WSL**: `uname -s` prints `Linux` and `grep -qi microsoft /proc/version` succeeds. Use the WSL section.
- **Windows**: a PowerShell or Command Prompt shell (`$env:OS` or `%OS%` is `Windows_NT`). **Ask the user** whether to install with **PowerShell** (native Windows) or **WSL** (Ubuntu inside Windows). Don't choose for them. If native Windows fails, suggest WSL.

Before installing, check for an existing install: `uv tool list` lists `fused-render` if it was installed with uv, and on macOS the app is `/Applications/Fused Render.app`. If it's there, tell the user and ask whether to reinstall (the uv commands below use `--force` for that).

## 2. Install

### macOS

With Homebrew (`brew --version` works):

```bash
brew install --cask fusedio/tap/fused-render
```

Without Homebrew, send the user to https://render.fused.io to download the `.pkg` (installs into Applications for them) or the `.dmg` (drag **Fused Render** into Applications). Then they open **Fused Render** from Applications.

### Windows (PowerShell)

In PowerShell, install uv and add it to this session's `PATH`:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
```

Install and start Fused Render. uv downloads its own Python:

```powershell
uv tool install --force --python 3.12 "fused-render[cli]"
uv tool update-shell
fused-render
```

### Windows (WSL)

If Ubuntu isn't installed yet, run this in PowerShell, then continue inside Ubuntu. It may ask the user to restart Windows:

```powershell
wsl --install -d Ubuntu
```

In Ubuntu, install uv with mise, then Fused Render:

```bash
sudo apt update -y && sudo apt upgrade -y
sudo add-apt-repository -y ppa:jdxcode/mise
sudo apt install -y mise
mise use -g uv@latest
echo 'eval "$(mise activate bash)"' >> ~/.bashrc && eval "$(mise activate bash)"
uv tool install --force "fused-render[cli]"
uv tool update-shell
```

Restart the shell, then run `fused-render`. The `sudo` commands ask for the user's Ubuntu password, so tell them before you run them.

### Linux

Download the AppImage from https://render.fused.io, then make it executable and run it. Linux support is in beta.

```bash
chmod +x FusedRender-*-x86_64.AppImage
./FusedRender-*-x86_64.AppImage
```

Or install it as a Python package with uv (https://docs.astral.sh/uv/getting-started/installation/):

```bash
uv tool install --force "fused-render[cli]"
fused-render
```

## 3. Check it runs

`fused-render` starts the app and opens it. It serves on `http://127.0.0.1:1777/` by default; the port can differ, for example `1778`. If the command isn't found, open a new shell (`uv tool update-shell` changes `PATH` for new shells only) and try again.

## 4. Before the user signs in: free port 3000

Signing in to Fused expects to open `localhost:3000`. A local server already listening there stops the sign-in from finishing. Check it:

- macOS, Linux, WSL: `lsof -iTCP:3000 -sTCP:LISTEN` (or `ss -ltn 'sport = :3000'`)
- Windows PowerShell: `Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue`

If something is listening, tell the user what it is and ask them to stop it. Don't stop it yourself.

## 5. Hand over to the user

Signing in happens in the app, so give the user these steps:

1. Select **Settings** → *Preferences*.
2. In **Integrations**, turn on **Enable Fused Workbench**, then **Fused hosted**.
3. Select **Sign in**. Select the **Open the sign-in page** link that appears, and finish signing in at fused.io.
4. Select **Home**, then **+ Canvas** under **Canvases** to open or create a canvas.

They also need a Fused account and an account for each coding agent they use. Claude Code is the default agent; others are turned on in **Preferences > Coding agents**.

## Troubleshooting on WSL

- GitHub Copilot as the agent: install it in Ubuntu with `curl -fsSL https://gh.io/copilot-install | bash`, restart the shell, run `copilot`, type `/login`, and send a test message.
- A proxy such as Zscaler stops the sign-in page from opening: start Fused Render with `export BROWSER='/mnt/c/Program Files/Google/Chrome/Application/chrome.exe'; fused-render`.
