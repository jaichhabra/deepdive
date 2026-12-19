// Confluence byline popup on a walkthrough page: its steps, and a button to replay them on your screen.
import React, { useEffect, useState } from 'react';
import ForgeReconciler, { Button, Heading, SectionMessage, Spinner, Stack, Text } from '@forge/react';
import { call } from './call';

interface Byline {
  walkthrough?: { id: string; title: string; app?: string; goal?: string; stepTexts: string[] };
}

function App() {
  const [data, setData] = useState<Byline>();
  const [state, setState] = useState<{ ok: boolean; text: string }>();

  useEffect(() => {
    call<Byline>('byline')
      .then(setData)
      .catch((e: Error) => setState({ ok: false, text: e.message }));
  }, []);

  const replay = async () => {
    const res = await call<{ requestId?: string; error?: string }>('replay');
    setState(
      res.error
        ? { ok: false, text: res.error }
        : { ok: true, text: 'Sent. Deepdive on your computer will point at each step; you do the clicking.' },
    );
  };

  if (!data && !state) return <Spinner label="Loading" />;
  const w = data?.walkthrough;
  if (!w) return <Text>This page was not recorded with Deepdive.</Text>;

  return (
    <Stack space="space.150">
      <Heading size="small">{w.title}</Heading>
      {w.app && <Text>{`In ${w.app}, ${w.stepTexts.length} steps.`}</Text>}
      {w.stepTexts.slice(0, 8).map((s, i) => (
        <Text key={i}>{`${i + 1}. ${s}`}</Text>
      ))}
      {w.stepTexts.length > 8 && <Text>{`…and ${w.stepTexts.length - 8} more on the page.`}</Text>}
      {state && (
        <SectionMessage appearance={state.ok ? 'success' : 'error'}>
          <Text>{state.text}</Text>
        </SectionMessage>
      )}
      <Button appearance="primary" onClick={replay}>
        Show me on my screen
      </Button>
    </Stack>
  );
}

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
