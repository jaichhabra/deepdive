import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  bearer,
  LIMITS,
  matches,
  parseReport,
  parseRequest,
  parseSettings,
  parseWalkthrough,
  routeOf,
  sameToken,
} from '../src/validate.ts';

const PNG = 'iVBORw0KGgoAAAANSUhEUg==';

test('a report needs a title and takes only bug or answer', () => {
  assert.equal(parseReport({}).error, 'The title is missing.');
  assert.equal(parseReport({ title: '   ' }).error, 'The title is missing.');
  assert.equal(parseReport({ title: 'x', kind: 'note' }).error, 'A report is either "bug" or "answer".');
  assert.equal(parseReport({ title: 'Export fails' }).value?.kind, 'bug');
  assert.equal(parseReport([]).error, 'Deepdive sent something that is not a JSON object.');
  assert.equal(parseReport(null).error, 'Deepdive sent something that is not a JSON object.');
});

test('report keys are checked', () => {
  assert.equal(parseReport({ title: 'x', issueKey: 'PROJ-12' }).value?.issueKey, 'PROJ-12');
  assert.match(parseReport({ title: 'x', issueKey: 'proj-12' }).error!, /not a Jira work item key/);
  assert.match(parseReport({ title: 'x', projectKey: 'P' }).error!, /not a Jira project key/);
});

test('long text is cut, element names are trimmed and blanks dropped', () => {
  const r = parseReport({ title: 'a'.repeat(500), elements: [' Save ', '', 'Cancel'] }).value!;
  assert.equal(r.title.length, LIMITS.title);
  assert.ok(r.title.endsWith('…'));
  assert.deepEqual(r.elements, ['Save', 'Cancel']);
  assert.match(parseReport({ title: 'x', elements: [3] }).error!, /element name must be text/);
});

test('screenshots must be base64 PNGs under the limit', () => {
  assert.equal(parseReport({ title: 'x', screenshot: PNG }).value?.screenshot, PNG);
  assert.match(parseReport({ title: 'x', screenshot: 'not base64!' }).error!, /PNG in base64/);
  assert.match(parseReport({ title: 'x', screenshot: '/9j/4AAQSkZJRg==' }).error!, /must be a PNG/);
  const huge = 'iVBORw0KGgo' + 'A'.repeat(LIMITS.screenshotBase64);
  assert.match(parseReport({ title: 'x', screenshot: huge }).error!, /too big/);
});

test('walkthroughs need 1 to 60 steps, given as text or objects', () => {
  assert.equal(parseWalkthrough({ title: 'x', steps: [] }).error, 'A walkthrough needs at least one step.');
  assert.match(parseWalkthrough({ title: 'x', steps: Array(61).fill('s') }).error!, /at most 60/);
  const w = parseWalkthrough({ title: 'Set up', steps: ['Open Settings', { text: 'Click Save', target: 'Save' }] }).value!;
  assert.deepEqual(w.steps, [
    { text: 'Open Settings', target: '' },
    { text: 'Click Save', target: 'Save' },
  ]);
  assert.match(parseWalkthrough({ title: 'x', steps: [{ target: 'Save' }] }).error!, /text of step 1 is missing/);
  assert.match(parseWalkthrough({ title: 'x', steps: [null] }).error!, /Step 1 is not text/);
});

test('requests need a task; settings default the work type', () => {
  assert.equal(parseRequest({}).error, 'The task is missing.');
  assert.equal(parseRequest({ goal: 'Do it', issueKey: '' }).value?.issueKey, undefined);
  assert.equal(parseSettings({}).value?.issueType, 'Bug');
  assert.match(parseSettings({ spaceKey: 'has space' }).error!, /not a Confluence space key/);
  assert.equal(parseSettings({ spaceKey: '~alex' }).value?.spaceKey, '~alex');
});

test('search scores the share of words found', () => {
  const w = { title: 'Recurring invoice', goal: '', app: 'Xero', steps: [{ text: 'Open Sales', target: '' }] };
  assert.equal(matches(w, 'recurring invoice xero'), 1);
  // "in" is too short to count; it used to match inside "invoice".
  assert.equal(matches(w, 'invoice in quickbooks'), 1 / 2);
  assert.equal(matches(w, 'invoices'), 1);
  assert.equal(matches(w, 'voice'), 0);
  assert.equal(matches(w, ''), 0);
  assert.equal(matches(w, 'a'), 0);
});

test('tokens compare exactly, and bearer reads any header case', () => {
  assert.ok(sameToken('dd_abc', 'dd_abc'));
  assert.ok(!sameToken('dd_abc', 'dd_abd'));
  assert.ok(!sameToken('dd_abc', 'dd_abcd'));
  assert.ok(!sameToken('', ''));
  assert.ok(!sameToken(undefined, 'x'));
  assert.equal(bearer({ authorization: ['Bearer dd_1'] }), 'dd_1');
  assert.equal(bearer({ Authorization: 'bearer dd_2' }), 'dd_2');
  assert.equal(bearer({ Authorization: ['Basic xyz'] }), undefined);
  assert.equal(bearer(undefined), undefined);
});

test('the route is what follows the trigger id', () => {
  assert.equal(routeOf({ userPath: '/requests/abc/claim', path: '/x1/ID/requests/abc/claim' }), '/requests/abc/claim');
  assert.equal(routeOf({ path: '/x1/ID/reports/' }), '/reports');
  assert.equal(routeOf({ path: '/x1/ID' }), '/');
  assert.equal(routeOf({ userPath: '' }), '/');
});
