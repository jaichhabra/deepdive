---
title: Inbox protocol
description: The HTTP calls between the Deepdive desktop app and the Forge app's web trigger.
---

Deepdive talks to one site through the app's **web trigger**, the inbox address on the admin page. Routes are added
to that address. Deepdive only calls out; the site never calls in.

- **Auth**: every call sends `Authorization: Bearer <token>`.
- **Bodies**: JSON.
- **Errors**: `{ "error": "<plain words>" }` with `400` (bad input), `401` (wrong token), `403` (no token made
  yet), `404`, `409` (another computer took it) or `502` (Jira or Confluence said no). The words are meant to be
  shown to people as they are.

## `GET /ping`

Checks the address and token.

```json
{ "ok": true, "site": "https://acme.atlassian.net" }
```

## `POST /reports`

```json
{
  "kind": "bug",
  "title": "Export is greyed out in Reports",
  "question": "Why can't I export this?",
  "answer": "Export needs the Advisor role. Ask an admin under Settings → Users.",
  "app": "Xero",
  "elements": ["Export", "Date range", "Run report"],
  "screenshot": "<base64 image, optional>",
  "issueKey": "SUP-42"
}
```

| Field | |
| --- | --- |
| `kind` | `bug` (default) or `answer` |
| `title` | Required, up to 200 characters |
| `question`, `answer` | Up to 20 000 characters each |
| `elements` | Up to 300 control names |
| `screenshot` | Base64, up to about 3 MB |
| `issueKey` | Comment on this work item; without it, a new one in `projectKey` or the admin's project |

→ `201 { "id", "issueKey", "url" }`

## `GET /requests`

Waiting requests, oldest first.

```json
{ "requests": [{ "id": "…", "goal": "Set up a recurring invoice", "app": "Xero", "issueKey": "SUP-42", "walkthroughId": null, "at": "…" }] }
```

## `POST /requests/{id}/claim`

Takes a request. → `200` with the request, `"status": "claimed"`, and `walkthrough` (all its steps) when it's a
replay. `409` if another computer took it first, `404` if it was done or expired.

## `POST /walkthroughs`

```json
{
  "title": "Set up a recurring invoice",
  "goal": "Bill Acme every month",
  "app": "Xero",
  "steps": [
    { "text": "Open Business, then Invoices", "target": "Invoices" },
    { "text": "Click New repeating invoice", "target": "New repeating invoice" }
  ],
  "requestId": "<from the claim, optional>",
  "issueKey": "SUP-42",
  "spaceKey": "HOWTO"
}
```

1 to 60 steps; a step may also be plain text. Makes the Confluence page, comments on the work item, and marks the
request done. → `201 { "id", "title", "app", "steps", "url" }`

## `GET /walkthroughs/{id}`

One walkthrough with all its steps.
