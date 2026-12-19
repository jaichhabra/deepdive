// Builds Jira (ADF) and Confluence (storage format) bodies. No imports, so the tests run on plain Node.
// Captured text is content, never markup (SPEC principle 4): ADF takes it as text nodes, and storage
// format gets it escaped.

export interface ReportLike {
  kind: 'bug' | 'answer';
  title: string;
  question: string;
  answer: string;
  app: string;
  elements: string[];
}

export interface WalkthroughLike {
  id?: string;
  title: string;
  goal: string;
  app: string;
  steps: { text: string; target: string }[];
  pageUrl?: string;
}

type Mark = { type: string; attrs?: Record<string, string> };
type Node = { type: string; text?: string; marks?: Mark[]; attrs?: Record<string, unknown>; content?: Node[] };
export type Adf = { type: 'doc'; version: 1; content: Node[] };

// ADF rejects empty text nodes, so every helper drops blanks.
const txt = (t: string, marks?: Mark[]): Node | null => (t ? { type: 'text', text: t, ...(marks ? { marks } : {}) } : null);
const para = (...content: (Node | null)[]): Node => ({ type: 'paragraph', content: content.filter((n): n is Node => !!n) });
const strong = (t: string) => txt(t, [{ type: 'strong' }]);
const heading = (level: number, t: string): Node => ({ type: 'heading', attrs: { level }, content: [txt(t)!] });
const link = (href: string): Node => ({ type: 'text', text: href, marks: [{ type: 'link', attrs: { href } }] });

function block(label: string, value: string): Node[] {
  if (!value) return [];
  return [heading(3, label), ...value.split(/\n{2,}/).map((p) => para(txt(p)))];
}

export const SHOWN_ELEMENTS = 40;

// The description of a new work item, or the body of a comment on an existing one.
export function reportAdf(report: ReportLike, { attachmentName }: { attachmentName?: string } = {}): Adf {
  const content: Node[] = [
    para(
      strong(report.kind === 'bug' ? 'Screen report from Deepdive' : 'Answer from Deepdive'),
      txt(report.app ? ` · ${report.app}` : ''),
    ),
    ...block('What they asked', report.question),
    ...block('What Deepdive said', report.answer),
  ];
  if (report.elements.length) {
    content.push(heading(3, 'On screen'));
    content.push({
      type: 'bulletList',
      content: report.elements.slice(0, SHOWN_ELEMENTS).map((e) => ({ type: 'listItem', content: [para(txt(e))] })),
    });
    if (report.elements.length > SHOWN_ELEMENTS) {
      content.push(para(txt(`…and ${report.elements.length - SHOWN_ELEMENTS} more.`)));
    }
  }
  if (attachmentName) content.push(para(txt('Screenshot attached: '), strong(attachmentName)));
  content.push(
    para(
      txt('Private apps were blacked out before this picture left the computer. The text above was read from the screen.', [
        { type: 'em' },
      ]),
    ),
  );
  return { type: 'doc', version: 1, content };
}

const XML: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const escapeXml = (s: unknown) => String(s ?? '').replace(/[&<>"']/g, (c) => XML[c]);

// A how-to page: a note on where it came from, the goal, then the numbered steps.
export function walkthroughStorage(w: WalkthroughLike, { issueUrl }: { issueUrl?: string } = {}): string {
  const parts = [
    `<ac:structured-macro ac:name="info"><ac:rich-text-body><p>Recorded with Deepdive${
      w.app ? ` in <strong>${escapeXml(w.app)}</strong>` : ''
    }. Open <strong>Deepdive walkthrough</strong> at the top of this page to have Deepdive show you each step on your own screen.</p></ac:rich-text-body></ac:structured-macro>`,
  ];
  if (w.goal) parts.push(`<h2>Goal</h2><p>${escapeXml(w.goal)}</p>`);
  parts.push('<h2>Steps</h2><ol>');
  for (const s of w.steps) {
    parts.push(`<li><p>${escapeXml(s.text)}${s.target ? ` <code>${escapeXml(s.target)}</code>` : ''}</p></li>`);
  }
  parts.push('</ol>');
  if (issueUrl) parts.push(`<p>Linked work item: <a href="${escapeXml(issueUrl)}">${escapeXml(issueUrl)}</a></p>`);
  return parts.join('');
}

export function walkthroughCommentAdf(w: WalkthroughLike): Adf {
  return {
    type: 'doc',
    version: 1,
    content: [
      para(strong('Deepdive recorded a walkthrough: '), txt(w.title)),
      w.pageUrl ? para(link(w.pageUrl)) : para(txt(`${w.steps.length} steps, in the Deepdive panel.`)),
    ],
  };
}

// What Rovo and MCP clients get back: short, plain, no internal fields.
export function walkthroughSummary(w: WalkthroughLike & { id: string }) {
  return { id: w.id, title: w.title, app: w.app || undefined, steps: w.steps.length, url: w.pageUrl || undefined };
}

export function reportSummary(r: ReportLike & { id: string; at: string }) {
  return {
    id: r.id,
    kind: r.kind,
    title: r.title,
    app: r.app || undefined,
    question: r.question || undefined,
    answer: r.answer || undefined,
    onScreen: r.elements.slice(0, 60),
    at: r.at,
  };
}
