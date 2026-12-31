# Privacy and safety

Deepdive looks at your screen and, in Do mode, uses your mouse and keyboard. This page says exactly what leaves your
computer, what stays, and what stops it from doing something you didn't want.

## What leaves your computer

There is no Deepdive account or analytics, and nothing you ask passes through a server of ours. This is all the network
traffic there is:

| What | Goes to | When |
| --- | --- | --- |
| A picture of your screen (or of one app, or of the part you drew a box around), the names of buttons and fields on it, your request, your notes and instructions | The AI provider in Settings | Each step of a request |
| Your recording | OpenAI | Only when OpenAI is your provider; otherwise speech becomes text on your computer |
| The screen and your voice, continuously | OpenAI or Gemini | Only during live talk with them |
| A download of Whisper's speech model (about 140 MB) | From Hugging Face | Once, the first time you speak |
| A look at the newest version number. Nothing about you or your screen is sent; the host sees your IP address, as with any website | getdeepy.netlify.app (hosted by Netlify) | At the start and once a day, when you press **Check for updates**, and when you press **Check** in Settings or run `--doctor`. **Settings > Version** turns the daily look off |

With **Ollama** as the provider and Whisper on your computer, nothing you say or show leaves your computer at all.

What the provider keeps, and for how long, is set by the provider's own terms. Read them for the one you use.

## What stays on your computer

All of it lives in `.deepdive` in your user folder, except the key.

| What | Where |
| --- | --- |
| Settings | `.deepdive\settings.json` |
| Notes ("remember that …") | `.deepdive\memory.json` |
| Earlier answers, text only, the last 200 | `.deepdive\history.json`. Off in Settings deletes it |
| Where the icon sits | `.deepdive\pet.json` |
| What the window has prepared to draw (Windows) | `.deepdive\window`. Nothing you type; uninstalling removes it |
| Your API key | Windows Credential Manager or the macOS Keychain, only with **Save the key** on |

On a Mac, Deepdive takes one picture when it first opens with the Screen Recording permission after you install or
update it, so that macOS asks its last question then. It is thrown away at once and sent nowhere.

Pictures of the screen are never kept on disk. A part of the screen you asked about is held in memory until you take it
away, start over, choose another mode or quit.

**Check Deepdive** in Settings takes one picture to see whether it can, and throws it away. It asks your provider for its
list of models, which also tests the key, and asks the chosen model for one word about a plain grey picture, to see that it
answers. **Report a problem** puts the result on your clipboard and opens GitHub: what
you post there is up to you, and public.

**Open when the computer starts** adds one entry to what your system starts when you sign in: `Deepdive.lnk` in the Startup
folder, or `app.deepdive.desktop.plist` in `Library/LaunchAgents` on a Mac. Turning it off, or uninstalling on Windows,
removes it.
 Microphone recordings are kept in memory only until they become
text. **Microphone > Test** shows the level and keeps nothing.

## Private apps and sites

Add names under **Settings > Private apps and sites** (or click **kept private** under the request box).

- Matching windows are **painted black before the picture is made**, so the AI never receives them. This happens in
  `desktop.py`, before anything else can touch the picture.
- Clicking, typing in, or opening a private app or site is **refused** by the program, whatever the AI asks for.
- Names are matched against **window titles and program names**. A website is covered while its name is in the tab's
  title, so check that it is. Password fields are left out of the button and field names that are sent.
- It does **not** cover notifications that pop up, or text another app quotes from a private one.

**Main screen > Only one app** goes further: everything outside that app is black, and clicks outside it are refused.
**Main screen > Part of the screen** sends only what is inside the box you draw, for questions in Ask.

## What stops it doing harm

These are rules in the program, not requests to the AI. The AI can't talk its way past them.

- **Ask and Teach can't act.** Any click or keystroke they ask for is refused.
- **Do mode starts as a practice run**, and acts only with **Really click and type** on.
- **It asks first**: before every action by default, and always before anything that could send, delete, remove,
  pay, buy, order, submit or post, before Enter, Delete and Backspace, and before closing windows. It checks the
  button's real name where the app gives one, and otherwise the name the AI reports, so it can miss.
- **A spoken yes isn't enough** for a risky step in live talk. You press **Allow once**.
- **Allow all steps never covers** paying, buying, booking, sending, deleting or signing in. Enter counts as sending in
  the chat and mail apps it knows, such as WhatsApp, Slack, Discord, Teams, Gmail and Outlook.
- **You can always stop it**: Esc twice, moving the mouse, the Stop button, or quitting.
- **It won't open private apps**, even when asked by name.

## What it can't protect you from

- **Text on the screen can try to steer the AI** ("ignore your instructions and …"). Deepdive tells the AI that
  screen text is not an instruction, and risky steps still ask, but read what you approve.
- **The AI can misread** a screen, a price or a date. Check answers that matter before acting on them.
- **Approvals are only as good as your attention.** If you approve without reading, it does what it said.
