# Desktop ⇄ site protocol

The Deepdive desktop app talks to one Atlassian site through the app's web trigger. It only ever calls out;
the site never reaches into the computer.

- **Address:** the web trigger URL shown on the Jira admin page (Apps → Deepdive). Routes below are added to it.
- **Auth:** every call sends `Authorization: Bearer <token>`. An admin makes the token on the same page; it is
  shown once. A new token cuts off every computer using the old one.
- **Bodies:** JSON. Errors come back as `{ "error": "<plain words>" }` with 400 (bad input), 401 (wrong
  token), 403 (not set up), 404, 409 (taken by another computer) or 502 (Jira or Confluence said no).
- **Privacy:** screenshots are the same pictures the desktop app sends its AI provider: private apps and
  Deepdive's own windows already blacked out (SPEC §6.2). Sending to Atlassian is opt-in per report.

## `GET /ping`

Checks the address and token. → `200 { "ok": true, "site": "https://example.atlassian.net" }`

## `POST /reports`

What was on screen when someone asked for help or hit a problem.

```json
{
  "kind": "bug",
  "title": "Export is greyed out in Reports",
  "question": "Why can't I export this?",
  "answer": "Export needs the Advisor role. Ask an admin under Settings → Users.",
  "app": "Xero",
  "elements": ["Export", "Date range", "Run report"],
  "screenshot": "<base64 PNG, optional>",
  "issueKey": "SUP-42"
}
```

`kind` is `bug` (default) or `answer`. With `issueKey` the report is a comment on that work item; without
it, a new work item in `projectKey` or the admin's project. The screenshot is attached as
`deepdive-screen.png`. → `201 { "id", "issueKey", "url" }`

## `GET /requests`

Teach requests people made from Jira, Confluence or Rovo, oldest first.
→ `200 { "requests": [{ "id", "goal", "app", "issueKey", "walkthroughId", "at" }] }`

## `POST /requests/<id>/claim`

Takes a request so no other computer runs it. → `200 { …request, "status": "claimed", "walkthrough" }`,
where `walkthrough` (when replaying) holds the saved steps. `409` if another computer took it first.

The desktop app then runs it in **Teach** mode: it points at each step and the person clicks (SPEC §3, §17).
With a `walkthrough`, each step's `text` and `target` seed the run.

## `POST /walkthroughs`

The steps of a finished Teach run.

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

A step may also be plain text. Becomes a Confluence page in `spaceKey` or the admin's space (skipped if
neither is set), a comment on the work item, and a walkthrough Rovo can find. Marks the request done.
→ `201 { "id", "title", "app", "steps", "url" }`

## `GET /walkthroughs/<id>`

One saved walkthrough with all its steps.
