---
title: Install the app
description: Install the Forge app on your Atlassian cloud site, pick where things go, and make a token.
---

You need to be a **Jira admin** on an Atlassian **cloud** site. Confluence is optional: without it, walkthroughs
still live in the app and on work items, just not as pages.

## 1. Install

Open the installation link you were given, choose your site, and approve. The app asks for Jira first. If your site
has Confluence, install it there too so walkthrough pages and the page byline work.

:::note[Building it yourself]
The app's source is in `forge/` in the Deepdive repository. With the
[Forge CLI](https://developer.atlassian.com/platform/forge/getting-started/):

```sh
cd forge
npm install
forge register
forge deploy
forge install --product jira --site <your-site>.atlassian.net
forge install --product confluence --site <your-site>.atlassian.net
```
:::

## 2. Choose where things go

In Jira, open **Apps → Manage apps → Deepdive** (the admin page).

| Setting | What it does |
| --- | --- |
| **Jira project for new screen reports** | Reports sent without a work item key become new work items here, for example `SUP` |
| **Work type** | The type of those work items. `Bug` unless you change it |
| **Confluence space for walkthroughs** | Where how-to pages are made, for example `HOWTO`. Leave empty to skip pages |

Press **Save**.

## 3. Make a token

On the same page, press **Make a token**. Copy it right away: it is **shown once**. Anyone with the token can send
reports to your site, so share it the way you would share a password.

**Make a new token** replaces it. Every computer using the old one stops working until it gets the new one.

## 4. Hand out the address and token

Copy the **inbox address** shown on the admin page, and give it and the token to the people who use Deepdive. Then
they [connect Deepdive](/docs/connect-deepdive/).
