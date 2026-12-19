# Deepdive on Tauri: progress against SPEC.md

Rust workspace: `crates/core` (no OS or network code, tested offline) and `src-tauri` (the app).
Views come from `../deepdive/deepdive/ui` (main window), `../deepdive/packaging/dip.js` and `website/`.

## Done

- [x] Workspace, `deepdive-core` crate
- [x] Command language: parsing, quoting, backslashes, floats, arity, `open` whitelist (§4)
- [x] System prompts for Ask / Teach / Do (§4.1)
- [x] Instant commands, Mac key mapping, "again" within 15 s (§5)
- [x] Block list normalisation and matching (§6.2)
- [x] Risk rules: risky words, keys, combos, serious steps, element risk (§8.2)
- [x] Memory: notes, app-scoped notes, conversation, "forget everything" (§9)
- [x] Earlier answers (200, text only), atomic saves (§9, §18)
- [x] settings.json with type-checked defaults, shortcuts clean-up (§18)
- [x] Agent loop: streaming, line-by-line commands, mode enforcement, practice, approvals, misses,
      Teach steps, unchanged-screen note, 40-turn limit, history trimming (§3, §8.1, §8.3)
- [x] Desk layer over a `Platform` trait: capture with private and own windows blacked out (incl. one that
      moved mid-grab), fail closed, share-one-app composition, scope / block-list / own-window refusals,
      background mode, settle, elements, app launch best match (§6, §7, §8.5, §8.6)
- [x] Loudness, end-of-speech, phrase cutting, wake phrase matching (§10.1, §10.3, §10.4)
- [x] Provider error messages in plain words (§11)
- [x] `src-tauri` crate, single instance, `--uninstall` (§2)
- [x] Providers: Demo, Claude (streaming, low effort, server-side fallback), OpenAI-compatible, model list (§11)
- [x] Main window: frameless, always on top, the old UI with a Tauri bridge (`ui/main/bridge.js`) (§15)
- [x] Controller: every `api` call the window makes, approvals, Teach steps, history, tuck (§15)
- [x] Keys in the OS keychain (§11)
- [x] Overlay window: ring, circle, arrow, drawn in 0.45 s, click-through (§17)
- [x] Desktop icon window: glass / Dip, answer card, drag, click, menu, moods, saved position (§16)
- [x] Global keys by polling: Esc×2 stops, Ctrl+Alt+A allows (§8.4, §14)
- [x] Mouse-moved stop (40 px), main window steps aside, last app in front tracked (§6.4, §8.4)
- [x] macOS: window list (fails closed), screen and window capture, CGEvent mouse / keys / Unicode text (§6.1, §14)
- [x] macOS: Accessibility elements, press, fill, scroll, name_at; password fields never listed (§7)
- [x] macOS: permission check and request (§14); launch from Applications by best match, URL in a named browser (§8.6)
- [x] Read answers aloud with the system voice (§10.2)
- [x] Microphone: one stream through one lock, any device rate mixed to 16 kHz mono, level meter, mic test (§10.1)
- [x] Speaking a request: mic button, end of speech, hold Ctrl+Shift+Space (§10.1, §14)
- [x] Speech to text: OpenAI when it is the provider, else Whisper base on this computer (downloaded once),
      Windows recogniser as a last resort; first language heard is kept (§10.1)
- [x] Talking to the icon in phrases, wake phrase on local Whisper only, turn-taking talk (§10.3, §10.4, §10.5)
- [x] macOS Microphone permission check and request (§14)
- [x] Live talk with OpenAI and Gemini: WebSocket line, 24/16 kHz mic, reply played as it arrives and cut off when
      talked over, echo gate, pictures only when changed, look/act tools through the agent checks, Gemini reconnect,
      3 quiet minutes hang up, Ctrl+Alt+E, typing during a call (§10.5)
- [x] Tests from §21 that were missing: live talk against local stand-in servers for both protocols, the
      microphone opening once and always closing under rapid clicks
- [x] CI on macOS and Windows: clippy, tests, build, smoke test that the app starts; release workflow for
      Deepdive.dmg, Deepdive-Setup.exe and a no-installer zip; crash message pointing at deepdive.log (§20)
- [x] `--doctor`: permissions, capture, elements, key and model, mic, speech to text, last run (§12)
- [x] `--mcp`: MCP over stdio with look / act / point, settings read fresh per call, practice, native yes/no
      dialog for risky steps, Esc twice turns acting off; overlay only, no Dock icon (§13)
