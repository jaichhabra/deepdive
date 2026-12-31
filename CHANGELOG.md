# Changelog

## 0.7.4

New:

- **Allow all steps.** One press says yes to a whole task. It is now the main button of the first question, and
  Ctrl+Alt+A (Control+Option+A) does the same. **Only this step** still goes one by one. Paying, sending, deleting and
  signing in ask every time.
- **The window moves aside while Deepdive works,** from the middle to a side of the screen, so you can see what it does.
  It also steps off a result it would hide, such as the calculator's display, to the other side.

Fixed:

- **A sum in the calculator was pressed wrongly, over and over.** With Work in the background on, Deepdive pressed the
  number buttons one by one and mixed them up. It now enters the whole sum at once and reads the answer from the display.
- **Windows: an app from the Store was lost right after it opened,** such as the calculator, with Work in the background
  on. The request ended in "Click the app you want me to work in".
- **"Done" while something was missing.** Google Maps couldn't find a stop of a trip, or was offline, and Deepdive still
  said that the trip was on the map. It now reads such messages, puts it right (each stop with its city), or says what
  didn't work. It also looks at each page it opens before it opens the next.
- **Lists were cut off after their first line,** as in "The three cheapest flights are:" and nothing more, when the model
  wrote its answer over several lines.
- **Going round in circles.** Deepdive notices when it repeats the same steps, tries another way, and then stops and says
  so. A list that is open already isn't pressed again.
- **Flight prices say whether they are for one way or a round trip.** Without a return date it looks for one way.
- **Enter in a chat or mail app counts as sending,** so it asks even after a yes to all steps or in a call. **Book**,
  **Reserve**, **Subscribe** and **Donate** always ask too.

## 0.7.3

Fixed:

- **The window stayed empty while Deepdive started**, for a second or two on a quick computer and much longer on a slow or
  busy one. The page waited until its 3D water and mask were ready to be drawn. Now the page comes first and they follow.
- **Windows: every start prepared all of that again,** because the window's browser began with an empty folder each time.
  It now keeps what it prepared in `.deepdive\window`. That folder holds nothing you type, it begins anew if a start was
  cut off, and uninstalling removes it.
- **Until the page is there, the window shows Dip** and says that it is starting, also when the computer takes long.
  If the part of Windows that draws the window fails, it says that too, with what to do. Before, it stayed empty for good.
  A start that takes more than 10 seconds is noted in the log, with the part that was slow.
- **Windows: a slow network could hold up the page,** because its server on this computer looked up the computer's name
  first. Macs had this fix already.
- In dark mode, the window no longer flashes light blue as it opens.

## 0.7.2

Fixed:

- **With a Gemini key, clicks, rings and arrows landed beside what they meant.** Gemini names places on a scale from 0 to
  1000, and Deepdive took those numbers for pixels, in requests and in live calls. Only the buttons and fields that an app
  names were hit. In a test with real Gemini models, 0 of 9 clicks hit before and 8 of 9 now.
- **"Open Chrome" failed with Work in the background on** when no app had been clicked first, for example from an empty
  desktop. Every request ended in "Click the app you want me to work in".
- **Work in the background ended in errors.** The model wasn't told that it has no mouse and keyboard there. It tried to
  use them, and each try ended the request. Now it knows, a click on a spot presses the button there by its name, and a
  step that can't be done is tried another way. If the app it works in is closed meanwhile, the request goes on.
- **Windows: opening an app failed with "Cannot change thread mode after it is set"** whenever the model had to open it
  itself, for example as one step of a longer request.
- **Requests ended in a row of numbers** such as "(-2146233083, None, …)" when an app didn't answer or refused a click.
  Deepdive now tries another way, and what it can't get past it says in words.
- **The same page was opened again and again.** With Work in the background on, Deepdive looked at a new page before it
  had loaded, and took a popup of the browser ("Restore pages?") for the whole browser. It now waits until the page is
  there, sees the page behind the popup, and doesn't open an address twice in a row. One that stays empty is opened again.
- **It went round in circles between two pages** when the answer was far down on one of them, until time was up. It now
  goes straight to the word it needs on a long page, and stops opening what it has seen twice.
- **Prices were read before they were all there.** Google Flights shows some at once and goes on looking, and the three
  "cheapest" flights Deepdive named were not the cheapest. It now waits until the page has finished,
  opens "Cheapest" when that promises less than the list shows, and sorts the prices itself.
- **"Open Discord" without the app went on for two minutes** after its website was there. Now it says that the app isn't
  installed, opens the website and is done.
- An app that takes its time was ticked off before it had a window. Deepdive waits up to 20 seconds, and says so if there
  is still none.
