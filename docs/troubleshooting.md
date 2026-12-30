# Troubleshooting

Find what you see, then try the fixes in order.

## Installing and starting

**Not sure what's wrong?** Press **Check** under **Settings > Something not working?**. It checks the screen, your key, the
microphone and speech to text, and says what to fix. If the window doesn't open, run `python -m deepdive --doctor` in the
Deepdive folder.

**Windows says "Smart App Control blocked an app" for `Deepdive-Setup.exe`.**
The installer isn't signed yet, and Smart App Control blocks unsigned programs. Leave it on and run Deepdive from
source instead ([the steps](../README.md#windows-when-smart-app-control-blocks-it)).

**Smart App Control blocks `run.bat` too.**
It came from a downloaded zip, and Windows blocks `.bat` files from the internet. Get the folder with
`git clone https://github.com/jaichhabra/deepdive` instead.

**"Windows protected your PC" (SmartScreen).**
Also because it isn't signed. **More info > Run anyway**, if you trust where you got it.

**`run.bat` closes at once, or says Python isn't found.**
Install Python 3.10 or newer from python.org with **Add python.exe to PATH** ticked, then run `run.bat` again.

**Deepdive doesn't appear after `run.bat`, or says it stopped because of an error.**
The details are in `deepdive.log` in the `.deepdive` folder in your user folder. It holds the last run; `deepdive.1.log`
to `deepdive.3.log` hold the ones before it, newest first. Please include the one that shows the error when you report a
problem.

**`run.bat` stops with a pip error.**
Check your internet connection and run it again. If it keeps failing, delete the `.deepdive\venv` folder in your
user folder so it sets itself up fresh.

**The window is blank or white.**
It needs the Microsoft Edge WebView2 runtime. Windows 11 has it; on Windows 10, install it from Microsoft.

**Nothing happens when I start it a second time.**
Only one copy runs. The running one is brought to the front; look for the icon on your desktop.

## The window and the icon

**Where did the window go?**
It's hidden, and Deepdive is still running. Click the icon on your desktop to bring it back, or press Ctrl+Alt+D (Control+Option+D
on a Mac).

**Ctrl+Alt+D does nothing.**
Another program has that shortcut. **Settings > On the desktop** says so, and offers another one.

**"Open when the computer starts" is on, but Deepdive doesn't.**
On a Mac, macOS can hold it back: allow Deepdive in **System Settings > General > Login Items & Extensions**. If you moved
Deepdive to another folder, turn the switch off and on again. The window stays hidden at the start: look for the icon.

**I can't find the icon.**
It sits near the bottom right the first time and then where you last dragged it. If you changed screens and it's
gone, delete `.deepdive\pet.json` in your user folder and restart Deepdive.

**How do I close it completely?**
**×** at the top of the window, **Quit Deepdive** in the icon's right-click menu, or **Settings > Quit Deepdive**.

**On a Mac: opening Deepdive shows nothing, or it won't quit.**
Up to 0.6.2 it could go on running without a window. End it in Activity Monitor (search for "Deepdive", then Force
Quit), or in Terminal: `pkill -9 -f Deepdive.app/Contents/MacOS/Deepdive`. Newer versions replace such a copy.

**On a Mac: the permissions are on, but it can't see the screen.**
macOS ties a permission to one exact build. After an update the old switch stays on but does nothing. Press **Allow**
in Deepdive's window: it takes the old switch off the list and macOS asks again. Switch Deepdive on, then press
**Reopen**. Up to 0.6.6 the window showed "Command '['screencapture', …" instead; there, run
`tccutil reset ScreenCapture app.deepdive.desktop` and `tccutil reset Accessibility app.deepdive.desktop` in Terminal,
open Deepdive, allow both again, then quit and reopen it.

**On a Mac: build it there yourself.**
`sh packaging/install-mac.sh` in the Deepdive folder builds the app and puts it in Applications. It needs Python 3.10
or later from python.org.

**It misreads small text.**
A picture of the whole screen is made smaller before it is sent. Choose **Main screen > Part of the screen** in Ask and draw
a box around the text: that part goes as sharp as you see it.

**On a Mac: I open Deepdive again and nothing appears.**
Up to 0.6.10, opening it from the Dock or Launchpad did nothing while its window was hidden. Click the icon on your desktop,
or update.

## Keys and models

**Everything it says is "This is the demo".**
The provider is set to **Demo (no key)**, which only pretends. Open **Settings > Model**, choose a provider and paste your
key. A key you saved before is still there: choosing its provider is enough. Google gives free keys for Gemini at
[aistudio.google.com/apikey](https://aistudio.google.com/apikey).

**"Claude didn't accept the key" (or OpenAI, Gemini…).**
Paste the key again in **Settings > Model > API key**, with no spaces around it, and check that it belongs to the
provider selected above it.

**"The account is out of credit" or "this key has reached its limit".**
Add credit on the provider's website, or wait a minute and try again.

**"… doesn't know that model".**
Press **Choose** next to Model and pick one from the list.

**"… is too busy to answer right now".**
The provider took the request and sent nothing back. With a free Gemini key this happens most with the larger models:
choose `gemini-flash-lite-latest`, which usually answers in 2 or 3 seconds. **Check Deepdive** asks the chosen model for one
word and says how long that took.

**"… can't be reached" or "Ollama isn't answering".**
Check your internet connection. For Ollama, start it on this computer first. A model on this computer can need minutes
for its first words: Deepdive then says that it is still thinking, and waits. If that is too slow, choose a smaller model.

**I have to paste the key again at every start.**
Turn on **Save the key in this computer's keychain**. If Deepdive says the keychain didn't keep it, Windows
Credential Manager may be restricted on this PC by your organisation.

**"No models were found" or the model refuses pictures.**
Press **Choose** to see what your key can use, and pick a model that reads pictures (a vision model).

**The provider declines a request.**
Its safety filters said no. Rephrase, or try another model.

## Voice

**The microphone does nothing, or the meter doesn't move in Test.**
In Windows **Settings > Privacy & security > Microphone**, allow microphone access, including for desktop apps.
Check the right microphone is the default under **Settings > System > Sound > Input**.

**"Getting speech recognition ready…" the first time.**
Normal: Whisper downloads its speech model once, about 140 MB. Later it works offline.

**It hears the wrong words.**
Speak a little closer to the microphone and pause at the end. Names (songs, brands) may come out spelled the way
they sound, which search usually handles. You can always type instead.

**"I couldn't turn that into words" or "No speech engine".**
Whisper isn't installed in Deepdive's environment. Close Deepdive, delete `installed-requirements.txt` in the
`.deepdive\venv` folder in your user folder, and run `run.bat` again: it installs what's missing.

## Doing tasks

**Do mode only says "Would click …" and never clicks.**
That's the practice run. Turn on **Really click and type** beside the request box.

**It keeps asking "Can I do this?"**
That's **Ask before every action**. Turn it off in **Settings > Control** once you trust it; risky steps still ask.

**It stopped with "You moved the mouse, so I stopped."**
Moving the mouse while it works takes control back. Leave the mouse alone until it's done, or turn on
**Work in the background** (fewer apps work that way).

**It can't click in a program.**
Windows blocks clicks into programs running as administrator. Check the program isn't on your private list.

**It stopped after three misses, or after 40 steps.**
Break the task into smaller requests, or open the right app or page yourself first.

## Still stuck

Open an issue on GitHub with what you did, what you expected, and what happened, plus your Windows version and the
provider you use. **Never include your API key**, screenshots of private windows, or files from `.deepdive`.
