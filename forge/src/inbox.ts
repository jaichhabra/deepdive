// The web trigger the Deepdive desktop app calls. One URL per site; every call carries the site's
// token as `Authorization: Bearer <token>`. Routes are in PROTOCOL.md.
import type { WebTriggerRequest, WebTriggerResponse } from '@forge/api';
import { bearer, parseReport, parseWalkthrough, routeOf, sameToken } from './validate';
import { walkthroughSummary } from './format';
import * as store from './store';
import { createWalkthroughPage, fileReport, linkWalkthroughToIssue, siteUrl } from './atlassian';

const json = (statusCode: number, body: unknown): WebTriggerResponse => ({
  statusCode,
  headers: { 'Content-Type': ['application/json'] },
  body: JSON.stringify(body),
});
const fail = (statusCode: number, error: string) => json(statusCode, { error });

function readJson(req: WebTriggerRequest): unknown {
  try {
    return JSON.parse(req.body ?? '');
  } catch {
    return undefined;
  }
}

export async function inbox(req: WebTriggerRequest): Promise<WebTriggerResponse> {
  const token = await store.getToken();
  if (!token) return fail(403, 'Deepdive is not set up on this site yet. A Jira admin can make a token on the Deepdive admin page.');
  if (!sameToken(bearer(req.headers), token)) {
    return fail(401, 'The token is wrong or was replaced. Copy the new one from the Deepdive admin page.');
  }

  const path = routeOf(req);
  const parts = path.split('/').filter(Boolean);
  try {
    if (req.method === 'GET' && path === '/ping') return json(200, { ok: true, site: await siteUrl() });

    if (req.method === 'POST' && path === '/reports') {
      const parsed = parseReport(readJson(req));
      if (parsed.error !== undefined) return fail(400, parsed.error);
      const issueKey = await fileReport(parsed.value, await store.getSettings());
      const record = await store.saveReport({ ...parsed.value, issueKey });
      return json(201, { id: record.id, issueKey, url: `${await siteUrl()}/browse/${issueKey}` });
    }

    if (req.method === 'POST' && path === '/walkthroughs') return await saveWalkthrough(req);

    if (req.method === 'GET' && parts[0] === 'walkthroughs' && parts.length === 2) {
      const w = await store.getWalkthrough(parts[1]);
      return w ? json(200, w) : fail(404, 'That walkthrough is not on this site.');
    }

    // The desktop app asks what people want shown, then claims one so two computers never both run it.
    if (req.method === 'GET' && path === '/requests') {
      const waiting = await store.waitingRequests();
      return json(200, { requests: waiting.map(({ id, goal, app, issueKey, walkthroughId, at }) => ({ id, goal, app, issueKey, walkthroughId, at })) });
    }
    if (req.method === 'POST' && parts[0] === 'requests' && parts[2] === 'claim' && parts.length === 3) {
      const r = await store.getRequest(parts[1]);
      if (!r) return fail(404, 'That request is gone: it was done or it expired.');
      if (r.status !== 'waiting') return fail(409, 'Another computer already took that request.');
      await store.updateRequest({ ...r, status: 'claimed' });
      const walkthrough = r.walkthroughId ? await store.getWalkthrough(r.walkthroughId) : undefined;
      return json(200, { ...r, status: 'claimed', walkthrough });
    }

    return fail(404, `Deepdive's inbox has nothing at ${req.method} ${path}.`);
  } catch (e) {
    console.error('inbox', req.method, path, e);
    return fail(502, (e as Error).message);
  }
}

async function saveWalkthrough(req: WebTriggerRequest): Promise<WebTriggerResponse> {
  const parsed = parseWalkthrough(readJson(req));
  if (parsed.error !== undefined) return fail(400, parsed.error);
  const { requestId, ...w } = parsed.value;
  const settings = await store.getSettings();
  const request = requestId ? await store.getRequest(requestId) : undefined;
  const issueKey = w.issueKey ?? request?.issueKey;
  const spaceKey = w.spaceKey ?? settings.spaceKey;
  const site = await siteUrl();

  // The page is the shared copy; without a space the walkthrough still lives in the app and on the work item.
  const page = spaceKey
    ? await createWalkthroughPage(w, spaceKey, { issueUrl: issueKey ? `${site}/browse/${issueKey}` : undefined })
    : {};
  const record = await store.saveWalkthrough({ ...w, issueKey, ...page });
  if (issueKey) await linkWalkthroughToIssue(issueKey, record);
  if (request) await store.updateRequest({ ...request, status: 'done', walkthroughResultId: record.id });
  return json(201, walkthroughSummary(record));
}