- **Mac: buttons and links on pages in Chrome did nothing** in the background, and neither did new text in a field in
  Safari. Both browsers answered that it was done. Discord, Slack and VS Code offered nothing but their toolbar.
- Mac: the first time a downloaded app opens, macOS asks whether you're sure. Deepdive waited behind that question for a
  minute without a word. Now it tells you to answer it.
- Mac: apps were only found by their whole name, so "the Discord app" or "VS Code" failed. The names people use work now.
- **Every typed request failed with some Gemini models.** The list offered models that only take live calls, make music or
  draw, such as `gemini-live-1`. They are no longer offered, and if you had chosen one, Deepdive uses
  `gemini-flash-lite-latest` for requests instead. Live calls keep their own model.
- An app that isn't installed, such as Discord, is opened as a website instead of ending in an error.
- A few spoken words with an accent could be taken for another language ("Open Google Chrome" in Korean letters), and then
  nothing matched. A doubtful guess now gives way to a language this computer is used in.
- A model that is too busy to answer was reported as a problem with your internet connection.

Changed:

- **The demo can't be mistaken for the real thing.** The window says when it is on and has a button to choose a model. The
  introduction suggests Gemini, with a button to get Google's free key. A live call on the demo asks for a real model.
- Gemini needs no model name any more: it starts with `gemini-flash-lite-latest`.
- **Check Deepdive** asks the chosen model for one word, so it finds a model that doesn't answer.
- "Open the Discord app", "launch Spotify please" and "open the calculator" happen at once, without asking a model.

## 0.7.1

Fixed:

- Talking to the icon: an instruction said while a long task was still going on was often dropped when that task ended.
  Now it is done next.
- A new request in the same instant as **Stop** could be sent to the model twice. Nothing was clicked or typed twice.
- Downloads from the website sometimes broke off on a slow connection. The buttons there, and **Update** in the app, now
  get the same files from GitHub.

## 0.7.0

New:

- **Ask about a part of the screen.** In Ask, choose **Main screen > Part of the screen** and draw a box around what you
  mean. Only that part is sent, as sharp as it is on your screen: small print used to shrink with the rest of the
  picture. It stays for the next questions until you take it away. Live talk can look at one part too.
- **Open and hide Deepdive with Ctrl+Alt+D** (Control+Option+D on a Mac), in any app. You can type straight away, and
  the app you were in has the keyboard back when you hide it. Settings has a second choice, and Off.
- **Open when the computer starts**, under **Settings > On the desktop**. Off unless you turn it on. Only the icon shows.
- **Check Deepdive**, under **Settings > Something not working?**, says what is fine and what to do about the rest. It was
  only in the command line. **Report a problem** copies the result, without your name, keys and email addresses, and
  opens GitHub. Nothing is sent by itself.

Fixed:

- Mac: since 0.6.10, circles, rings and arrows were drawn behind the app in front, so Teach pointed at nothing. They are on
  top again, also over the Dock and the menu bar. The answer card beside the icon had the same fault for longer.
- Mac: opening Deepdive from the Dock or Launchpad while its window was hidden showed nothing. The window comes back now.
- Mac: after hiding the window, the app you came from has the keyboard again. What you typed was lost until you clicked there.
- Mac: the **Main screen** menu listed parts of macOS, such as the Dock, among the apps to share.
- The window stayed empty on a computer whose graphics can't draw the water, seen on an Intel Mac. It works there now, with
  a flat picture of the water. The same when graphics fail while Deepdive is open: the top of the window turned white.
- Windows: after opening Deepdive a second time from the Start menu, the first click on the icon did nothing.

## 0.6.10

Faster:

- Gemini and GPT models thought at length before every single step. Deepdive now asks them for quick replies, as it
  already did with Claude.
- The connection to the AI provider stays open from one step to the next, and opens while the first picture is taken.
- An answer appears word by word while it is being written, not one finished line at a time.
- Mac: seeing whether the screen has come to rest, after every step, takes a tenth of the time.
- Mac: after opening an app, Deepdive waits for its window before it looks. It often looked too soon and lost a step.
- Speech is ready sooner the first time.

Lighter:

- Turning speech into text took 1.5 GB of memory on an 8-core Windows laptop, for as long as Deepdive was open. It takes
  about 0.25 GB now, and gives most of it back after ten quiet minutes.
- One helper process instead of two, and the icon on the desktop is drawn again only when it changes.
- Smaller downloads, without parts that were never used: 73 MB instead of 127 for Windows, 53 instead of 78 for the Mac.

Fixed:

