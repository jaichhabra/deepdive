# Deepdive documentation

Deepdive helps with whatever is on your screen. You ask in words or by voice; it looks at the screen and answers,
shows you the steps, or does the clicking and typing for you. It runs on your computer and talks only to the AI
provider you choose, with your own key.

## For people using it

| Page | Read it when |
| --- | --- |
| [Getting started](getting-started.md) | You are installing it, adding a key, and trying the first requests |
| [User guide](guide.md) | You want to know what every mode, button and setting does |
| [Privacy and safety](privacy-and-safety.md) | You want to know what leaves your computer and what stops it doing harm |
| [Troubleshooting](troubleshooting.md) | Something doesn't work: the installer, the icon, the microphone, a key, a task |

## For people working on it

| Page | Read it when |
| --- | --- |
| [How it is built](architecture.md) | You want the map: processes, files, the agent loop and the rules that must hold |
| [Development](development.md) | You are setting it up from source, running tests, building the installer or releasing |
| [Changelog](../CHANGELOG.md) | You want what changed in each version |

## Status, honestly

- **Windows 11** is where it is built and tested.
- **macOS**: the window, the permissions, and seeing, clicking and typing are checked on GitHub's Apple-silicon Macs
  (macOS 15 and 26). Live talk has not been tried on a Mac yet, and it isn't signed by Apple.
- **The installer is not signed.** Windows warns about it, and PCs with Smart App Control turned on block it.
  Run it from source there ([the steps](../README.md#windows-when-smart-app-control-blocks-it)).
- The AI does the reading and deciding, so it can be wrong. Do mode asks before every action unless you turn that
  off, and always asks before anything that could send, pay or delete.
