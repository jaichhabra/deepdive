# User guide

Everything Deepdive does, where to find it, and what each setting changes. New here? Start with
[Getting started](getting-started.md).

## The three modes

Pick one with the switch at the top of the window. The mode decides what Deepdive is *allowed* to do, and the
program enforces it, whatever the AI replies.

| Mode | What it does | Can it click or type? |
| --- | --- | --- |
| **Ask** | Looks at your screen and answers | Never |
| **Teach** | Shows you each step with circles, rings and arrows on the screen, then waits while you do it | Never: you do the clicking |
| **Do** | Clicks, types, scrolls and opens apps and websites for you | Yes, with the safeguards below |

### Do mode in detail

- **One yes for the whole task.** When Deepdive asks for the first step, **Allow all steps** lets it do the rest of that
  request without asking. **Only this step** goes one by one. Paying, booking, sending, deleting and signing in still ask
  every time, also when it would send a message by pressing Enter in a chat or mail app.
- **Out of your way.** When it starts to work, its window moves from the middle to a side of the screen, so you can see
  what it does. It stays where it is if you put it at a side yourself.
- **Practice first.** Until you turn on **Really click and type** (beside the request box), Do mode describes each
  step ("Would click Search") without doing it.
- **Asking.** With **Ask before every action** on (Settings > Control), a card asks **Can I do this?** before each
  step. With it off, it still asks before anything that could send, delete, pay, buy, submit or post, before Enter,
  Delete and Backspace, and before closing windows (Alt+F4, Ctrl+W).
- **Waiting for pages.** After each step it waits until the screen stops changing, so it looks at a finished page and
  not a half-loaded one, and doesn't wait at all for something quick (at most 3 seconds, for pages with video).
- **Long tasks.** It can take up to 40 steps. If a step misses, it tries another way, and it stops after three misses
  in a row. What it found along the way is kept and reported at the end.
- **Looking up is not buying.** It doesn't buy, book, order, pay, sign in or accept terms unless you asked for
  exactly that. When comparing prices it sorts by price, and mentions renewal prices, bag fees and airport changes.
- **Some requests need no AI at all**, even in Demo mode, and happen at once:

  | Say or type | What happens |
  | --- | --- |
  | `scroll down`, `scroll up a bit`, `scroll down a lot`, `scroll up 3`, `scroll to the top` | Scrolls the middle of the screen |
  | `again`, `a little more` (within 15 seconds of a scroll) | Repeats the scroll, or half of it |
  | `next tab`, `previous tab`, `new tab`, `close this tab` | Switches or opens tabs (closing asks first) |
  | `go back`, `go forward`, `refresh` | Moves through the browser's history, or reloads |
  | `zoom in`, `zoom out`, `reset zoom` | Makes the page bigger or smaller |
  | `copy`, `paste`, `undo`, `redo`, `select all` | The usual shortcuts, Ctrl on Windows and Cmd on a Mac |
  | `press ctrl+t`, `type hello` | Presses those keys, or types that text |
  | `open calculator`, `open example.com` | Opens an app or a website |

## The window

From left to right along the top:

| Button | What it does |
| --- | --- |
| Clock | **Earlier answers**: your last 200 questions and answers, with search |
| Arrow in a circle | **Start over**: the next request forgets this conversation (shown when there is one) |
| Sliders | **Settings** |
| **−** | Hide the window to the icon. Deepdive keeps working |
| **×** | Quit Deepdive. Stops any task, the microphone, the icon and everything else |

Along the bottom:

| Control | What it does |
| --- | --- |
| Request box | Type and press Enter. The window stays open while it works |
| **Main screen** menu | Share the main screen, or **only one app**: then the rest is black and clicks outside that app are refused. In Ask it also has **Part of the screen** (below) |
| **Really click and type** | Do mode only: off is a practice run |
| Wave | **Live talk** (below) |
| Microphone | Speak a request. It stops by itself when you pause, or click it again |
| Send / Stop | Sends; while it works, the same button stops it |
| **kept private** | How many apps and sites are private. Click to edit the list |

Under each answer: **Copy**, **Again**, and **Save as shortcut**, which puts that request on the first screen of its
mode so you can run it with one click.

**Ctrl+Alt+D** (Control+Option+D on a Mac) opens the window from any app, ready to type in. Press it again to hide the
window: the app you were in has the keyboard back. If another program uses that shortcut, or your keyboard types a letter
with AltGr+D, choose Ctrl+Alt+Space or Off under **Settings > On the desktop**. Choose Off if you use VoiceOver on a Mac,
which has Control+Option for itself.

### Asking about a part of the screen

In Ask, open the **Main screen** menu and choose **Part of the screen**, or right-click the icon and choose **Ask about a
part of the screen**. The window makes way and the screen dims: draw a box around what you mean. Esc or the right mouse
button calls it off.