- Mac: when macOS fails to take a picture for a moment, Deepdive tries again. It said at once that macOS wasn't letting it
  see the screen, with the permission in place.
- Mac: a button that lies under the Dock is pressed by its name. Deepdive said "Another window covers button …".
- Mac: Deepdive no longer stops by itself with "You moved the mouse". For a moment after its own click, macOS can still
  give the old place of the mouse, and Deepdive took that for you.
- A model on this computer (Ollama) may take its time. Deepdive gave up after 90 seconds and said that Ollama wasn't
  answering, although it was still thinking. Now it says so and waits, and **Stop** ends the work at once.
- A position written with a comma, as in `click 996,350`, is understood. Such a line was ignored.
- Smaller models often answer in plain sentences. Those are now shown as the answer; every line said "Ignored" before.
- Mac, first start: Deepdive says that a new permission counts only after it is opened again, and does that by itself
  when you finish. If macOS restarts it in the middle, the introduction goes on where it was, with what you had chosen.
- First start: a key pasted there was gone the next time Deepdive opened. The page now shows the switch that saves it in
  this computer's keychain, and it is on.
- Mac: shortcuts such as Cmd+A and Cmd+Z press the right letter on French, German and other keyboards.
- Mac: Finder shows Deepdive's real version. It said 0.0.0.

## 0.6.9

- When Deepdive was slow to start, its window could run the scripted demo from the website instead of the real app: it
  showed settings that weren't yours and gave made-up answers until it was opened again. The app can't do that any more.
- Mac: the first time you talk, Deepdive lets macOS ask for the microphone, moves aside if its window covers that
  question, waits for your answer, and then listens. Before, it was already listening while the question was still open,
  and gave up with "Nothing was heard".
- Mac: after **Don't Allow**, Deepdive says where to switch the microphone on. It said "Nothing was heard" then too.
- Mac: on a narrow screen, Deepdive's window no longer covers half of a question from macOS. It moves partly over the
  edge and comes back after your answer.

## 0.6.8

- **Update** button: when a newer Deepdive is out, it downloads the installer in your browser. It is at the top of the
  window and in **Settings > Version**, where **Check for updates** looks at any time.
- Mac: in **Do**, Deepdive can press buttons and fill in fields by their name. It said "Another window covers button …"
  every time, because the Dock has an invisible window over the whole screen. Sharing one app works again too.
- Mac: filling in a field on a web page no longer loses the first letter.
- Mac: once the permissions are there, macOS asks one more time whether Deepdive may access the screen directly. That
  question now comes as Deepdive opens, not on top of your first task. On macOS 15 Deepdive's own window used to hide
  it; now Deepdive moves aside whenever it covers a question from macOS.
- Mac: the downloaded file now shows the Applications folder next to Deepdive, to drag it into.
- Mac: with only one app shared, a click no longer fails when Deepdive's own window has just moved out of its way.
- Windows: the window opens in the middle and fits the screen. On a small laptop the box to type in could be below the
  edge of the screen.
- Now and then the window opened with "can't reach this page" and nothing else, because its page was served from a
  number that browsers refuse. It no longer picks one.
- Moving the mouse while Deepdive waits for something now stops it as well, as it does between two steps.
- Mac: **Reopen** always starts Deepdive again. Now and then it only closed it, because macOS still counted the
  copy that had just ended as running.

## 0.6.7

- Mac: when macOS doesn't let Deepdive see the screen, it says so in plain words, with buttons that put it right. It
  used to show "Command '['screencapture', …]' returned non-zero exit status 1".
- Mac: **Allow** works after an update. macOS ties a permission to one exact build, so the switch from an earlier
  version stayed on and did nothing. Allow now takes that old switch off the list first, and macOS asks again.
- Mac: a **Reopen** button next to them, because macOS uses a new permission only after Deepdive is opened again.
- Mac: Deepdive moves aside when you press Allow. Its window used to hide macOS's own question and the list in
  System Settings, and while a question is open macOS ignores the next one.

## 0.6.6

- A small **New version** button appears at the top of the window when a newer Deepdive is out. It opens the download
  page in your browser. Nothing is downloaded or installed by itself.
- For this, Deepdive reads the newest version number from getdeepy.netlify.app at the start and once a day. It sends
  nothing about you or your screen. **Settings > Version** shows which version you have and turns this off.
- `--doctor` also says whether you have the newest version.

## 0.6.5

- A model that is busy for a moment is asked again, up to twice, before you see an error. This covers OpenAI, Gemini,
  OpenRouter, Ollama and OpenAI's speech to text; Claude's library already did it. A used-up limit is still reported
  at once, unless the server says it needs only seconds.
