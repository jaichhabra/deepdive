# Using Deepdive

Help with whatever is on your screen, for Windows and macOS.

- **Ask**: the window hides, a small icon listens, and the answer appears beside it. Never acts.
- **Teach**: one step at a time, with circles and arrows on your screen. You do the clicking.
- **Do**: it clicks and types for you, after a practice run if you like.

## Run

- **Windows, installer:** `website/download/Deepdive-Setup.exe`. It is not signed, so Windows warns about
  it, and PCs with Smart App Control block it. Use the next way there.
- **Windows, with Python 3.10 or newer:** double-click `run.bat`. Needs the WebView2 runtime, which
  Windows 11 includes.
- **macOS, with Python 3.10 or newer:** `sh run.command`. Under System Settings > Privacy & Security allow
  your terminal: Screen Recording, Accessibility, Input Monitoring and Microphone. Not yet tested on a Mac.

## Use

The first start asks for a model (Claude, OpenAI, OpenRouter, Gemini or Ollama, or a demo without a key),
its key and what is private. All of it can be changed in Settings.

- Click the icon to open or hide the window. Deepdive keeps working while it is hidden, and the icon shows the answer.
- Right-click the icon to talk, stop what it's doing, or quit. Drag it to move it.
- The microphone button listens in the window. It stops by itself when you pause, or click it again.
- The × at the top of the window quits Deepdive and stops everything. The − hides it to the icon.
- Settings > On the desktop swaps the glass icon for Dip, the jellyfish. Rub its head to pet it.
- Hold **Ctrl+Shift+Space** to talk in any mode.
- `remember that ...` saves a note; Settings lists them. `forget everything` clears the notes, the conversation and the earlier answers.
- `scroll down`, `press ctrl+t`, `type hello`, `open calculator` and `open example.com` need no model in
  Do mode.

## Models, earlier answers and shortcuts

- In Settings, paste your key and press **Choose** to see the models it can use. Pick one that can read pictures.
- Under an answer: **Copy**, **Again**, and **Save as shortcut**, which puts the request on the first screen of that mode.
- The clock at the top opens **Earlier answers**: the last 200, with search. They are stored in
  `.deepdive/history.json` in your user folder, without pictures. Turning them off in Settings deletes them.
- **Start over** makes the next request forget the conversation. What you asked it to remember stays.

## What it can see and touch

- **Main screen, or only one app** (in the request box). With one app, the rest is black and
  clicks elsewhere are refused.
- **Private apps and sites** in Settings: matching windows are blacked out, and clicking, typing or opening them is
  refused. It matches **window titles and program names**, so a website is covered only while its tab title
  contains the name. It does not cover notifications, or what another app quotes from a private one.
- **Work in the background**: your mouse is left alone. It can then only scroll and use buttons and fields
  it finds by name, so it cannot use apps that do not name them.
- Pictures go to the model you pick, with the names of buttons and fields. Password fields are left out of
  those names. Use Ollama to keep everything on your machine.

## Stopping and safety

- **Esc twice** stops it. So does moving the mouse between two actions.
- Ask and Teach cannot click or type; the program refuses it, whatever the model says.
- Do mode starts in **practice** and **asks before every action**. With asking off it still asks before
  things like send, delete, pay, Enter and opening addresses. It checks the button's real name where the app
  gives one, and otherwise the name the model reports, so it can miss.
- Text on a web page or document can try to steer the model. Watch what you allow.

## Voice input

Uses the first of: OpenAI (with its key), `faster-whisper` if you install it, or Windows' built-in
recognition (offline, not very accurate). macOS needs one of the first two.

## Live talk

Press the wave beside the microphone. Press **End**, or Esc twice, to hang up. It ends by itself after three quiet minutes.

- **OpenAI and Gemini** keep a line open: talk, interrupt, or type instead. The screen is sent while you speak, at
  most once a second and only when it changed. The models are `gpt-realtime-2.1` and `gemini-4-live`; change them in
  Settings > Model when a newer one is out.
- **Claude, OpenRouter, Ollama** have no model that listens here. You take turns: it reads the answer aloud, then listens again.
- Teach and Do work too, with the same limits. A spoken yes is not enough for something risky: press **Allow once**.
- Use headphones if it interrupts itself. On loudspeakers it ignores quiet sounds while it talks.
- It costs more than typed requests. Check the prices of your provider.

## Making changes

| What | Where |
| --- | --- |
| The logo, and Dip | `deepdive/ui/mark.js` (and `deepdive/tile.py` for the desktop), `packaging/dip.js`, then `python packaging/sprites.py` |
| The window | `deepdive/ui/` |
| The website | `website/`, then `python packaging/sync_site.py` to refresh the demo in it |
| The installer | `python packaging/build.py` (on a Mac it makes a .dmg; never tried) |
| Tests | `python -m unittest discover -s tests -t .` |

See the website with `python -m http.server --directory website`.

## Limits

Main display only. No wake word, no phone or Linux version. Windows blocks input to programs
running as administrator.
