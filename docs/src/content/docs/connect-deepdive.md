---
title: Connect Deepdive
description: Paste your site's inbox address and token into Deepdive on your computer.
---

:::caution[Preview]
The Atlassian settings in the desktop app are arriving in the next Deepdive release. This page describes how they
work.
:::

You need the **inbox address** and a **token** from a Jira admin ([Install the app](/docs/install/)), and
[Deepdive](/#download) on your computer.

1. In Deepdive, open **Settings** (the sliders at the top) and find **Atlassian**.
2. Paste the **address** and the **token**.
3. Press **Test**. Deepdive checks with your site and shows its name, for example `acme.atlassian.net`.

The token is kept in your computer's keychain (Keychain on a Mac, Credential Manager on Windows), the same place as
your AI model keys. It is never written to Deepdive's files.

Until both are set, Deepdive has no Atlassian features at all: no buttons, no checks, no traffic to your site.

## To disconnect

Clear the address in Settings. To cut off every computer at once, a Jira admin makes a new token.

## Check it

Run `deepdive --doctor` in a terminal. Its Atlassian line says whether the address is set, a token is saved, and the
site answers. It never prints the token.