- The error log of the last three earlier runs is kept, as `deepdive.1.log` to `deepdive.3.log`. A crash used to be
  gone as soon as Deepdive was opened again.
- The window's title can be read on every page of the introduction. On the microphone page it was white on a pale
  strip.
- Mac: text and outlines in Settings are no longer cut off on macOS 26.
- Claude works where Windows' Smart App Control blocks `jiter`, an unsigned file its library loads but Deepdive does
  not need.

## 0.6.4

- Mac: every model can be reached. Secure connections are now judged by macOS itself, with its own certificates and
  the ones a workplace or an antivirus adds. This replaces the fix in 0.6.3 and also covers running from source.
- Mac: it closes at once. The Quit button's call waited for an answer from a window that was already gone, so Deepdive
  kept running without one, and opening it again showed nothing. A copy stuck like that is now replaced.
- Mac: Quit in the Dock works, and Deepdive no longer holds up logging out. Both only hid the window.
- Mac: it opens sooner. The window no longer waits for the keychain (which may ask for your password), the drawing
  helper starts after the window, and the app no longer loads what only its helpers use. The saved key is read once.
- Mac: with the window hidden, its old place is no longer blacked out in what the model sees.
- Mac: Dip and the water show again. On some Macs (seen on macOS 26) the top of the window stayed empty.
- A wrong Gemini key is called a wrong key, not "HTTP 400". A certificate problem is no longer called a missing
  internet connection, and the exact network error is kept in deepdive.log.
- `--doctor` also checks whether a secure connection can be made.

## 0.6.3

- Windows installer and source only. The Mac dmg was not rebuilt (GitHub Actions unavailable), so the Mac fixes below
  ship with the next Mac build.
- Mac: the model "can't be reached". The app looked for the certificates of secure connections in a folder that
  exists only on the computer it was built on, so every connection failed. It now uses the list macOS keeps.
- Mac: with an app in front that has no window open (Finder over an empty desktop), Deepdive said it could not tell
  which app was in front and, with a block list set, would not type. It now goes by that app's name.

## 0.6.2

- Mac: Deepdive no longer opens again and again. Loading the voice model made Python start a small helper process,
  and in the Mac app that helper opened a whole second Deepdive, with its own window and icon, which could do the
  same. Helpers now do their job and leave.
- Mac: opening Deepdive while it is already running brings the running one forward instead of starting a second
  copy, also when it is opened from the disk image or started directly.

## 0.6.1

- Live talk no longer hears its own voice from the loudspeaker and cuts itself off. It learns how its voice comes back
  into the microphone, Bluetooth speakers included, and ignores that; you can still talk over it.
- Talking to the icon and the wake phrase stop listening while an answer is read aloud.
- **Work in the background** can open apps and websites again. It used to refuse, and the assistant then said it can't
  open anything.
- Mac: the window opened empty, or its buttons did nothing. It now fills within seconds and works, the icon on the
  desktop is visible and clickable, rings and arrows are drawn, the first click counts, there is one icon in the Dock,
  and macOS no longer asks about devices on your network. Thanks to Aniket Biprojit Chowdhury for the buttons, the
  page that asks for Screen Recording and Accessibility, and Quit.

## 0.6.0

- A Mac download: `Deepdive.dmg` for Apple-silicon Macs, not signed by Apple. It builds, passes the tests
  and starts on GitHub's Mac; no person has tried it on a real Mac yet.
- Mac: a lesson step now notices your click when Deepdive was the front app (it used to wait forever).

- Live talk: an **Allow actions** switch in the call bar. On, it does the steps of the call without asking; paying,
  buying, sending, deleting and signing in still ask. Off, every step asks. "Allow the rest of this task" now covers
  the same steps, so Enter and opening a site stop asking too.
- Shortcuts from any app: **Ctrl+Alt+A** allows the step it is asking about; **Ctrl+Alt+E** ends the call.
- It finishes tasks itself: it opens the results page of a search, picks the result and plays or opens it, instead
  of asking you to search.
- It keeps the browser you name and opens web pages there; `open` can name a browser.
- Talking to the icon does each instruction as soon as you pause, while it keeps listening, and shows what it heard
  in the bubble. Speech-to-text keeps the language it recognised first, so later instructions are written down in
  about 0.8 seconds instead of 1.7.
- A wake phrase of your own ("Hey Deepy"), off unless you turn it on at first start or in Settings. It's heard on
  this computer only; nothing is sent until you say it.
- Website: terms of use, a fuller privacy policy, and a footer on every page.
- Gemini Live uses `gemini-live-1`, keeps a recent view of the screen between questions, and starts looking as soon
  as it hears you.

