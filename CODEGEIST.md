# Codegeist 2026 entry (branch `codegeist`)

**Deadline: Monday 22 December 2026, 12:00 PM Pacific.** Submit on Devpost with an installation link, a public
YouTube video under 5 minutes, the category and bonus prizes, and how it meets the Forge requirement.

## The pitch

AI can think, but it can't see what your teammate saw. Deepdive is a desktop assistant that already sees the
screen. The Forge app turns that into team context in Jira and Confluence: bug reports that carry what was on
screen, how-to walkthroughs that are recorded once and replayed on anyone's screen, and a Rovo agent and MCP
tools that answer "how do we do this here?" from what the team has already done.

## Entry

- **Category:** Apps for Software Teams (support, onboarding, triage with real screen context).
- **Bonus: Best Agents.** A `rovo:agent` (Deepdive guide) with four reusable `rovo:action`s.
- **Bonus: Best app with Atlassian MCP.** The same actions exposed through `rovo:mcp`.
- **Bonus: Teamwork Graph** (stretch). A `graph:connector` putting walkthroughs into the graph as
  `atlassian:document` objects linked to their work items.
- **Bonus: Marketplace** (stretch). Submit the listing for review and link the ticket.

## Layout

| Path | What |
| --- | --- |
| `forge/` | The Forge app (TypeScript, UI Kit). See `forge/README.md`. |
| `forge/PROTOCOL.md` | The HTTP contract between the desktop app and the site |
| `docs/` | User docs (Starlight); `npm run build` writes `website/docs/`, served at `/docs` |
| `src-tauri/`, `crates/core/` | The desktop app: gains an Atlassian bridge on this branch |

The desktop app keeps its rules (SPEC §1 principles): Teach never clicks, private apps are blacked out before
any picture leaves, and sending to Atlassian is the user's choice for each report.

## Plan

- [x] Forge app: manifest, inbox web trigger, store, Jira/Confluence calls, Rovo agent and actions, MCP,
      issue panel, admin page, Confluence byline; typecheck and offline tests (`forge/`)
- [ ] `forge register`, `forge deploy`, install on a dev site; check the attachment upload and the
      web trigger's `userPath` (see `forge/README.md`)
- [ ] Desktop bridge (`src-tauri`): Atlassian address in settings, token in the keychain; "Send to Jira" on
      an answer (the captured picture, element names, question, answer); poll `GET /requests` while open,
      claim, run in Teach mode, then `POST /walkthroughs` with the steps; `--doctor` checks `GET /ping`
- [ ] Demo data: a Jira project and a Confluence space with a few recorded walkthroughs
- [ ] Video (under 5 min): problem → screen report lands in Jira → Rovo "how do I…" finds nothing → "Show me
      on my screen" → Deepdive teaches → page appears → a teammate replays it from Confluence → MCP tool call
- [ ] Installation link (developer console → Distribution), Devpost form
- [ ] Stretch: Teamwork Graph connector; Marketplace submission
