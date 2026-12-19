---
title: How it works
description: The two halves, Deepdive on the desktop and the Forge app on your Atlassian site, and what passes between them.
---

Teams keep asking each other "how do I do this in our tools?" and filing bugs that say "it doesn't work" with no
picture of what the person saw. [Deepdive](/) is a desktop assistant that already sees the screen. This app brings
that context into Jira and Confluence, where the rest of the team's work lives.

## Two halves

**Deepdive on each person's computer.** It looks at the screen and answers (Ask), shows the steps one at a time
while the person clicks (Teach), or does them (Do). Apps marked private are blacked out before any picture leaves
the computer. See [The three modes](/docs/desktop/modes/).

**The Forge app on your Atlassian site.** It runs on Atlassian's platform, inside your site. It gives you:

| Where | What you get |
| --- | --- |
| Jira work item | A **Deepdive** panel: what Deepdive saw, linked walkthroughs, and **Show me on my screen** |
| Jira admin | **Apps → Deepdive**: where reports and walkthroughs go, the address and token for Deepdive |
| Confluence page | A **Deepdive walkthrough** item at the top of walkthrough pages: the steps and a replay button |
| Rovo | The **Deepdive guide** agent |
| Rovo Studio and MCP clients | Four tools: find walkthroughs, get one, get screen reports, request a walkthrough |

## What passes between them

Deepdive only ever calls **out** to one address: the app's inbox on your site. Your site never reaches into anyone's
computer.

```text
 Deepdive (desktop)                              Your Atlassian site (Forge app)
 ──────────────────                              ───────────────────────────────
 Send to Jira ───────── screen report ─────────▶ work item, or a comment + screenshot
 Save as walkthrough ── steps (text only) ─────▶ Confluence how-to page + work item comment
 every 30 s ─────────── "anything for me?" ────▶ requests from Jira, Confluence and Rovo
 Start ──────────────── claim the request ─────▶ nobody else gets it
```

Every call carries a token that a Jira admin makes. Details in the [protocol reference](/docs/reference/protocol/).

## A typical loop

1. Priya, in support, hits a greyed-out **Export** button. She asks Deepdive why, it explains, and she presses
   **Send to Jira**. A work item appears with the screenshot and the names of what was on screen.
2. Marco asks Rovo "how do I give someone the Advisor role?" The Deepdive guide finds no walkthrough and offers to
   ask Deepdive to record one.
3. Marco presses **Start** on his computer. Deepdive teaches him the steps in Teach mode, and he does each click.
   The steps are saved as a Confluence page and linked from Priya's work item.
4. Next week a new starter opens the page and presses **Show me on my screen**. Deepdive points at each step on
   their computer.
