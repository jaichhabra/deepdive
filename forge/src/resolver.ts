// Backend for the three UI Kit views: the Jira issue panel, the Jira admin page and the Confluence byline.
import Resolver from '@forge/resolver';
import { webTrigger } from '@forge/api';
import { parseRequest, parseSettings } from './validate';
import { reportSummary, walkthroughSummary } from './format';
import * as store from './store';

interface Ctx {
  accountId?: string;
  moduleKey?: string;
  extension?: { issue?: { key?: string }; content?: { id?: string | number } };
}

const resolver = new Resolver();
const ADMIN_MODULE = 'deepdive-admin';

function issueKeyOf(ctx: Ctx): string {
  const key = ctx.extension?.issue?.key;
  if (!key) throw new Error('This only works on a Jira work item.');
  return key;
}

// The admin page is only shown to Jira admins, so admin calls must come from it.
function adminOnly(ctx: Ctx) {
  if (ctx.moduleKey !== ADMIN_MODULE) throw new Error('Only the Deepdive admin page can change this.');
}

// --- Jira issue panel ---

resolver.define('panel', async ({ context }) => {
  const issueKey = issueKeyOf(context as Ctx);
  const [reports, requests, walkthroughs] = await Promise.all([
    store.reportsFor(issueKey),
    store.requestsFor(issueKey),
    store.listWalkthroughs(),
  ]);
  return {
    issueKey,
    reports: reports.map(reportSummary),
    requests: requests.map(({ id, goal, status, at }) => ({ id, goal, status, at })),
    walkthroughs: walkthroughs.filter((w) => w.issueKey === issueKey).map(walkthroughSummary),
  };
});

resolver.define('showMe', async ({ payload, context }) => {
  const ctx = context as Ctx;
  const parsed = parseRequest({ ...(payload as object), issueKey: issueKeyOf(ctx) });
  if (parsed.error !== undefined) return { error: parsed.error };
  const r = await store.addRequest(parsed.value, ctx.accountId);
  return { requestId: r.id };
});

// --- Jira admin page ---

resolver.define('admin', async ({ context }) => {
  adminOnly(context as Ctx);
  return {
    settings: await store.getSettings(),
    inboxUrl: await webTrigger.getUrl('deepdive-inbox'),
    hasToken: Boolean(await store.getToken()),
  };
});

resolver.define('saveSettings', async ({ payload, context }) => {
  adminOnly(context as Ctx);
  const parsed = parseSettings(payload);
  if (parsed.error !== undefined) return { error: parsed.error };
  await store.saveSettings(parsed.value);
  return { settings: parsed.value };
});

// The token is shown once, when made. A new one cuts off every computer using the old one.
resolver.define('newToken', async ({ context }) => {
  adminOnly(context as Ctx);
  return { token: await store.newToken() };
});

// --- Confluence byline ---

resolver.define('byline', async ({ context }) => {
  const pageId = (context as Ctx).extension?.content?.id;
  const w = pageId ? await store.walkthroughForPage(String(pageId)) : undefined;
  return w ? { walkthrough: { ...walkthroughSummary(w), goal: w.goal, stepTexts: w.steps.map((s) => s.text) } } : {};
});

resolver.define('replay', async ({ context }) => {
  const ctx = context as Ctx;
  const pageId = ctx.extension?.content?.id;
  const w = pageId ? await store.walkthroughForPage(String(pageId)) : undefined;
  if (!w) return { error: 'This page has no Deepdive walkthrough.' };
  const r = await store.addRequest({ goal: w.title, app: w.app, walkthroughId: w.id, issueKey: w.issueKey }, ctx.accountId);
  return { requestId: r.id };
});

export const handler = resolver.getDefinitions();
