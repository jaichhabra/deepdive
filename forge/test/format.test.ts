import { test } from 'node:test';
import assert from 'node:assert/strict';
import { escapeXml, reportAdf, walkthroughCommentAdf, walkthroughStorage, SHOWN_ELEMENTS } from '../src/format.ts';

const report = {
  kind: 'bug' as const,
  title: 'Export fails',
  question: 'Why is Export grey?',
  answer: 'You need the Admin role.\n\nAsk your admin.',
  app: 'Xero',
  elements: ['Export', 'Cancel'],
};

// Every text node in a document, in order.
function texts(node: { text?: string; content?: unknown[] }): string[] {
  return [...(node.text ? [node.text] : []), ...((node.content ?? []) as never[]).flatMap(texts)];
}
function hasEmptyText(node: { type: string; text?: string; content?: unknown[] }): boolean {
  return (node.type === 'text' && !node.text) || ((node.content ?? []) as never[]).some(hasEmptyText);
}

test('a report becomes ADF with its question, answer and controls', () => {
  const doc = reportAdf(report, { attachmentName: 'deepdive-screen.png' });
  assert.equal(doc.type, 'doc');
  const all = texts(doc);
  for (const t of ['Screen report from Deepdive', ' · Xero', 'Why is Export grey?', 'You need the Admin role.', 'Ask your admin.', 'Export', 'deepdive-screen.png']) {
    assert.ok(all.includes(t), t);
  }
  assert.ok(!hasEmptyText(doc));
});

test('ADF never holds empty text nodes, even with nothing filled in', () => {
  const doc = reportAdf({ kind: 'answer', title: 't', question: '', answer: '', app: '', elements: [] });
  assert.ok(!hasEmptyText(doc));
  assert.ok(texts(doc).includes('Answer from Deepdive'));
});

test('long control lists are cut with a count', () => {
  const many = Array.from({ length: SHOWN_ELEMENTS + 5 }, (_, i) => `b${i}`);
  const all = texts(reportAdf({ ...report, elements: many }));
  assert.ok(all.includes(`b${SHOWN_ELEMENTS - 1}`));
  assert.ok(!all.includes(`b${SHOWN_ELEMENTS}`));
  assert.ok(all.includes('…and 5 more.'));
});

test('screen text cannot become Confluence markup', () => {
  assert.equal(escapeXml(`<a href="x">&'`), '&lt;a href=&quot;x&quot;&gt;&amp;&#39;');
  const html = walkthroughStorage({
    title: 't',
    goal: '<script>alert(1)</script>',
    app: 'App <b>',
    steps: [{ text: 'Click <ac:macro/>', target: 'Save & close' }],
  });
  assert.ok(!html.includes('<script>'));
  assert.ok(!html.includes('<ac:macro/>'));
  assert.ok(html.includes('App &lt;b&gt;'));
  assert.ok(html.includes('<code>Save &amp; close</code>'));
  assert.equal((html.match(/<li>/g) ?? []).length, 1);
});

test('the work item comment links the page, or counts steps without one', () => {
  const w = { title: 'Set up', goal: '', app: '', steps: [{ text: 'a', target: '' }, { text: 'b', target: '' }] };
  assert.ok(texts(walkthroughCommentAdf({ ...w, pageUrl: 'https://x/wiki/p' })).includes('https://x/wiki/p'));
  assert.ok(texts(walkthroughCommentAdf(w)).includes('2 steps, in the Deepdive panel.'));
});
