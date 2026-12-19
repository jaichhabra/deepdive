// Jira admin page: where reports and walkthroughs go, and the address and token to paste into Deepdive.
import React, { useEffect, useState } from 'react';
import ForgeReconciler, { Button, Code, Heading, Label, SectionMessage, Spinner, Stack, Text, Textfield } from '@forge/react';
import { call } from './call';

interface Settings {
  projectKey?: string;
  spaceKey?: string;
  issueType: string;
}
interface Admin {
  settings: Settings;
  inboxUrl: string;
  hasToken: boolean;
}

function App() {
  const [data, setData] = useState<Admin>();
  const [form, setForm] = useState<Settings>({ issueType: 'Bug' });
  const [token, setToken] = useState<string>();
  const [message, setMessage] = useState<{ ok: boolean; text: string }>();

  useEffect(() => {
    call<Admin>('admin')
      .then((d) => {
        setData(d);
        setForm(d.settings);
      })
      .catch((e: Error) => setMessage({ ok: false, text: e.message }));
  }, []);

  const save = async () => {
    const res = await call<{ settings?: Settings; error?: string }>('saveSettings', form);
    setMessage(res.error ? { ok: false, text: res.error } : { ok: true, text: 'Saved.' });
  };

  const makeToken = async () => {
    const res = await call<{ token: string }>('newToken');
    setToken(res.token);
    setData((d) => (d ? { ...d, hasToken: true } : d));
  };

  if (!data && !message) return <Spinner label="Loading" />;

  return (
    <Stack space="space.300">
      <Heading size="medium">Deepdive</Heading>
      {message && (
        <SectionMessage appearance={message.ok ? 'success' : 'error'}>
          <Text>{message.text}</Text>
        </SectionMessage>
      )}

      <Stack space="space.100">
        <Heading size="small">Connect Deepdive</Heading>
        <Text>In Deepdive, open Settings, then Atlassian, and paste this address and a token.</Text>
        {data && <Code>{data.inboxUrl}</Code>}
        {token ? (
          <SectionMessage appearance="warning" title="Copy this token now">
            <Text>It is not shown again. Anyone with it can send reports to this site.</Text>
            <Code>{token}</Code>
          </SectionMessage>
        ) : (
          <Text>{data?.hasToken ? 'A token is set. Making a new one disconnects every computer using the old one.' : 'No token yet.'}</Text>
        )}
        <Button onClick={makeToken}>{data?.hasToken ? 'Make a new token' : 'Make a token'}</Button>
      </Stack>

      <Stack space="space.100">
        <Heading size="small">Where things go</Heading>
        <Label labelFor="projectKey">Jira project for new screen reports</Label>
        <Textfield
          id="projectKey"
          name="projectKey"
          placeholder="e.g. SUP"
          value={form.projectKey ?? ''}
          onChange={(e) => setForm({ ...form, projectKey: e.target.value.trim().toUpperCase() || undefined })}
        />
        <Label labelFor="issueType">Work type</Label>
        <Textfield
          id="issueType"
          name="issueType"
          value={form.issueType}
          onChange={(e) => setForm({ ...form, issueType: e.target.value })}
        />
        <Label labelFor="spaceKey">Confluence space for walkthroughs (optional)</Label>
        <Textfield
          id="spaceKey"
          name="spaceKey"
          placeholder="e.g. HOWTO"
          value={form.spaceKey ?? ''}
          onChange={(e) => setForm({ ...form, spaceKey: e.target.value.trim() || undefined })}
        />
        <Button appearance="primary" onClick={save}>
          Save
        </Button>
      </Stack>
    </Stack>
  );
}

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
