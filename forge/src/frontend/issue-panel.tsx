// Jira issue panel: what Deepdive saw on screen for this work item, its walkthroughs, and a button to
// have Deepdive show the person the steps on their own screen.
import React, { useEffect, useState } from 'react';
import ForgeReconciler, {
  Button,
  Heading,
  Inline,
  Link,
  Lozenge,
  SectionMessage,
  Spinner,
  Stack,
  Text,
  Textfield,
} from '@forge/react';
import { call } from './call';

interface Report {
  id: string;
  kind: 'bug' | 'answer';
  title: string;
  app?: string;
  question?: string;
  answer?: string;
  onScreen: string[];
  at: string;
}
interface Request {
  id: string;
  goal: string;
  status: 'waiting' | 'claimed' | 'done';
}
interface Walkthrough {
  id: string;
  title: string;
  app?: string;
  steps: number;
  url?: string;
}
interface Panel {
  issueKey: string;
  reports: Report[];
  requests: Request[];
  walkthroughs: Walkthrough[];
}

const STATUS = { waiting: 'Waiting for Deepdive', claimed: 'Showing now', done: 'Recorded' } as const;
const when = (iso: string) => new Date(iso).toLocaleString();

function App() {
  const [data, setData] = useState<Panel>();
  const [error, setError] = useState<string>();
  const [goal, setGoal] = useState('');
  const [sending, setSending] = useState(false);

  const load = () =>
    call<Panel>('panel')
      .then(setData)
      .catch((e: Error) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  const showMe = async (body: { goal: string; walkthroughId?: string; app?: string }) => {
    setSending(true);
    setError(undefined);
    const res = await call<{ requestId?: string; error?: string }>('showMe', body);
    setSending(false);
    if (res.error) setError(res.error);
    else {
      setGoal('');
      load();
    }
  };

  if (!data && !error) return <Spinner label="Loading Deepdive" />;

  return (
    <Stack space="space.200">
      {error && <SectionMessage appearance="error"><Text>{error}</Text></SectionMessage>}

      <Stack space="space.100">
        <Heading size="small">Show me on my screen</Heading>
        <Text>Deepdive on your computer points at each step while you click. The steps are saved for the team.</Text>
        <Inline space="space.100" alignBlock="center">
          <Textfield
            name="goal"
            placeholder="What do you need to do? e.g. reproduce this in the billing screen"
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
          />
          <Button appearance="primary" isDisabled={!goal.trim() || sending} onClick={() => showMe({ goal })}>
            Ask Deepdive
          </Button>
        </Inline>
      </Stack>

      {data && data.requests.length > 0 && (
        <Stack space="space.050">
          {data.requests.map((r) => (
            <Inline key={r.id} space="space.100" alignBlock="center">
              <Lozenge appearance={r.status === 'done' ? 'success' : 'inprogress'}>{STATUS[r.status]}</Lozenge>
              <Text>{r.goal}</Text>
            </Inline>
          ))}
        </Stack>
      )}

      {data && data.walkthroughs.length > 0 && (
        <Stack space="space.100">
          <Heading size="small">Walkthroughs</Heading>
          {data.walkthroughs.map((w) => (
            <Inline key={w.id} space="space.100" alignBlock="center">
              {w.url ? <Link href={w.url}>{w.title}</Link> : <Text>{w.title}</Text>}
              <Text>{`${w.steps} steps${w.app ? ` in ${w.app}` : ''}`}</Text>
              <Button appearance="subtle" onClick={() => showMe({ goal: w.title, walkthroughId: w.id, app: w.app })}>
                Replay on my screen
              </Button>
            </Inline>
          ))}
        </Stack>
      )}

      {data && (
        <Stack space="space.100">
          <Heading size="small">What Deepdive saw</Heading>
          {data.reports.length === 0 ? (
            <Text>Nothing yet. In Deepdive, choose "Send to Jira" after asking about your screen.</Text>
          ) : (
            data.reports.map((r) => (
              <Stack key={r.id} space="space.050">
                <Inline space="space.100" alignBlock="center">
                  <Lozenge appearance={r.kind === 'bug' ? 'removed' : 'default'}>{r.kind === 'bug' ? 'Problem' : 'Answer'}</Lozenge>
                  <Text>{`${r.title}${r.app ? ` · ${r.app}` : ''} · ${when(r.at)}`}</Text>
                </Inline>
                {r.question && <Text>{`Asked: ${r.question}`}</Text>}
                {r.answer && <Text>{`Deepdive: ${r.answer}`}</Text>}
                {r.onScreen.length > 0 && <Text>{`On screen: ${r.onScreen.slice(0, 12).join(', ')}`}</Text>}
              </Stack>
            ))
          )}
        </Stack>
      )}
    </Stack>
  );
}

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
