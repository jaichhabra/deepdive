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

## Todo


### App shell (Tauri)
- [ ] `src-tauri` crate, single instance, `--doctor` / `--mcp` / `--uninstall` flags (§2)
- [ ] Main window: frameless, always on top, UI from `../deepdive/deepdive/ui` with a Tauri bridge (§15)
- [ ] Controller: state/save/run/stop/answer/next_step/past/memories/forget/fresh/tuck… (§15)
- [ ] Keys in the OS keychain (§11)
- [ ] Providers: Demo, Claude (streaming), OpenAI-compatible (OpenAI, OpenRouter, Gemini, Ollama), model list (§11)
- [ ] Overlay window: ring, circle, arrow, click-through (§17)
- [ ] Desktop icon window: glass / Dip, speech card, menu, moods, position (§16)
- [ ] Global keys: Esc×2, Ctrl+Alt+A, Ctrl+Alt+E, Ctrl+Shift+Space (§8.4, §14)
- [ ] Mouse-moved stop, own windows step aside (§6.4, §8.4)

### macOS platform
- [ ] Screen capture, window list, per-window capture (§6.1, §14)
- [ ] Mouse / keyboard injection (§14)
- [ ] Accessibility elements, press, fill, name_at (§7)
- [ ] Permissions check and request, onboarding page (§14)
- [ ] Launch apps, open URLs in a named browser, sticky browser (§8.6)

### Windows platform
- [ ] Capture, window list, SendInput, UI Automation, credential manager, mutex (§14)

### Voice
- [ ] Microphone, end-of-speech, mic test (§10.1)
- [ ] Speech to text: OpenAI API, local Whisper (§10.1)
- [ ] Read answers aloud (§10.2)
- [ ] Talking to the icon, wake phrase (§10.3, §10.4)
- [ ] Live talk: OpenAI / Gemini realtime, echo gate, look/act tools; turn-taking for others (§10.5)

### Other
- [ ] Doctor (§12)
- [ ] MCP server over stdio (§13)
- [ ] Packaging: .dmg, Windows installer, CI for both (§20)
