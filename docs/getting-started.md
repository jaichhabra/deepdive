# Getting started

Ten minutes from nothing to a first answer.

## 1. Install

### Windows, with the installer

Get `Deepdive-Setup.exe` from the [Releases](../../../releases) page. It is not signed yet, so Windows shows a
warning (choose **More info > Run anyway** if you trust it). It needs no administrator. If your PC has
**Smart App Control** turned on, Windows blocks unsigned programs entirely; run it from source instead, and leave
Smart App Control on.

### Windows, from source (also with Smart App Control)

1. Install [Python 3.10 or newer](https://www.python.org/downloads/), with **Add python.exe to PATH** ticked, and
   [Git](https://git-scm.com/downloads/win).
2. In Terminal: `git clone https://github.com/jaichhabra/deepdive`. With Smart App Control on, don't use
   **Code > Download ZIP**: Windows also [blocks `.bat` files that come from a download](https://support.microsoft.com/en-us/topic/smart-app-control-has-blocked-an-app-with-a-dangerous-file-extension-60343058-66f2-4548-b978-e484e13abe89).
3. Double-click **`run.bat`** in the new `deepdive` folder.

The first start takes a few minutes: it makes its own Python environment in `.deepdive\venv` in your user folder
and installs what it needs there. Later starts take a second or two, and the setup only runs again when
`requirements.txt` changes. The small black window closes by itself once Deepdive is up; Deepdive keeps running. The
window needs the WebView2 runtime, which Windows 11 already has.

### macOS

Get `Deepdive.dmg` from the [Releases](../../../releases) page (Apple silicon, M1 or later) and drag Deepdive into
Applications. It isn't signed by Apple, so the first time macOS says "Not Opened": press **Done** (not Move to
Trash), then go to **System Settings > Privacy & Security** and choose **Open Anyway**. Deepdive then asks for
**Screen Recording** and **Accessibility** (see the first start below), and macOS asks for the microphone when you
first use it. Or run from source: `sh run.command`, with Python 3.10 or newer.

After that macOS asks once more whether Deepdive may access your screen directly: press **Allow**. It asks this again
every month or so.

The window, the permissions, and seeing, clicking, typing and teaching are checked on GitHub's Macs (macOS 15 and 26),
with set answers in place of a real model. Live talk has not been tried on a Mac yet; please report what happens.

## 2. The first start

A short introduction asks a few things. You can change all of them later in **Settings** (the sliders icon).

1. **A model.** Pick a provider and paste its key (below). It is saved in this computer's keychain unless you switch that off.
   **Demo (no key)** shows how it works with made-up answers.
2. **What is private.** Apps and sites you name here are blacked out before any picture leaves your computer.
3. **Your microphone.** Press **Test** and speak: the meter should move. Nothing is recorded or sent during the test.
4. **On a Mac: Screen Recording and Accessibility.** Press **Allow** and switch Deepdive on in the list that opens. macOS
   uses a new permission only after Deepdive is opened again, so Deepdive reopens itself when you finish.

## 3. Add a key

Deepdive has no account, and nothing you ask passes through a server of ours. It sends requests straight to the provider you choose, and that provider
bills you. Paste the key in **Settings > Model > API key**, then press **Choose** to see which models the key can use.
Pick one that can read pictures.

| Provider | Where to get a key | Notes |
| --- | --- | --- |
| Claude (Anthropic) | [platform.claude.com](https://platform.claude.com) | Default model `claude-opus-5-5` |
| OpenAI | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | Also gives the best live talk |
| Gemini (Google) | [aistudio.google.com](https://aistudio.google.com) | Also has live talk |
| OpenRouter | [openrouter.ai/keys](https://openrouter.ai/keys) | Many models behind one key |
| Ollama | No key: install [Ollama](https://ollama.com) and a vision model | Everything stays on your computer |

Leave **Save the key in this computer's keychain** on, or you'll paste it again at every start. The key goes into
Windows Credential Manager (or the macOS Keychain), never into a file of Deepdive's. Never paste a key anywhere
else: not into a chat, an email or a support request.

## 4. First requests

Type in the box at the bottom and press Enter, or press the microphone button and speak.

**Ask** (answers, never touches anything)

- *What does this error mean?*
- *Sum up this page in three lines.*

**Teach** (shows you the steps with circles and arrows; you click)

- *How do I add a page number in Word?*

**Do** (clicks and types for you)

- *Open Spotify and play Blinding Lights by The Weeknd.*
- *Open Chrome and find the cheapest domain for deepdive.*
- *Find the cheapest one-way flight from Delhi to Paris tomorrow.*

Do mode starts as a **practice run**: it says what it would do without doing it. Turn on **Really click and type**
beside the request box to let it act. It asks before every action until you turn that off in Settings, and always
asks before anything that could send, pay or delete. It looks things up; it does not buy or book unless you ask for
exactly that.

**To stop it:** press **Esc twice**, or move the mouse, or press the stop button.

## 5. The small icon

A glass icon sits on your desktop while Deepdive runs.

- **Click** it to open or hide the window. Deepdive keeps working while the window is hidden and shows the answer
  beside the icon. **Ctrl+Alt+D** (Control+Option+D on a Mac) does the same from any app.
- **Right-click** it for Talk, Ask about a part of the screen, Stop what it's doing, Hide the window and Quit Deepdive.
- **Drag** it anywhere.
- To have it there whenever you use the computer, turn on **Settings > On the desktop > Open when the computer starts**.

To close Deepdive completely, press **×** at the top of the window, or right-click the icon and choose **Quit Deepdive**.

Next: the [user guide](guide.md) covers everything else.