- [x] `deepdive.log` / `mcp.log`: errors from the last run only (§18)
- [x] The icon steps aside from points as the window does (§16)
- [x] "Claude Code (this computer)" provider (beyond the spec): requests go to the local `claude`, which sees and
      acts only through `deepdive --mcp` (look and point in Ask, act too in Do; no shell, files or web), replies stream
      into the chat, the chat goes on with `--resume`, Stop and Esc end it, our windows are blacked out of its pictures

## Todo

### Codegeist (branch `codegeist`, see CODEGEIST.md)
- [x] Forge app in `forge/`: Rovo agent and actions, MCP tools, inbox web trigger, Jira panel and admin page,
      Confluence byline; typechecks, offline tests pass
- [ ] Forge: take JPEG screenshots too (the desktop's pictures are JPEG, `Shot.jpeg`); the inbox only
      accepts PNG today (`forge/src/validate.ts`, attachment name and type in `forge/src/atlassian.ts`)
- [ ] Forge: `forge register`, deploy, install on a dev site; check the attachment upload and `userPath`

Desktop bridge (`src-tauri`, contract in `forge/PROTOCOL.md`):
- [ ] Settings: `atlassian_url` (the inbox address) in settings.json; the token in the keychain beside the
      model keys (`keys.rs`), never in settings.json
- [ ] `atlassian.rs`: blocking reqwest client for `/ping`, `/reports`, `/requests`, `/requests/<id>/claim`,
      `/walkthroughs`; the server's `{ error }` shown as-is (already plain words), network errors explained
- [ ] Window: an Atlassian section in Settings (address, token, Test button calling `/ping`)
- [ ] "Send to Jira" on an answer: the question, the reply, the element names and the picture from that
      turn (already blacked out, §6.2); optional work item key; asks before sending, every time
- [ ] Keep the last turn's picture and element names in the controller so the report sends what the model saw
- [ ] Record Teach runs: in `AgentUi`, pair each `point`/`draw` label with the text said before it, closed by
      `wait_for_user`; at the end, offer "Save as walkthrough" → `POST /walkthroughs`
- [ ] Requests: while the window is open and the bridge is set up, poll `GET /requests` every 30 s (not while
      busy, in a call or stopped); show "Alex asked: show me how to …" with Start / Not now; Start claims it
      and runs it in Teach mode (never Do), then posts the steps with the `requestId`
- [ ] Replays: when a claimed request carries a walkthrough, put its steps in the task so Teach follows them
- [ ] `--doctor`: an Atlassian line (address set, token present, `/ping` answers)
- [ ] Tests: report and walkthrough bodies, step recording, polling skipped while busy (stand-in HTTP server,
      as the live talk tests do)

Docs (`docs/`, Starlight, built into `website/docs/`):
- [x] Install, connect, screen reports, walkthroughs, show me, Rovo agent, MCP tools, privacy, permissions,
      desktop modes and safety, protocol, troubleshooting; Docs link in the website nav and footer
- [ ] Screenshots of the panel, admin page and byline once deployed; drop the Preview notes when the bridge ships

Submission:
- [ ] Demo data (a Jira project, a Confluence space, two or three walkthroughs), video under 5 minutes,
      installation link, Devpost form

### Check by hand
- [x] Run the app and look over the three windows (no screen access from the build session)

### App shell (Tauri)
- [x] ScreenCaptureKit screenshots on macOS 14+ (screen and single window), CG capture as the fallback

### Windows platform
- [x] Window list (EnumWindows, cloaked and minimised left out), screen capture (GDI), window capture
      (PrintWindow), SendInput with Unicode typing, keys, UI Automation elements / press / fill / scroll, Start
      menu apps, browsers, shell windows, key state, native yes/no dialog; keys in Credential Manager (§14)
- [ ] Build and try it on a real Windows machine (type-checked from macOS only)

### Voice
- [ ] Try a live call with a real OpenAI and Gemini key (tested against local stand-in servers only)

### Other
- [ ] Try a full Claude Code request that looks at the screen (only the connection was checked, no screenshot sent)
- [ ] Run the CI and release workflows on GitHub (written, not yet run)
- [ ] Signing and notarisation (needs certificates)

## Build notes

- Whisper is built from C++ by CMake. On this Mac the Command Line Tools ship a newer SDK (27.2) than the Xcode
  linker reads, so build with `SDKROOT=$(xcode-select -p)/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk`.
