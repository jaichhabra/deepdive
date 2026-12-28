<p align="center"><img src="packaging/icon.png" width="112" alt="The Deepdive icon: a diving mask on a glass tile"></p>
<h1 align="center">Deepdive</h1>
<p align="center">Ask, learn or hand over anything on your screen. For Windows and Mac.</p>

![The Deepdive website](docs/images/website.png)

## How to install

| Your computer | Download |
| --- | --- |
| Windows 10 or 11 | [**Deepdive-Setup.exe**](https://github.com/jaichhabra/deepdive/releases/latest/download/Deepdive-Setup.exe) |
| Mac with Apple silicon (M1 or later) | [**Deepdive.dmg**](https://github.com/jaichhabra/deepdive/releases/latest/download/Deepdive.dmg) |

Both are unsigned for now, so Windows and macOS warn you the first time. The steps below say what to press. The
[release page](https://github.com/jaichhabra/deepdive/releases/latest) lists each file's SHA-256, so you can check your download.

### Windows

1. Open **Deepdive-Setup.exe**. If your browser holds the download back, choose **Keep**.
2. If Windows says "Windows protected your PC", press **More info**, then **Run anyway**.
3. Press **Install**, then **Open Deepdive**. It needs no administrator, and it's in the Start menu from then on.

### Windows, when Smart App Control blocks it

Some Windows 11 PCs block every unsigned installer. Leave that protection on and run Deepdive from its source:

1. Open **Terminal** from the Start menu and install Python and Git:

   ```powershell
   winget install --exact --id Python.Python.3.12
   winget install --exact --id Git.Git
   ```

2. Close Terminal, open it again, then get Deepdive and start it:

   ```powershell
   git clone https://github.com/jaichhabra/deepdive
   cd deepdive
   .\run.bat
   ```

The first start takes a few minutes. After that, open `run.bat` in the `deepdive` folder of your user folder. Use
`git clone` rather than **Download ZIP**: Smart App Control also blocks `.bat` files that come from a download.

### Mac

1. Open **Deepdive.dmg** and drag Deepdive into **Applications**.
2. Open Deepdive. macOS says "Not Opened": press **Done**, not Move to Trash.
3. Go to **System Settings > Privacy & Security**, scroll down and press **Open Anyway**. macOS asks for your password.
4. Deepdive asks for **Screen Recording** and **Accessibility**. Press **Allow** next to each one and switch Deepdive on in
   the list that opens. Deepdive opens itself again at the end, because macOS uses a new permission only then.
5. If macOS asks whether Deepdive may access your screen directly, press **Allow**. It asks again every month or so.

### First start and updates

- Choose your AI provider and paste its key, or pick the demo, which needs no key. [Where to get a key](docs/getting-started.md#3-add-a-key).
- **To update,** press **Update** in Deepdive when it appears, or download the new file yourself. Quit Deepdive, then install
  the new version over the old one. On a Mac choose **Replace**, then press **Allow** for both permissions again: macOS
  ties them to one exact version. From source, run `git pull` in the `deepdive` folder.

Something in the way? See [Troubleshooting](docs/troubleshooting.md).

## What it does

- **Ask.** It looks at your screen and answers. It never clicks or types. Draw a box to ask about one part of it, at full sharpness.
- **Teach.** One step at a time, with circles and arrows on your screen. You do the clicking.
- **Do.** It clicks and types for you, after a practice run if you like. Esc twice stops it.

**Live.** Talk with it as on a call. With an OpenAI or Gemini key it sees your screen while you speak, answers aloud
and can be interrupted. With Claude and the others you take turns.

You bring your own AI: Claude, OpenAI, Gemini, OpenRouter, or Ollama on your own computer. Your
requests never pass through a server of ours. Apps and sites you mark private are blacked out before a picture is sent.

Common requests like `scroll down`, `next tab`, `go back` and `zoom in` happen at once, with no AI. After each step
it waits for the page to finish changing before it looks again. **Allow the rest of this task** stops the
questions for ordinary steps, while risky ones still ask. Notes can be kept for one app: *remember for Spotify: …*.
**Settings > Check Deepdive** says whether everything is ready, and `--mcp` lets coding agents such as Claude Code use it, under the
same rules.

Type or speak. Speech becomes text on your computer with Whisper. A small icon stays on your desktop: click it, or
press Ctrl+Alt+D in any app (Control+Option+D on a Mac), to open or hide the window. Deepdive keeps working while it's
hidden, and can open with your computer if you want. It also keeps your earlier answers so you can
search them, and turns requests you repeat into shortcuts.

| Ask | Live | Do | Dark, sharing one app |
| --- | --- | --- | --- |
| ![The window in Ask mode](docs/images/app-start.png) | ![A live talk](docs/images/app-live.png) | ![A finished task in Do mode](docs/images/app-do.png) | ![The menu for sharing one app](docs/images/app-dark.png) |

## Documentation

| Page | What's in it |
| --- | --- |
| [Getting started](docs/getting-started.md) | Install, add a key, first requests, the icon |
| [User guide](docs/guide.md) | Every mode, button and setting, voice and live talk |
| [Privacy and safety](docs/privacy-and-safety.md) | What leaves your computer, private apps, what stops it doing harm |
| [Troubleshooting](docs/troubleshooting.md) | Fixes for the installer, the icon, keys, the microphone and tasks |
| [How it is built](docs/architecture.md) | Processes, files, the agent loop, the rules that must hold |
| [Development](docs/development.md) | Running from source, tests, building and releasing |

## The website

The mask is a 3D object drawn by one shader (`deepdive/ui/mask.js`, no library), the same in the app. It dives as you scroll, and you
end up looking through its glass.

![The mask deep under water, eyes lit](docs/images/dive.png)

## Folders

| Folder | What is in it |
| --- | --- |
| `deepdive/` | The app |
| `deepdive/ui/` | Its window, in plain HTML, CSS and JavaScript |
| `website/` | The website, static, no build step |
| `packaging/` | The installer and the icon |
| `tests/` | Tests for the agent, the safety rules and privacy |
| `docs/` | [The documentation](docs/README.md) |

## Work on it

```sh
pip install -r requirements.txt pyinstaller
python -m deepdive                              # the app
python -m unittest discover -s tests -t .       # the tests
python packaging/sync_site.py                   # copy the window into the website
python -m http.server --directory website       # the website, on http://localhost:8000
python packaging/build.py                       # the installer, into website/download/
```

More in [Development](docs/development.md).

## Known limits

- Live talk has been checked against Google Gemini, not yet against OpenAI.
- It sees your main display only.
- On a Mac, the window, the permissions, and seeing, clicking and typing are checked on GitHub's Macs (macOS 15 and 26),
  mostly with set answers in place of a real model. Live talk has not been tried on a Mac yet.
- Background mode can't use apps that don't name their buttons, such as many games.

See the [changelog](CHANGELOG.md) for what is new. All rights reserved.
