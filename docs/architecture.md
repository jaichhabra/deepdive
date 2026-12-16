# How it is built

Python runs the app. The window is HTML in the system's own web view, so there is no bundled browser.

```
your words ─► app.py (Controller) ─► core.py (Agent) ─► models.py ─► the AI you picked
                                         │   ▲
                              commands   ▼   │ picture, names of buttons
                                      desktop.py ─► access.py (named buttons), privacy.py (black-outs)
```

| File | Job |
| --- | --- |
| `deepdive/app.py` | The window, hotkeys, settings and everything the page may call (`Api`) |
| `deepdive/core.py` | The command language, the safety rules, memory and the agent loop. No network or system code |
| `deepdive/desktop.py` | Pictures of the screen, mouse and keyboard, for Windows and macOS |
| `deepdive/access.py` | Buttons and fields by the names apps give them |
| `deepdive/privacy.py` | Which windows are private |
| `deepdive/models.py` | Claude, OpenAI, OpenRouter, Gemini, Ollama and the demo |
| `deepdive/live.py` | Live talk: the lines to OpenAI and Gemini, the sound both ways, and its tools, which run through the same `Agent.do` |
| `deepdive/history.py` | Earlier questions and answers, in one file |
| `deepdive/voice.py` | Recording, speech to text, reading aloud |
| `deepdive/pet.py`, `tile.py`, `mascot.py`, `layer.py` | The icon on the desktop (its own process) |
| `deepdive/overlay.py` | Rings, circles and arrows on the screen (its own process) |
| `deepdive/ui/` | The window itself: `index.html`, `app.css`, `app.js`, the mask (`mark.js` flat, `mask.js` in 3D), its sounds (`sound.js`), the water (`sea.js`), the menus (`menu.js`) |
| `packaging/` | The installer, the sprites, and `sync_site.py`, which copies the window into the website |
| `website/` | The site. `dive.js` is the dive that follows your scroll, with the shader from `mask.js`. No library. `website/app/` is that copy: change `deepdive/ui/` instead |

## Rules worth keeping

- **Ask and Teach cannot act.** `Agent.do` refuses it, whatever the model writes.
- **A model's words are never HTML.** The page only ever sets text.
- **Private windows are painted black before the picture leaves `desktop.py`.** Nothing later can undo it.
- **Text on the screen is not an instruction.** The prompt says so, and risky actions still ask.
