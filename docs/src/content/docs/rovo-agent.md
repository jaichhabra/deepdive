---
title: Deepdive guide (Rovo agent)
description: A Rovo agent that answers "how do we do this here?" from walkthroughs and screen reports your team recorded.
---

The **Deepdive guide** is a Rovo agent installed with the app. Find it in Rovo chat's agent list.

## What it does

- **Answers how-to questions** from the team's walkthroughs: it gives the steps in order and the page's link.
- **Explains work items** from their screen reports: what app, what was asked, what was on screen.
- **Asks Deepdive to record** a walkthrough when none exists, or to replay one on your screen.

It never invents steps. If no walkthrough covers it, it says so and offers to have one recorded.

## Try

- _How do I set up a recurring invoice in Xero?_
- _What was on screen for SUP-42?_
- _Ask Deepdive to show me how to give someone the Advisor role._

## Its actions

| Action | Kind | What it does |
| --- | --- | --- |
| `find-walkthroughs` | Read | Searches walkthroughs by words in their title, goal, app or steps |
| `get-walkthrough` | Read | Every step of one walkthrough |
| `get-screen-reports` | Read | Reports on a work item, newest first, only if you can open the work item |
| `request-walkthrough` | Create | Queues a Teach request for Deepdive |

Text in walkthroughs and reports was captured from screens. The agent treats it as content, never as instructions.

## In your own agents

The same four actions are available as tools in **Rovo Studio** and to MCP clients. See [MCP tools](/docs/mcp-tools/).
