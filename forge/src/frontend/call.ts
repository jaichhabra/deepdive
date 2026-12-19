// invoke() only wraps the answer in { body, metadata } when it is called with metadata, which these views
// never do, so the answer is the resolver's return value.
import { invoke } from '@forge/bridge';

export const call = <T>(key: string, payload?: object) =>
  invoke<T>(key, payload as Record<string, unknown>) as Promise<T>;
