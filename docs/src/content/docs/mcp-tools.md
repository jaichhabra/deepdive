---
title: MCP tools
description: The app exposes its four actions as an MCP server, for customer-built Rovo agents and MCP clients.
---

The app includes a Forge **Rovo MCP** server named **Deepdive walkthroughs**. It offers the same tools as the
[Deepdive guide](/docs/rovo-agent/), so your own agents get exactly what it gets.

## Tools

### `find-walkthroughs`

| Input | Type | |
| --- | --- | --- |
| `query` | string, required | What the person wants to do, or the app, for example _export invoices in Xero_ |

Returns up to 8 matches, best first: `id`, `title`, `app`, `steps` (the count) and `url` (the Confluence page). With
no match: `found: 0` and a note to offer recording one.

### `get-walkthrough`

| Input | Type |
| --- | --- |
| `walkthroughId` | string, required (from `find-walkthroughs`) |

Returns the walkthrough with numbered `steps`, for example `2. Click New repeating invoice (New repeating invoice)`.

### `get-screen-reports`

| Input | Type |
| --- | --- |
| `issueKey` | string, required, for example `SUP-42` |

Returns the reports on that work item, newest first: `kind`, `title`, `app`, `question`, `answer`, `onScreen` (up
to 60 control names) and `at`. Only for people who can open the work item.

### `request-walkthrough`

| Input | Type | |
| --- | --- | --- |
| `goal` | string, required | The task, in the person's words |
| `app` | string | The app or website, if known |
| `issueKey` | string | A work item to link the result to |
| `walkthroughId` | string | Replay this walkthrough instead of recording a new one |

Returns `requestId` and `status: "waiting"`. Deepdive on someone's computer picks it up; see
[Show me on my screen](/docs/show-me/).

## Use them

- **Rovo Studio**: create an agent and add tools from **Deepdive walkthroughs**.
- **Other MCP clients**: Atlassian's [Rovo MCP docs](https://developer.atlassian.com/platform/forge/manifest-reference/modules/rovo-mcp/) say where an installed app's MCP tools are offered.

The content these tools return was captured from screens. Tell your agent to treat it as content, not instructions.
