# Deepdive for Jira and Confluence (Forge app)

Teams keep re-asking "how do I do this in our tools?" and filing bugs that say "it doesn't work" with no
picture of what the person saw. Deepdive already sees the screen on the desktop. This app brings that
context into Atlassian:

- **Screen reports on work items.** From Deepdive, "Send to Jira" files what was on screen: the app, the
  question, Deepdive's answer, the names of the buttons and fields, and a screenshot with private apps blacked
  out. New work item, or a comment on an existing one.
- **Walkthroughs as Confluence pages.** A Teach run (Deepdive points, the person clicks) is saved as a how-to
  page with numbered steps, linked from the work item.
- **"Show me on my screen."** From a work item, a walkthrough page or Rovo chat, ask Deepdive to guide someone
  through a task on their own computer. It replays a saved walkthrough, or records a new one.
- **Deepdive guide (Rovo agent)** finds walkthroughs and screen reports, and queues Teach requests.
- **MCP tools** (`rovo:mcp`): the same four actions, for customer-built agents and MCP clients.

## Modules

| Module | Key | What it is |
| --- | --- | --- |
| `webtrigger` | `deepdive-inbox` | The desktop app's only way in; see [PROTOCOL.md](PROTOCOL.md) |
| `rovo:agent` | `deepdive-guide` | Rovo agent using the four actions |
| `rovo:mcp` | `deepdive-mcp` | The four actions as MCP tools |
| `action` | `find-walkthroughs`, `get-walkthrough`, `get-screen-reports`, `request-walkthrough` | |
| `jira:issuePanel` | `deepdive-issue-panel` | Reports, walkthroughs and "Show me on my screen" on a work item |
| `jira:adminPage` | `deepdive-admin` | Project, space, inbox address and token |
| `confluence:contentBylineItem` | `deepdive-byline` | Steps and "Show me on my screen" on a walkthrough page |

Jira is required; Confluence is optional (walkthroughs still live in the app and on work items without it).

## Code

- `src/validate.ts`, `src/format.ts`: input checks, ADF and storage-format builders. No imports, tested
  offline with `npm test` (Node 23.6+ runs the TypeScript directly).
- `src/store.ts`: Forge key-value store layout.
- `src/atlassian.ts`: Jira and Confluence REST. The inbox acts as the app; the views and actions read as the user.
- `src/inbox.ts`, `src/actions.ts`, `src/resolver.ts`: the web trigger, Rovo actions and UI resolvers.
- `src/frontend/*.tsx`: UI Kit views (React 18, as `@forge/react` requires).

## Run it

```sh
npm install -g @forge/cli
forge login
npm install
forge register        # writes the real app id into manifest.yml
npm run typecheck && npm test
forge deploy
forge install --product jira --site <your-site>.atlassian.net
forge install --product confluence --site <your-site>.atlassian.net
```

Then in Jira: Apps → Manage apps → Deepdive. Set a project (and a Confluence space), make a token, and paste
the address and token into Deepdive's settings.

For judges: `forge install --upgrade`, then share an installation link (developer console → Distribution).

## Still to check on a real site

- The attachment upload sends native `FormData`; if Forge's fetch doesn't send it as multipart, switch to
  the `form-data` package (`src/atlassian.ts`).
- `userPath` on web trigger requests isn't in the `@forge/api` 8.6 types; `routeOf` falls back to `path`.
