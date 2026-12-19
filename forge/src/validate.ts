// Checks for what the desktop app sends to the inbox. No imports, so the tests run on plain Node.
// Anything that fails comes back as { error } in plain words, the way Deepdive says errors.

export const LIMITS = {
  title: 200,
  text: 20_000,
  steps: 60,
  stepText: 1_000,
  elements: 300,
  elementName: 200,
  // A PNG of one screen, in base64, fits under this.
  screenshotBase64: 4_000_000,
} as const;

export type ReportKind = 'bug' | 'answer';

export interface Report {
  kind: ReportKind;
  title: string;
  question: string;
  answer: string;
  app: string;
  elements: string[];
  issueKey?: string;
  projectKey?: string;
  screenshot?: string;
}

export interface Step {
  text: string;
  target: string;
}

export interface Walkthrough {
  title: string;
  goal: string;
  app: string;
  steps: Step[];
  issueKey?: string;
  spaceKey?: string;
  requestId?: string;
}

export interface TeachRequest {
  goal: string;
  app: string;
  issueKey?: string;
  walkthroughId?: string;
}

export interface Settings {
  projectKey?: string;
  spaceKey?: string;
  issueType: string;
}

export type Parsed<T> = { value: T; error?: undefined } | { value?: undefined; error: string };

type Body = Record<string, unknown>;

const ISSUE_KEY = /^[A-Z][A-Z0-9_]+-\d+$/;
const PROJECT_KEY = /^[A-Z][A-Z0-9_]{1,9}$/;
const SPACE_KEY = /^~?[A-Za-z0-9_]{1,255}$/;

export const isIssueKey = (v: unknown): v is string => typeof v === 'string' && ISSUE_KEY.test(v);
export const isProjectKey = (v: unknown): v is string => typeof v === 'string' && PROJECT_KEY.test(v);
export const isSpaceKey = (v: unknown): v is string => typeof v === 'string' && SPACE_KEY.test(v);

function text(v: unknown, max: number, name: string, required = false): string {
  if (v === undefined || v === null || v === '') {
    if (required) throw new Error(`The ${name} is missing.`);
    return '';
  }
  if (typeof v !== 'string') throw new Error(`The ${name} must be text.`);
  const t = v.trim();
  if (required && !t) throw new Error(`The ${name} is missing.`);
  return t.length > max ? t.slice(0, max - 1) + '…' : t;
}

function optionalKey(v: unknown, check: (v: unknown) => v is string, name: string): string | undefined {
  if (v === undefined || v === null || v === '') return undefined;
  if (!check(v)) throw new Error(`"${String(v).slice(0, 40)}" is not a ${name}.`);
  return v;
}

function screenshot(v: unknown): string | undefined {
  if (v === undefined || v === null || v === '') return undefined;
  if (typeof v !== 'string' || !/^[A-Za-z0-9+/]+=*$/.test(v)) {
    throw new Error('The screenshot must be a PNG in base64.');
  }
  if (v.length > LIMITS.screenshotBase64) throw new Error('The screenshot is too big to send.');
  // PNG files start with eight fixed bytes; in base64 that is "iVBORw0KGgo".
  if (!v.startsWith('iVBORw0KGgo')) throw new Error('The screenshot must be a PNG.');
  return v;
}

function wrap<T>(fn: (b: Body) => T): (body: unknown) => Parsed<T> {
  return (body) => {
    try {
      if (!body || typeof body !== 'object' || Array.isArray(body)) {
        throw new Error('Deepdive sent something that is not a JSON object.');
      }
      return { value: fn(body as Body) };
    } catch (e) {
      return { error: (e as Error).message };
    }
  };
}

// POST /reports: what was on screen when someone asked for help or hit a problem.
export const parseReport = wrap<Report>((b) => {
  const kind = b.kind ?? 'bug';
  if (kind !== 'bug' && kind !== 'answer') throw new Error('A report is either "bug" or "answer".');
  const elements = Array.isArray(b.elements) ? b.elements : [];
  return {
    kind,
    title: text(b.title, LIMITS.title, 'title', true),
    question: text(b.question, LIMITS.text, 'question'),
    answer: text(b.answer, LIMITS.text, 'answer'),
    app: text(b.app, LIMITS.title, 'app name'),
    elements: elements
      .slice(0, LIMITS.elements)
      .map((e) => text(e, LIMITS.elementName, 'element name'))
      .filter(Boolean),
    issueKey: optionalKey(b.issueKey, isIssueKey, 'Jira work item key'),
    projectKey: optionalKey(b.projectKey, isProjectKey, 'Jira project key'),
    screenshot: screenshot(b.screenshot),
  };
});