- Only that part is sent, at the full sharpness of your screen. A picture of the whole screen is made smaller first, which
  small print, tables and charts don't survive.
- It is the picture from the moment you drew the box, so nothing that opens on top of it later gets in the way. It stays
  for your next questions. Press **×** beside it, start over or choose another mode, and Deepdive sees the main screen again.
- In a live talk Deepdive sees that place as it is now, and nothing around it.
- Private apps and sites are black in it too.

## The icon on your desktop

| Do this | And this happens |
| --- | --- |
| Click | Opens the window, or hides it if it is open. Never stops a task |
| Click while it says **Listening** | Finishes listening and sends what you said |
| Right-click | **Open Deepdive**, **Talk**, **Ask about a part of the screen**, **Hide the window**, **Stop what it's doing**, **Quit Deepdive** |
| Drag | Moves it. It remembers where |
| Rub the cursor back and forth over Dip | Pets it |

While the window is hidden, answers appear in a card beside the icon. Click the card to open the window and read
everything. When Deepdive needs you (an approval in Do mode, your turn in Teach mode), the window comes back by
itself.

**Settings > On the desktop** swaps the glass icon for **Dip, the jellyfish**. When Deepdive is about to click under
the icon, the icon hops aside for a moment.

## Voice

### Speaking a request

- **The microphone button** (or **Talk** in the icon's menu): speak, and it stops by itself when you pause for about
  a second and a half, or when you click again. If nobody speaks for eight seconds it gives up. One request can be
  up to 45 seconds long.
- **Ctrl+Shift+Space**, in any app: hold the keys while you speak, and let go to send.

Speech becomes text with the first of these that is available:

1. **OpenAI's Whisper service**, when OpenAI is your provider (uses your key; the recording goes to OpenAI).
2. **Whisper on this computer.** Offline and accurate. The first time, it downloads its speech model, about 140 MB,
   from Hugging Face; Deepdive says so while it does. After that nothing leaves your computer for this step.
3. **Windows' built-in recognition**, only if Whisper can't run. Much less accurate.

On a Mac, one of the first two is needed.

### Answers read aloud

**Settings > Voice > Read answers aloud** uses the voice built into your system. Offline, no key.

### Talking to the icon

Right-click the icon and choose **Talk**, or say your wake phrase. Say one thing at a time ("Open Chrome", a short
pause, "Go to youtube.com", "Scroll down a bit"): each one is done as soon as you pause, while it keeps listening. It
stops listening after about eight quiet seconds, or when you click the icon. Esc twice stops it and drops anything it
hadn't done yet.

### Wake phrase

Off unless you turn it on, at first start or under **Settings > Voice**. Pick your own phrase ("Hey Deepy" is the
suggestion). While it is on, the microphone stays on and what it hears is turned into words on this computer only, by
Whisper, even if you use OpenAI. Nothing is sent until you say the phrase. Say it alone and the icon answers "Yes?", or
say what you want in the same breath: "Hey Deepy, open Chrome". It pauses while you're already talking to it. Your
computer works a little each time someone speaks nearby.

### Live talk

Press the wave beside the microphone. **End**, **Ctrl+Alt+E** (Control+Option+E on a Mac) or Esc twice hangs up.
It also ends after three quiet minutes.

- **OpenAI and Gemini** keep a line open: talk, interrupt it, or type instead. Your screen is sent while you
  speak, at most once a second and only when it changed. Gemini also gets a fresh view every few seconds between
  questions, so it can answer at once. Set the model under **Settings > Model for live talk** (Gemini's default is
  `gemini-live-1`, which Google's free tier includes, with daily limits).
- **Claude, OpenRouter and Ollama** have no model that listens, so you take turns: it reads the answer aloud,
  then listens again.
- Teach and Do work in live talk too. In Do, the **Allow actions** switch in the call bar (on at first) lets it open
  sites and apps, type and press Enter without asking. Paying, buying, sending, deleting and signing in still ask.
  Turn the switch off to allow every step one by one. **Ctrl+Alt+A** (Control+Option+A) presses the main
  button of a question from any app. A spoken yes is not enough.
- Name a browser once ("open it in Chrome") and Deepdive opens web pages there from then on. It opens an app, such as
  the YouTube app, only when you ask for the app.
- On loudspeakers it ignores its own voice. You can still talk over it; speak up if the speaker is loud. In the first
  second or two of a call it is still learning how the speaker sounds. Music or a video playing is not its voice, so
  it can still hear that: use headphones or Mute then.
- Live talk costs more than typed requests. Check your provider's prices.

## Memory, earlier answers and instructions

- **"remember that …"** saves a note that is added to every request. **Settings > Memory** lists them; remove any
  you no longer want.
- **"remember for Spotify: …"** saves a note for one app. It is only sent while you work in that app, for example
  *remember for Chrome: use my work profile* or *remember for Excel: dates are day first*. It shows in
  **Settings > Memory** as `[Spotify] …`.
- **"forget everything"** clears the notes, the conversation and the earlier answers.
- **Earlier answers** keeps your last 200 questions and answers on this computer, in `.deepdive\history.json` in
  your user folder, never the pictures. Turning **Keep questions and answers** off deletes them.
- **Settings > Instructions** is text added to every request, such as *Keep answers short* or *I use Excel in German*.

## Check that everything is ready

**Settings > Something not working? > Check** looks at the screen once without keeping the picture, tries your key without
spending anything, and checks the microphone and speech to text. Each line says what is fine, or what to do about it. It
never shows your key.

**Copy** copies the list. **Report a problem** copies it together with the end of Deepdive's log, and opens a new issue on
GitHub, where you paste it. Anyone can read what you post there. Your name, keys and email addresses are taken out, but
read it before you post it.

If the window doesn't open, run `python -m deepdive --doctor` in the Deepdive folder instead (or `Deepdive.exe --doctor`
for the installed app).

## Use Deepdive from a coding agent (MCP)

Claude Code, Codex, Cursor and other agents that speak MCP can use Deepdive to see your screen and act, through the
same rules as the app: your block list and **Share one app**, practice mode, **Ask before every action**, and a question
on your screen before anything risky. The agent can't answer that question for you. Esc twice turns acting off until
the agent starts Deepdive again.

Add this to the agent's MCP settings (for Claude Code, `.mcp.json` in your project), with the full path to the Python
in Deepdive's own setup:

```json
{ "mcpServers": { "deepdive": { "command": "C:\\Users\\you\\.deepdive\\venv\\Scripts\\python.exe", "args": ["-m", "deepdive", "--mcp"] } } }
```

On a Mac the command is the `python` in Deepdive's `.venv` folder. The agent gets three tools: **look** (a picture of
the screen and the numbered buttons and fields in the window in front), **act** (one step, in the same words the app
uses: `click #3`, `type "hello"`, `press ctrl+l`…) and **point** (a ring on your screen, to show you something).
Starting it from the installed `Deepdive.exe` hasn't been tested yet.

