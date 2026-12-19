---
title: Show me on my screen
description: Ask Deepdive to guide someone through a task on their own computer, from Jira, Confluence or Rovo.
---

Instead of writing instructions, ask for them to be shown. Deepdive points at each step on the person's screen and
they do the clicking.

## Ask

From any of these:

| Where | How |
| --- | --- |
| A Jira work item | The **Deepdive** panel → type what you need to do → **Ask Deepdive** |
| A walkthrough in the panel | **Replay on my screen** |
| A Confluence walkthrough page | **Deepdive walkthrough** at the top → **Show me on my screen** |
| Rovo | Ask the [Deepdive guide](/docs/rovo-agent/), for example _"ask Deepdive to show me how to add a user"_ |

The panel shows each request's state: **Waiting for Deepdive**, **Showing now**, **Recorded**. Requests nobody
starts are dropped after a week.

## On the computer

While Deepdive's window is open, it checks for requests every 30 seconds. A new one shows as a card:

> **Alex asked:** show me how to set up a recurring invoice  
> **Start** · **Not now**

- **Start** takes the request, so no other computer runs it too, and begins the lesson.
- **Not now** leaves it for later, or for someone else.

## Always Teach, never Do

A request from someone else **always runs in Teach mode**, whatever mode you had selected. Deepdive points and
explains; it never clicks or types for a request that came from your site. Esc twice stops it, as always.

When the lesson ends, its steps are saved as a [walkthrough](/docs/walkthroughs/) and the request shows
**Recorded**. A replay follows the saved steps, checking each one against what's on your screen now.

:::caution[Preview]
Taking requests in the desktop app is arriving in the next Deepdive release.
:::
