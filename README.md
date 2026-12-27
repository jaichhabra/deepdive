<p align="center"><img src="packaging/icon.png" width="112" alt="The Deepdive icon: a diving mask on a glass tile"></p>
<h1 align="center">Deepdive</h1>
<p align="center">Ask, learn or hand over anything on your screen. For Windows, and for Mac (not yet tried by a person).</p>

![The Deepdive website](docs/images/website.png)

## What it does

- **Ask.** It looks at your screen and answers. It never clicks or types.
- **Teach.** One step at a time, with circles and arrows on your screen. You do the clicking.
- **Do.** It clicks and types for you, after a practice run if you like. Esc twice stops it.

**Live.** Talk with it as on a call. With an OpenAI or Gemini key it sees your screen while you speak, answers aloud
and can be interrupted. With Claude and the others you take turns.

You bring your own AI: Claude, OpenAI, Gemini, OpenRouter, or Ollama on your own computer. Your
requests never pass through a server of ours. Apps and sites you mark private are blacked out before a picture is sent.

Common requests like `scroll down`, `next tab`, `go back` and `zoom in` happen at once, with no AI. After each step
it waits for the page to finish changing before it looks again. **Allow the rest of this task** stops the
questions for ordinary steps, while risky ones still ask. Notes can be kept for one app: *remember for Spotify: …*.
`--doctor` checks that everything is ready, and `--mcp` lets coding agents such as Claude Code use it, under the
same rules.

Type or speak. Speech becomes text on your computer with Whisper. A small icon stays on your desktop: click it to
open or hide the window, and Deepdive keeps working while it's hidden. It also keeps your earlier answers so you can
search them, and turns requests you repeat into shortcuts.

| Ask | Live | Do | Dark, sharing one app |
| --- | --- | --- | --- |
| ![The window in Ask mode](docs/images/app-start.png) | ![A live talk](docs/images/app-live.png) | ![A finished task in Do mode](docs/images/app-do.png) | ![The menu for sharing one app](docs/images/app-dark.png) |

## Run it

**Windows.** Double-click `run.bat`. It needs Python 3.10 or newer and sets itself up the first time.

**Mac.** `Deepdive.dmg` from [Releases](../../releases), for Apple silicon. It isn't signed by Apple, so the first time macOS says "Not Opened": press Done (not Move to Trash), then go to System Settings > Privacy & Security and choose Open Anyway. Or `sh run.command` with Python 3.10 or newer.

**Installer.** Get `Deepdive-Setup.exe` from [Releases](../../releases). It isn't signed yet, so Windows warns
about it, and PCs with Smart App Control block it. Use `run.bat` there.

It starts with a demo that needs no key. [Getting started](docs/getting-started.md) walks through the install,
adding a key and the first requests.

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
- On a Mac, the window, the welcome pages, settings and the icon are checked on GitHub's Mac. Live talk and doing
  things on the screen have not been tried on a Mac yet.
- Background mode can't use apps that don't name their buttons, such as many games.

See the [changelog](CHANGELOG.md) for what is new. All rights reserved.
