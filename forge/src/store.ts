// Everything the app keeps, in Forge's key-value store (per site; it never leaves Atlassian).
//   settings                 admin choices (project, space, work type)
//   secret inbox-token       the token the desktop app sends; kvs.query never returns secrets
//   wt:<id>                  a walkthrough (steps, app, page link)
//   wtpage:<pageId>          which walkthrough a Confluence page holds, for the byline
//   rp:<issueKey>:<rev>:<id> a screen report on a work item (no picture: that is a Jira attachment)
//   rq:<id>                  a request for the desktop app to teach or replay something
import { kvs, WhereConditions } from '@forge/kvs';
import { randomUUID } from 'node:crypto';
import type { Report, Settings, TeachRequest, Walkthrough } from './validate';

export interface StoredWalkthrough extends Omit<Walkthrough, 'requestId'> {
  id: string;
  at: string;
  pageId?: string;
  pageUrl?: string;
}

export interface StoredReport extends Omit<Report, 'screenshot'> {
  id: string;
  at: string;
  issueKey: string;
}

export type RequestStatus = 'waiting' | 'claimed' | 'done';

export interface StoredRequest extends TeachRequest {
  id: string;
  at: string;
  by?: string;
  status: RequestStatus;
  walkthroughResultId?: string;
}

const TOKEN = 'inbox-token';
const WEEK = { ttl: { value: 7, unit: 'DAYS' as const } };

export async function getSettings(): Promise<Settings> {
  return (await kvs.get<Settings>('settings')) ?? { issueType: 'Bug' };
}
export const saveSettings = (s: Settings) => kvs.set('settings', s);

export const getToken = () => kvs.getSecret<string>(TOKEN);
export async function newToken(): Promise<string> {
  const token = `dd_${randomUUID().replace(/-/g, '')}${randomUUID().replace(/-/g, '')}`;
  await kvs.setSecret(TOKEN, token);
  return token;
}

async function all<T>(prefix: string, limit: number): Promise<T[]> {
  const out: T[] = [];
  let cursor: string | undefined;
  do {
    let q = kvs
      .query()
      .where('key', WhereConditions.beginsWith(prefix))
      .limit(Math.min(limit - out.length, 100));
    if (cursor) q = q.cursor(cursor);
    const page = await q.getMany<T>();
    out.push(...page.results.map((r) => r.value));
    cursor = page.nextCursor;
  } while (cursor && out.length < limit);
  return out;
}

export async function saveWalkthrough(
  w: Omit<StoredWalkthrough, 'id' | 'at'> & Partial<Pick<StoredWalkthrough, 'id' | 'at'>>,
): Promise<StoredWalkthrough> {
  const record: StoredWalkthrough = { ...w, id: w.id ?? randomUUID(), at: w.at ?? new Date().toISOString() };
  await kvs.set(`wt:${record.id}`, record);
  if (record.pageId) await kvs.set(`wtpage:${record.pageId}`, record.id);
  return record;
}
export const getWalkthrough = (id: string) => kvs.get<StoredWalkthrough>(`wt:${id}`);
export const listWalkthroughs = () => all<StoredWalkthrough>('wt:', 500);
export async function walkthroughForPage(pageId: string): Promise<StoredWalkthrough | undefined> {
  const id = await kvs.get<string>(`wtpage:${pageId}`);
  return id ? getWalkthrough(id) : undefined;
}

export async function saveReport(r: Report & { issueKey: string }): Promise<StoredReport> {
  const { screenshot: _picture, ...rest } = r;
  const record: StoredReport = { ...rest, id: randomUUID(), at: new Date().toISOString() };
  // Keys sort as text; a reversed clock puts the newest first.
  const rev = String(9_999_999_999_999 - Date.now()).padStart(13, '0');
  await kvs.set(`rp:${r.issueKey}:${rev}:${record.id}`, record);
  return record;
}
export const reportsFor = (issueKey: string) => all<StoredReport>(`rp:${issueKey}:`, 20);

export async function addRequest(req: TeachRequest, by?: string): Promise<StoredRequest> {
  const record: StoredRequest = { ...req, id: randomUUID(), status: 'waiting', by, at: new Date().toISOString() };
  // Requests nobody picks up are dropped after a week.
  await kvs.set(`rq:${record.id}`, record, WEEK);
  return record;
}
export const getRequest = (id: string) => kvs.get<StoredRequest>(`rq:${id}`);
export const updateRequest = (r: StoredRequest) => kvs.set(`rq:${r.id}`, r, WEEK);
export async function waitingRequests(): Promise<StoredRequest[]> {
  return (await all<StoredRequest>('rq:', 100))
    .filter((r) => r.status === 'waiting')
    .sort((a, b) => a.at.localeCompare(b.at));
}
export async function requestsFor(issueKey: string): Promise<StoredRequest[]> {
  return (await all<StoredRequest>('rq:', 100)).filter((r) => r.issueKey === issueKey);
}
