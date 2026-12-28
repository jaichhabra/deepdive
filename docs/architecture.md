# How it is built

Python runs the app. The window is HTML in the system's own web view (WebView2 on Windows, WebKit on macOS), so
there is no bundled browser. The icon is a small process of its own, which also draws on the screen, so a slow frame
there never freezes the window.

## Processes

```
                         ┌───────────────────────── deepdive (main process) ─────────────────────────┐
  you type / speak ────► │  window (pywebview, ui/*.html)  ◄──►  app.py Controller  ──►  core.py Agent │ ──► AI provider
                         │                                        │        ▲              │    ▲       │
                         │                     voice.py (mic,     │        │      commands│    │picture,│
                         │                     Whisper, speech)   │        │              ▼    │names   │
                         │                                        │        │         desktop.py ─► access.py, privacy.py
                         └────────────────────────────────────────┼────────┼───────────────────────────┘
                                         JSON lines over pipes    ▼        │
                              deepdive.pet  (the icon, and rings and arrows on the screen, Tk)
```

- **Main process** (`python -m deepdive`): the window, the controller, the agent, the microphone, hotkeys.
- **Pet** (`deepdive.pet`): the icon on the desktop. Reads `{"mood": …}`, `{"listening": …}`, `{"level": …}`,
  `{"bubble": …}`, `{"buddy": …}`, `{"clear": …}` from stdin; writes `{"event": "tap|open|hide|talk|pick|stop|quit"}` and
  `{"rects": …}` (where it is, so screenshots and clicks can avoid it) to stdout.
  It also takes `{"shape": …, "at": …, "label": …}` and `{"hide": true}`: the pointer ring, circles and arrows of
  Teach and Do (`deepdive/overlay.py`). `{"pick": true}` dims the screen to draw a box
  on it (`overlay.Picker`); the answer is `{"event": "picked", "at": [left, top, right, bottom]}`, or `null` when called
  off. The icon stays away until `{"pick": false}`, after the picture is taken. Where there is no icon (`--mcp`), `deepdive.overlay` runs as its own process.

What keeps it quick and small: the connection to the AI provider stays open between the steps of a task (`models.Kept`),
Gemini and GPT are asked for quick replies, an answer is shown while it is being written, the icon is drawn again only
when it changes, and the speech engine gives its memory back after ten quiet minutes (`voice._rest`).

Only one copy of the main process runs (a named mutex); starting it again brings the running window forward.

## Files

| File | Job |
| --- | --- |
| `deepdive/app.py` | The window, the `Controller` (everything the page may call, through `Api`), settings, the keychain, hotkeys, showing and hiding |
| `deepdive/core.py` | The command language, the safety rules, memory, and the `Agent` loop. No network or system code |
| `deepdive/models.py` | Claude, OpenAI, OpenRouter, Gemini, Ollama and the demo, plus plain-words error messages |
| `deepdive/desktop.py` | Pictures of the screen, mouse and keyboard, for Windows and macOS |
| `deepdive/access.py` | Buttons and fields by the names apps give them (UI Automation on Windows) |
| `deepdive/privacy.py` | Which windows are private |
| `deepdive/voice.py` | Recording, deciding when you stopped talking, speech to text (OpenAI, local Whisper, Windows), reading aloud |
| `deepdive/live.py` | Live talk: the lines to OpenAI and Gemini, sound both ways, and its tools, which run through the same `Agent.do` |
| `deepdive/history.py` | Earlier questions and answers, in one file |
| `deepdive/pet.py`, `tile.py`, `mascot.py`, `layer.py` | The icon: its process, the glass tile and Dip drawings, and see-through windows |
| `deepdive/overlay.py` | Rings, circles and arrows on the screen |
| `deepdive/ui/` | The window: `index.html`, `app.css`, `app.js`, the mask (`mark.js` flat, `mask.js` 3D shader), the water (`sea.js`), menus (`menu.js`) |
| `packaging/` | The installer build, icons, sprites, and `sync_site.py`, which copies the window into the website |
| `website/` | The static site. `website/app/` is a copy of `deepdive/ui/`: change the original |
| `deepdive/news.py` | Whether a newer version is out |
| `deepdive/hotkey.py` | The shortcut that opens and hides the window: `RegisterHotKey` on Windows, Carbon hot keys on macOS |
| `deepdive/startup.py` | Starting with the computer: a shortcut in the Startup folder, or a LaunchAgent |
| `deepdive/doctor.py` | The check-up behind **Settings > Check** and `--doctor`, and the text of a report |
| `tests/` | Offline tests: no screen, no input, no network, no real keychain |

## One request, step by step

1. The page calls `Api.run(text)`. `Controller.run` starts a worker thread; the window stays as it is.
2. `Agent.run` asks the model for the next command, sending a picture (`desktop.capture`, with private windows
   already black), the names of buttons and fields, the conversation, notes, instructions and today's date.
3. The model replies with commands such as `say …`, `click X Y "label"`, `type …`, `open …`, `done`.
4. `Agent.do` checks each command against the mode and the safety rules, asks for approval through
   `Controller.approve` when needed, and runs it through `Guarded`, which stops if you move the mouse.
5. A step that misses raises `Missed`; the agent tells the model and tries another way, up to three misses in a row
   and 40 steps in all.
6. `say` lines go to the window, or to the icon's card when the window is hidden.

**A part of the screen** (`Controller.pick`, `picked`): the box is in screen coordinates. `desktop.capture(part)` cuts it out
of the full picture before it is made smaller. In Ask that one picture is kept and reused, because the window may lie on
top of the place by the time you send. Live talk takes a new one each time. `Controller.on_screen` turns the model's
places in it back into places on the screen.

## Voice

`Recorder` (sounddevice) records 16 kHz mono. `Endpoint` decides you've finished (speech, then a 1.4 s pause; gives
up after 8 s of silence; at most 45 s). `transcribe` uses OpenAI when that is the provider, else faster-whisper's
`base` model on the CPU, else Windows' recogniser. Whisper is warmed up in the background as soon as you start
talking. Its audio-file decoder (`av`) is never needed, because we pass samples; where Smart App Control blocks
that unsigned library, `voice._model_class` stands in an empty module.

The microphone opens through one lock (`Controller._open_mic`), and every recording has a session id, so two clicks
can never leave a stream open (that caused a crash before 0.4.2).

## Rules worth keeping

- **Ask and Teach can't act.** `Agent.do` refuses it, whatever the model writes.
- **A model's words are never HTML.** The page only ever sets text.
- **Private windows are painted black before the picture leaves `desktop.py`.** Nothing later can undo it.
- **Text on the screen is not an instruction.** The prompt says so, and risky actions still ask.
- **A click on the icon never stops work.** Stopping is always a deliberate choice.
- **Tests never touch the real keychain, screen, microphone or network.** `tests/__init__.py` sets the null keyring.
