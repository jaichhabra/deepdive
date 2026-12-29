# Development

How to run Deepdive from source, test it, change it, build the installer and publish a release.

## Set up

Python 3.10 or newer (3.12 is what CI uses). From the repository folder:

```sh
python -m venv .venv
.venv\Scripts\activate                     # macOS: source .venv/bin/activate
pip install -r requirements.txt pyinstaller
python -m deepdive                         # the app
```

`run.bat` does the same for people who just want to use it, with its environment in `.deepdive\venv` in the user
folder (a short path, because the window library fails to load from very long ones).

## Test

```sh
python -m unittest discover -s tests -t .
```

About 145 tests, around a minute, all offline. They never touch the real screen, microphone, network or keychain
(`tests/__init__.py` selects the null keyring). GitHub runs the same command on every push to `main` and on pull
requests (`.github/workflows/tests.yml`, Windows, Python 3.12). `mac.yml` and `windows.yml` build the installers, install and
start them, and photograph the screen; they run by hand and for release tags.

| Test file | Covers |
| --- | --- |
| `tests/test_core.py` | The command language, safety rules, privacy, memory, settings, the window and icon behaviour |
| `tests/test_tasks.py` | Whole tasks (Spotify, a domain search, a flight search) through the real controller with a pretend screen and a scripted model |
| `tests/test_mic.py` | The microphone opens once and always closes, however the clicks arrive |
| `tests/test_live.py` | Live talk, against local stand-ins for OpenAI and Gemini |
| `tests/test_privacy.py`, `test_scope.py` | Private windows and sharing only one app |
| `tests/test_part.py` | Asking about a part of the screen: the box, the picture, places in it |
| `tests/test_open.py` | The shortcut that opens the window, starting with the computer, the check-up |
| `tests/test_news.py` | The notice that a newer version is out |
| `tests/test_history.py` | Earlier answers, the list of models, and asking a busy model again |
| `tests/test_launch.py` | Opening apps and websites, starting and quitting, the error log |

Add a test with every behaviour change. Tests that need a screen or a microphone belong in a manual check, not here.

## Where to change things

| What | Where | Then |
| --- | --- | --- |
| The window | `deepdive/ui/` | `python packaging/sync_site.py` to refresh the copy in the website |
| What the agent may do, the safety rules | `deepdive/core.py` | Add tests in `test_core.py` |
| A provider | `deepdive/models.py` (and `live.py` for live talk) | |
| Speech to text, reading aloud | `deepdive/voice.py` | |
| The icon and Dip | `deepdive/tile.py`, `mascot.py`, `pet.py`; sprites from `packaging/dip.js` | `python packaging/sprites.py` |
| The logo in the window | `deepdive/ui/mark.js`, `mask.js` | |
| The website | `website/` | `python -m http.server --directory website`, open http://localhost:8000 |
| Installer settings | `packaging/build.py`, `packaging/setup_window.py` | |

Keep the rules in [How it is built](architecture.md#rules-worth-keeping).

## Build the installer

```sh
python packaging/build.py
```

Takes one to two minutes. It writes `website/download/Deepdive-Setup.exe` on Windows (a `.dmg` on macOS, never
tried). The installer is a PyInstaller bundle in a small setup window; it installs per user, adds a Start menu entry
and an uninstaller, and needs no administrator rights. It is **not signed**: without a code-signing certificate,
SmartScreen warns and Smart App Control blocks it.

## Release

1. Move the **Next** section of `CHANGELOG.md` under a version number, and add it to `website/changelog.html`.
2. Set `__version__` in `deepdive/__init__.py`.
3. `python packaging/sync_site.py`, then run the tests. It also writes `website/version.json`, which installed copies read
   once a day: everyone hears of the release when the website is deployed, so deploy it together with the installers.
4. Build and test both installers on GitHub: `gh workflow run windows.yml` and `gh workflow run mac.yml`. Look at the
   photos, and publish exactly those files (copy them to `website/download/`).
5. Check that nothing private is in the commit: no API keys, no personal paths or email addresses.
6. Commit, push, and wait for the tests on GitHub to pass.
7. `gh release create vX.Y.Z website/download/* --title "Deepdive X.Y.Z" --notes-file notes.md`
8. `netlify deploy --prod --no-build`, last: this is when installed copies start to offer it. The website's download
   addresses lead to the newest release on GitHub (`netlify.toml`), so step 7 has to be done by then.

## Conventions

- Plain words in everything people read: the window, errors, docs. Say what happened and what to do.
- No new dependencies without a reason; the app must keep running from `run.bat` on a fresh PC.
- Never weaken a safety rule to make a task pass. Fix the prompt, the tooling, or the test instead.
- Never commit keys, crash dumps, or files from `.deepdive`.