## 0.5.0

- After each step Deepdive waits until the screen stops changing, instead of a fixed 0.8 seconds. A page that is
  still loading is seen finished, and a quick change isn't waited for.
- Screenshots are sent as JPEG: about a third of the size, so each step uploads faster.
- **Allow the rest of this task** on the question card: ordinary steps stop asking until the request ends. Risky
  steps still ask.
- More requests that need no AI: `scroll down a bit`, `again`, `a little more`, `next tab`, `new tab`, `go back`,
  `refresh`, `zoom in`, `copy`, `paste`, `undo` and more, with Cmd on a Mac.
- Notes for one app: "remember for Spotify: …" is only sent while you work in Spotify.
- `--doctor` checks the screen, the key (without showing it), the microphone and speech to text.
- `--mcp` lets coding agents (Claude Code, Codex, Cursor) look at the screen and act through Deepdive, with the block
  list, practice mode and a question on your screen before anything risky. Esc twice turns it off.
- Fixed: settings, history and memory could be left empty if Deepdive was stopped while saving. Saves now replace
  the file only once the new one is complete.

## 0.4.3

- Long tasks: up to 40 steps, a step that misses is tried another way, and findings are kept to the end.
- Comparing prices: sorts by price first, and mentions renewals, bags and airport changes.
- Opens a Spotify search directly, and knows today's date.
- Says so when the computer's keychain didn't keep your key. Tests can no longer reach the real keychain.
- The icon: one click opens or hides the window, at once, anywhere on the icon. A click never stops work any more.
  Right-click for Talk, Stop what it's doing, Hide the window and Quit Deepdive.
- The window stays open after you type or talk, in every mode. Hidden with −, Deepdive keeps working and the icon
  shows the answer. × quits Deepdive and stops everything.
- Voice uses Whisper on this computer (offline after a one-time download of about 140 MB) instead of Windows'
  own recognition, also where Smart App Control blocks Whisper's audio-file decoder.
- Documentation: getting started, a full user guide, privacy and safety, troubleshooting, how it is built, and
  development, all in `docs/`.
- `run.bat` starts Deepdive in about a second: setup runs only when `requirements.txt` changes, no console window
  stays open, and a crash leaves its details in `.deepdive\deepdive.log` with a message saying so.
- The website is on Netlify (`netlify.toml`). On phones it offers to send the link to your computer, the comparison
  reads as a list, and links are easier to tap. Its sounds are quieter and shorter, and hovering is silent.

## 0.4.2

- Fixed: a double click on the icon, or a click together with the shortcut, could open the microphone twice. The first
  recording was never closed, so the microphone stayed on, and then the app crashed.

## 0.4.1

- The app makes no sounds any more.
- Apps are opened directly from Windows' list instead of being typed into the Start menu, where the name could land in
  the window you were using. If there is no such app, it says so.
- The window and Dip step aside from whatever is pointed at or pressed.
- It waits until an app is really in front before it clicks.
- Fixed: after Quit it kept running unseen, still reacted to the talk shortcut, and the next start did nothing.
- Fixed: "Type hello in Notepad" typed the whole sentence.

## 0.4.0

- Live talk with an OpenAI or Gemini key: it hears you, sees the screen while you speak, answers aloud and can be
  interrupted. Not yet tried against the real services, only against local stand-ins.
- Taking turns, hands free, with Claude, OpenRouter, Ollama and the demo.
- The mask in the app is the 3D one. It follows the pointer, winks and smiles.
- The Live switch in Do is now called For real, or Practice.
- Fixed: only the last part of an answer was read aloud.
- Fixed: Claude Haiku 4.5 and Sonnet 4.5 refused every request.
- Website: what its face means, example requests, and the mask in more places.

## 0.3.0

- Choose a model from a list your provider sends. A wrong key is found right there.
- Earlier answers: search, copy, ask again. Kept on this computer, and can be turned off.
- Shortcuts: save a request to the first screen.
- Error messages that say what to do next.
- Our own menus instead of the system's, inside the window and usable from the keyboard.
- Fixed: Start over only cleared the window. It now forgets the conversation too.
- Fixed: the app could mistake another window called Deepdive for its own.
- Website: a 3D dive that follows your scroll.

## 0.2.0

- Ask mode is only the icon on the desktop. Its eyes follow your voice.
- Buttons by name, background mode, sharing one app.
- Arrows and circles in Teach. Standing instructions.
- An installer for Windows.
- A new look, light and dark, and a new icon.

## 0.1.0

- First version: Ask, Teach and Do, voice, memory, the block list, and Dip.
