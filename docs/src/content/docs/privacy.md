---
title: Privacy
description: What leaves each computer, when, and what stays private.
---

Deepdive has no server of its own, no account and no analytics. With this app, the one new place data goes is
**your own Atlassian site**, and only once someone connects Deepdive to it.

## What goes to your site

| What | When |
| --- | --- |
| A screen report: the screenshot, control names, question and answer | Only when you press **Send to Jira** and confirm |
| Walkthrough steps (text only, no pictures) | Only when you press **Save as walkthrough** |
| A check for requests | Every 30 seconds while Deepdive's window is open |
| Claiming a request | When you press **Start** |

Nothing else. Your AI provider is separate: Deepdive sends it the screen for every answer, as before.

## Private apps stay black

In Deepdive's settings, **Private apps and sites** lists what must never be seen: a bank, a password manager, an HR
system. Those windows are **painted black before any picture leaves the computer**, whether it goes to your AI
provider or into a screen report. Deepdive's own windows are blacked out too. Deepdive also refuses to click or type
into private apps.

Password fields are never listed among the control names.

:::caution
The block list doesn't cover notifications, or text another app quotes from a private one. Check the preview before
you send a report.
:::

## On your site

The app stores walkthroughs, report summaries and requests in Forge's storage on your site. Screenshots are Jira
attachments on the work item. Everything follows your site's own permissions and data residency.

The app's own panel and Rovo only show reports to people who can open the work item.

## Your token

The inbox token lives in each computer's keychain and in the app's secret storage. Making a new token cuts off
every old one at once.
