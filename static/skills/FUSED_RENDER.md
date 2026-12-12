---
name: fused-render-install
description: Use when installing, reinstalling or starting Fused Render on the user's machine. Detects the operating system, installs Fused Render, then offers to walk the user through signing in to Fused.
---

# Install Fused Render

Install Fused Render on the user's machine. Source code and releases: https://github.com/fusedio/fused-render. Guide with screenshots: https://docs.fused.io/workbench/fused-render.md

## 1. Detect the operating system

Check the OS before running anything, then follow only its section below.

- **macOS**: `uname -s` prints `Darwin`. Needs macOS 11 or later. `uname -m` prints `arm64` on Apple silicon and `x86_64` on Intel.
- **Linux**: `uname -s` prints `Linux` and `/proc/version` does not mention `microsoft`.
- **WSL**: `uname -s` prints `Linux` and `grep -qi microsoft /proc/version` succeeds. Use the WSL section.
- **Windows**: a PowerShell or Command Prompt shell (`$env:OS` or `%OS%` is `Windows_NT`). **Ask the user** whether to install with **PowerShell** (native Windows) or **WSL** (Ubuntu inside Windows). Don't choose for them. If native Windows fails, suggest WSL.

Before installing, check for an existing install: `uv tool list` lists `fused-render` if it was installed with uv, and on macOS the app is `/Applications/Fused Render.app`. If it's there, tell the user and ask whether to reinstall (the uv commands below use `--force` for that).

## 2. Install

### macOS

Pick the method yourself, in this order, without asking the user: the `.dmg`, then the `.pkg` if the `.dmg` fails, then Homebrew.

**1. The `.dmg`.** https://render.fused.io/latest.json has the current download URLs. On Apple silicon:

```bash
J=$(curl -fsSL https://render.fused.io/latest.json)
DMG_URL=$(echo "$J" | sed -n 's/.*"dmg_url": *"\([^"]*\)".*/\1/p')
DMG_SHA=$(echo "$J" | sed -n 's/.*"dmg_sha256": *"\([^"]*\)".*/\1/p')
curl -fL -o /tmp/FusedRender.dmg "$DMG_URL"
echo "$DMG_SHA  /tmp/FusedRender.dmg" | shasum -a 256 -c -
hdiutil attach -nobrowse -readonly /tmp/FusedRender.dmg
ditto "/Volumes/Fused Render/Fused Render.app" "/Applications/Fused Render.app"
hdiutil detach "/Volumes/Fused Render"
open -a "Fused Render"
```

On Intel, download `FusedRender-<version>-x86_64.dmg` instead, with the `version` from `latest.json`: `https://github.com/fusedio/fused-render/releases/latest/download/FusedRender-<version>-x86_64.dmg`. It has no checksum in `latest.json`, so skip the `shasum` line. The Intel build has no local AI model runners.

To reinstall, quit the app first (`osascript -e 'quit app "Fused Render"'`) and delete `/Applications/Fused Render.app` before the `ditto`.

**2. The `.pkg`.** Download `pkg_url` from `latest.json` and run `open` on it. The macOS Installer opens, and the user clicks through it; it puts the app in Applications.

**3. Homebrew**, if `brew --version` works:

```bash
brew install --cask fusedio/tap/fused-render
```

### Windows (PowerShell)

In PowerShell, install uv and add it to this session's `PATH`:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
```

Install Fused Render. uv downloads its own Python:

```powershell
uv tool install --force --python 3.12 "fused-render[cli]"
uv tool update-shell
```

### Windows (WSL)

Check WSL first: `wsl -l -q` in PowerShell lists the installed distributions. Only if Ubuntu isn't listed, run this in PowerShell, then continue inside Ubuntu. It may ask the user to restart Windows:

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

The `sudo` commands ask for the user's Ubuntu password, so tell them before you run them. Don't start `fused-render` yourself; see [Start it](#3-start-it).

### Linux

Download the AppImage from https://render.fused.io, then make it executable and run it. Linux support is in beta.

```bash
chmod +x FusedRender-*-x86_64.AppImage
./FusedRender-*-x86_64.AppImage
```

Or install it as a Python package with uv (https://docs.astral.sh/uv/getting-started/installation/):

```bash
uv tool install --force "fused-render[cli]"
uv tool update-shell
```

## 3. Start it

The macOS app and the Linux AppImage open their own window, so start them yourself.

A uv install (Windows PowerShell, WSL, Linux) runs as the `fused-render` server in a terminal, and it stops when that terminal closes. Agent shells often sandbox or reap background processes, so `nohup fused-render &` or `setsid` from your shell can die without an error. Don't start it from your shell. Tell the user:

> Open a new terminal tab (on WSL, a new Ubuntu tab), run `fused-render`, and leave that tab open while you use Fused Render.

Wait until they confirm it's running, then check it. It serves on `http://127.0.0.1:1777/`. If another program already holds port 1777, it takes the next free port, so read the URL the app opens instead of assuming 1777. On macOS the port is in `~/Library/Application Support/fused-render/server.port`.

If the `fused-render` command isn't found, open a new shell (`uv tool update-shell` changes `PATH` for new shells only) and try again.

## 4. Sign in to Fused

Once Fused Render runs, ask the user whether to sign in to their Fused account. Signing in gives them Fused Workbench and their canvases in Fused Render. If they say no, stop here.

First, free port 3000. Signing in expects to open `localhost:3000`, and a local server already listening there stops the sign-in from finishing. Check it:

- macOS, Linux, WSL: `lsof -iTCP:3000 -sTCP:LISTEN` (or `ss -ltn 'sport = :3000'`)
- Windows PowerShell: `Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue`

If something is listening, tell the user what it is and ask them to stop it. Don't stop it yourself.

Signing in happens in the app, so walk the user through these steps:

1. Select **Settings** (the gear at the bottom left), then **Integrations**.
2. Turn on **Enable Fused Workbench**, then select the **Fused prod** card.
3. Under **Account**, select **Sign in** and finish signing in at fused.io. If no browser window opens, select **Open the sign-in page**.
4. Select **+** next to the tabs at the top, then **Canvas**. On **Workbench Canvases**, select **+ New canvas**, then **Create**. The canvas opens in its own tab, with the chat on the right.

They also need an account for each coding agent they use. Claude Code is the default agent; others are turned on in **Settings → Preferences → Coding agents**.

## Troubleshooting on WSL

- GitHub Copilot as the agent: install it in Ubuntu with `curl -fsSL https://gh.io/copilot-install | bash`, restart the shell, run `copilot`, type `/login`, and send a test message.
- A proxy such as Zscaler stops the sign-in page from opening: start Fused Render with `export BROWSER='/mnt/c/Program Files/Google/Chrome/Application/chrome.exe'; fused-render`.