// POST /walkthroughs: the steps of a Teach run, to save as a how-to page.
export const parseWalkthrough = wrap<Walkthrough>((b) => {
  if (!Array.isArray(b.steps) || b.steps.length === 0) throw new Error('A walkthrough needs at least one step.');
  if (b.steps.length > LIMITS.steps) throw new Error(`A walkthrough can have at most ${LIMITS.steps} steps.`);
  return {
    title: text(b.title, LIMITS.title, 'title', true),
    goal: text(b.goal, LIMITS.text, 'goal'),
    app: text(b.app, LIMITS.title, 'app name'),
    steps: b.steps.map((s: unknown, i: number): Step => {
      const step = (typeof s === 'string' ? { text: s } : s) as Body | null;
      if (!step || typeof step !== 'object') throw new Error(`Step ${i + 1} is not text.`);
      return {
        text: text(step.text, LIMITS.stepText, `text of step ${i + 1}`, true),
        target: text(step.target, LIMITS.elementName, `target of step ${i + 1}`),
      };
    }),
    issueKey: optionalKey(b.issueKey, isIssueKey, 'Jira work item key'),
    spaceKey: optionalKey(b.spaceKey, isSpaceKey, 'Confluence space key'),
    requestId: b.requestId === undefined ? undefined : text(b.requestId, 64, 'request id'),
  };
});

// The rovo:action request-walkthrough, and the issue panel's "Show me on my screen".
export const parseRequest = wrap<TeachRequest>((b) => ({
  goal: text(b.goal, 1_000, 'task', true),
  app: text(b.app, LIMITS.title, 'app name'),
  issueKey: optionalKey(b.issueKey, isIssueKey, 'Jira work item key'),
  walkthroughId: b.walkthroughId ? text(b.walkthroughId, 64, 'walkthrough id') : undefined,
}));

// What a Jira admin saves on the admin page.
export const parseSettings = wrap<Settings>((b) => ({
  projectKey: optionalKey(b.projectKey, isProjectKey, 'Jira project key'),
  spaceKey: optionalKey(b.spaceKey, isSpaceKey, 'Confluence space key'),
  issueType: text(b.issueType, 60, 'work type') || 'Bug',
}));

// Share of the query's words found in the walkthrough, 0 to 1. Rovo does the understanding.
// Whole words only, so "in" does not match "invoice"; a word matches its plural or stem either way round.
const wordsOf = (s: string) =>
  s
    .toLowerCase()
    .split(/[^\p{L}\p{N}]+/u)
    .filter((x) => x.length > 2);

export function matches(w: Pick<Walkthrough, 'title' | 'goal' | 'app' | 'steps'>, query: string): number {
  const words = wordsOf(String(query ?? ''));
  if (words.length === 0) return 0;
  const hay = wordsOf([w.title, w.goal, w.app, ...w.steps.map((s) => s.text)].join(' '));
  const found = words.filter((q) => hay.some((h) => h === q || (q.length > 3 && (h.startsWith(q) || q.startsWith(h)) && h.length > 3)));
  return found.length / words.length;
}

// Compares tokens without leaking how many characters matched.
export function sameToken(a: unknown, b: unknown): boolean {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length === 0) return false;
  let diff = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  }
  return diff === 0;
}

// Forge gives header values as arrays, and names may come in any case.
export function bearer(headers: Record<string, string | string[] | undefined> | undefined): string | undefined {
  for (const [name, value] of Object.entries(headers ?? {})) {
    if (name.toLowerCase() !== 'authorization') continue;
    const v = Array.isArray(value) ? value[0] : value;
    const m = /^Bearer\s+(\S+)$/i.exec(v ?? '');
    return m ? m[1] : undefined;
  }
  return undefined;
}

// The part of the URL after the trigger's own id. Newer runtimes pass it as `userPath` (not yet in the
// @forge/api types); otherwise it is what follows `/x1/<id>` in `path`.
export function routeOf(req: { path?: string; userPath?: string }): string {
  const rest = req.userPath ?? (req.path ?? '').split('/').slice(3).join('/');
  return '/' + rest.split('/').filter(Boolean).join('/');
}
