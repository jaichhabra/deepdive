---
title: Permissions
description: The Forge scopes the app asks for, and who it acts as.
---

## Scopes

| Scope | Why |
| --- | --- |
| `storage:app` | Keep walkthroughs, report summaries, requests, settings and the token on your site |
| `read:jira-work` | Read work items: the site address, whether you can open a work item |
| `write:jira-work` | Create work items, add comments and attach screenshots |
| `read:space:confluence` | Find the walkthrough space by its key |
| `read:page:confluence` | Read walkthrough pages |
| `write:page:confluence` | Create walkthrough pages |

## Who it acts as

- **Calls from Deepdive** (the inbox) have no signed-in person, so they act **as the app**. That's how a report
  can create a work item in the admin's project. Only callers with the site's token get in.
- **The Jira panel, the Confluence byline and Rovo** read **as you**. Screen reports are only shown if you can open
  the work item.
- **The admin page** works only from Jira's admin area. Its settings and token can't be changed from anywhere else.

## Who can see what

| Who | Can |
| --- | --- |
| Jira admins | Set the project and space, make and replace the token |
| Anyone who can open a work item | See its Deepdive panel and reports, ask for a walkthrough |
| Anyone who can open a page | See and replay its walkthrough |
| Anyone with the token | Send reports and walkthroughs, take requests |