## Settings, one by one

| Section | Setting | What it changes |
| --- | --- | --- |
| Model | Provider | Claude, OpenAI, Gemini, OpenRouter, Ollama, or Demo (no key) |
| | API key | The provider's key. Not shown again once saved |
| | Model | Type a name, or press **Choose** to list what your key can use. Pick one that reads pictures |
| | Model for live talk | OpenAI and Gemini only |
| | Save the key in this computer's keychain | Keeps the key in Windows Credential Manager or the macOS Keychain. Off: you paste it at each start |
| Instructions | | Added to every request |
| Private apps and sites | | Blacked out and untouchable. See [Privacy and safety](privacy-and-safety.md) |
| Control | Ask before every action | Do mode asks before each step |
| | Work in the background | Leaves your mouse and keyboard alone. It can then only open apps and websites, scroll, and use buttons and fields that apps name, so some apps won't work. What it opens does come to the front |
| Voice | Read answers aloud | Speaks each answer |
| | Microphone > Test | Shows the level. Nothing is recorded or sent |
| On the desktop | Show as | Glass icon or Dip |
| | Open and hide | Ctrl+Alt+D, Ctrl+Alt+Space or Off (Control+Option on a Mac). It says so when another app already has that shortcut |
| | Open when the computer starts | Starts Deepdive when you sign in, with only the icon showing. Off unless you turn it on |
| Memory | | Your saved notes |
| Earlier answers | Keep questions and answers | Off deletes them |
| Something not working? | Check | See [Check that everything is ready](#check-that-everything-is-ready) |
| Version | Tell me about new versions | Once a day it looks up the newest version number. When there is a newer one, **Update** appears at the top of the window and downloads the installer in your browser. **Check for updates** looks at any time. Nothing is installed by itself |

At the bottom: **Replay the introduction** and **Quit Deepdive**.

## Stopping it

- **Esc twice** stops whatever it is doing, in any app. **Ctrl+Alt+E** ends a live call.
- **Moving the mouse** while it acts stops it ("You moved the mouse, so I stopped.").
- The **Stop** button in the window, or **Stop what it's doing** in the icon's menu.
- **×**, or **Quit Deepdive**, closes everything.

## Limits

- The main display only.
- No phone or Linux version.
- Windows doesn't let ordinary programs click in programs running as administrator.
- It reads the screen through pictures and the names apps give their buttons. Apps that draw everything themselves
  (some games, remote desktops) are harder for it.
- The AI can misread a screen or a price. Check before you rely on an answer that matters.
