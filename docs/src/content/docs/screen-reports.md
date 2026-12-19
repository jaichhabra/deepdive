---
title: Screen reports
description: Send what was on your screen to a Jira work item, with the screenshot and the names of the controls.
---

When something on screen doesn't work, a screen report puts the context in Jira so nobody has to ask "what did you
see?"

## Send one

1. In Deepdive, ask about your screen in **Ask** mode, for example _"why can't I export this?"_
2. Under the answer, press **Send to Jira**.
3. Deepdive shows exactly what it will send. Add a work item key if there is one (for example `SUP-42`), then
   confirm.

Deepdive asks every time. There is no "don't ask again".

## What it contains

| Part | Where it goes |
| --- | --- |
| A title | The work item's summary (new work items) |
| The app you were in | The first line |
| Your question, and Deepdive's answer | Headed sections |
| The names of the buttons and fields on screen | A list (the first 40, with a count of the rest) |
| The screenshot | An attachment named `deepdive-screen.png` |

It's the same picture Deepdive's AI looked at for that answer: **private apps and Deepdive's own windows are already
painted black**. See [Privacy](/docs/privacy/).

## Where it lands

- **With a work item key**: a comment on that work item, plus the screenshot.
- **Without one**: a new work item in the admin's project, with the label `deepdive`.

Either way, Deepdive shows the work item's link when it's done.

## On the work item

Open the **Deepdive** panel on the work item. **What Deepdive saw** lists each report, newest first: whether it was
a problem or an answer, the app, the question, the answer and what was on screen.

Rovo can read them too: ask the [Deepdive guide](/docs/rovo-agent/) _"what was on screen for SUP-42?"_ It only shows
reports on work items you can open.
