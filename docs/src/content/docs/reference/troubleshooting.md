---
title: Troubleshooting
description: What each message means and what to do.
---

## Messages from your site

| Message | What to do |
| --- | --- |
| _Deepdive is not set up on this site yet. A Jira admin can make a token on the Deepdive admin page._ | Ask a Jira admin to [make a token](/docs/install/#3-make-a-token) |
| _The token is wrong or was replaced. Copy the new one from the Deepdive admin page._ | Get the current token and paste it into Deepdive's settings |
| _No Jira project is set. A Jira admin can pick one on the Deepdive admin page._ | Add a work item key to the report, or ask an admin to [pick a project](/docs/install/#2-choose-where-things-go) |
| _There is no Confluence space with the key …_ | Check the space key on the admin page |
| _Could not create a work item in …: the app is not allowed to do that here._ | The app needs permission to create work items in that project; check the project's permissions |
| _Another computer already took that request._ | Someone else pressed Start first; nothing to do |
| _That request is gone: it was done or it expired._ | Requests last a week; ask again |
| _The screenshot is too big to send._ | Send the report without the picture, or share one app instead of the whole screen |

## Nothing shows in the Jira panel

- The panel lists reports sent **to that work item**, and walkthroughs linked to it.
- Reports only show if you can open the work item.

## Requests never reach my computer

- Deepdive checks only **while its window is open** and not busy, in a call, or just stopped.
- Check the connection with **Test** in Settings, or `deepdive --doctor`.

## The Deepdive walkthrough item isn't on a page

It only appears on pages Deepdive made. The app must also be installed on your Confluence site.
