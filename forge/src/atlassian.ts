// Jira and Confluence REST calls. The inbox has no user, so it acts as the app; the UI and Rovo actions
// read as the person using them, so they never see more than that person can.
import api, { route, type APIResponse } from '@forge/api';
import { reportAdf, walkthroughStorage, walkthroughCommentAdf, type Adf, type WalkthroughLike } from './format';
import type { Report, Settings } from './validate';

const JSON_HEADERS = { Accept: 'application/json', 'Content-Type': 'application/json' };
export const SCREENSHOT_NAME = 'deepdive-screen.png';

async function ok<T>(res: APIResponse, what: string): Promise<T> {
  if (res.ok) return (res.status === 204 ? undefined : await res.json()) as T;
  let detail = '';
  try {
    const b = (await res.json()) as { errorMessages?: string[]; errors?: Record<string, string>; message?: string; title?: string };
    detail = [...(b.errorMessages ?? []), ...Object.values(b.errors ?? {}), b.message, b.title].filter(Boolean).join(' ');
  } catch {
    // no JSON body
  }
  const why =
    res.status === 401 || res.status === 403
      ? 'the app is not allowed to do that here'
      : res.status === 404
        ? 'it was not found'
        : detail || `the site answered ${res.status}`;
  throw new Error(`Could not ${what}: ${why}.`);
}

// --- Jira ---

export async function siteUrl(): Promise<string> {
  const info = await ok<{ baseUrl: string }>(await api.asApp().requestJira(route`/rest/api/3/serverInfo`), 'read the site address');
  return info.baseUrl;
}

async function createIssue(report: Report, projectKey: string, issueType: string): Promise<string> {
  const res = await api.asApp().requestJira(route`/rest/api/3/issue`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({
      fields: {
        project: { key: projectKey },
        issuetype: { name: issueType || 'Bug' },
        summary: report.title,
        description: reportAdf(report, { attachmentName: report.screenshot ? SCREENSHOT_NAME : undefined }),
        labels: ['deepdive'],
      },
    }),
  });
  return (await ok<{ key: string }>(res, `create a work item in ${projectKey}`)).key;
}

export async function commentOnIssue(issueKey: string, adf: Adf): Promise<void> {
  const res = await api.asApp().requestJira(route`/rest/api/3/issue/${issueKey}/comment`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ body: adf }),
  });
  await ok(res, `comment on ${issueKey}`);
}

// TODO(first deploy): check that Forge's fetch sends a native FormData as multipart; if not, use `form-data`.
async function attachScreenshot(issueKey: string, base64: string): Promise<void> {
  const form = new FormData();
  form.append('file', new Blob([Buffer.from(base64, 'base64')], { type: 'image/png' }), SCREENSHOT_NAME);
  const res = await api.asApp().requestJira(route`/rest/api/3/issue/${issueKey}/attachments`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'X-Atlassian-Token': 'no-check' },
    body: form as unknown as string,
  });
  await ok(res, `attach the screenshot to ${issueKey}`);
}

// A report goes on the work item it names, or becomes a new one in the admin's project.
export async function fileReport(report: Report, settings: Settings): Promise<string> {
  let issueKey = report.issueKey;
  const attachmentName = report.screenshot ? SCREENSHOT_NAME : undefined;
  if (issueKey) {
    await commentOnIssue(issueKey, reportAdf(report, { attachmentName }));
  } else {
    const projectKey = report.projectKey ?? settings.projectKey;
    if (!projectKey) throw new Error('No Jira project is set. A Jira admin can pick one on the Deepdive admin page.');
    issueKey = await createIssue(report, projectKey, settings.issueType);
  }
  if (report.screenshot) await attachScreenshot(issueKey, report.screenshot);
  return issueKey;
}

// Read as the person asking, so Rovo never shows a work item they cannot open.
export async function canSeeIssue(issueKey: string): Promise<boolean> {
  const res = await api.asUser().requestJira(route`/rest/api/3/issue/${issueKey}?fields=summary`, {
    headers: { Accept: 'application/json' },
  });
  return res.ok;
}

// --- Confluence ---

async function spaceId(spaceKey: string): Promise<string> {
  const res = await api.asApp().requestConfluence(route`/wiki/api/v2/spaces?keys=${spaceKey}`, {
    headers: { Accept: 'application/json' },
  });
  const body = await ok<{ results?: { id: string }[] }>(res, `find the Confluence space ${spaceKey}`);
  const space = body.results?.[0];
  if (!space) throw new Error(`There is no Confluence space with the key ${spaceKey}.`);
  return space.id;
}

export async function createWalkthroughPage(
  w: WalkthroughLike,
  spaceKey: string,
  { issueUrl }: { issueUrl?: string } = {},
): Promise<{ pageId: string; pageUrl?: string }> {
  const res = await api.asApp().requestConfluence(route`/wiki/api/v2/pages`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({
      spaceId: await spaceId(spaceKey),
      status: 'current',
      title: `How to: ${w.title}`,
      body: { representation: 'storage', value: walkthroughStorage(w, { issueUrl }) },
    }),
  });
  const page = await ok<{ id: string; _links?: { base?: string; webui?: string } }>(res, `create a page in ${spaceKey}`);
  const base = page._links?.base ?? '';
  return { pageId: page.id, pageUrl: page._links?.webui ? base + page._links.webui : undefined };
}

export const linkWalkthroughToIssue = (issueKey: string, w: WalkthroughLike) =>
  commentOnIssue(issueKey, walkthroughCommentAdf(w));
