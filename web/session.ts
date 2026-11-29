import type { QueryClient } from '@tanstack/react-query';
import { api, apiBlob, ApiError, post } from './api';
import { runtime } from './runtime';
import { cloudAccessToken } from './cloudAuth';
import type { Session } from './types';

const generations = new WeakMap<QueryClient, number>();
const generation = (client: QueryClient) => generations.get(client) ?? 0;

export function setOperatorSession(client: QueryClient, session: Session | null) {
  // Ignore outstanding responses from the session that is being replaced.
  generations.set(client, generation(client) + 1);
  void client.cancelQueries();
  client.setQueryData<Session | null>(['session'], session);
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== 'session' });
}

async function withOperatorSession<T>(client: QueryClient, request: () => Promise<T>): Promise<T> {
  const startedIn = generation(client);
  try {
    return await request();
  } catch (error) {
    if (error instanceof ApiError && error.status === 401 && generation(client) === startedIn) {
      setOperatorSession(client, null);
    }
    throw error;
  }
}

export function operatorApi<T>(client: QueryClient, path: string, init?: RequestInit) {
  return withOperatorSession(client, () => api<T>(path, init));
}

export function operatorBlob(client: QueryClient, path: string) {
  return withOperatorSession(client, () => apiBlob(path));
}

export function operatorPost<T>(
  client: QueryClient,
  path: string,
  body?: unknown,
  headers?: Record<string, string>,
) {
  return withOperatorSession(client, () => post<T>(path, body, headers));
}

export async function readOperatorSession(client: QueryClient, signal?: AbortSignal) {
  try {
    if (runtime.mode === 'cloud') {
      if (!(await cloudAccessToken())) return null;
      const result = await operatorApi<{ owner: string; access: 'operator' | 'pending' }>(
        client,
        '/access-status',
        { signal },
      );
      if (!result.owner || !['operator', 'pending'].includes(result.access))
        throw new Error('Invalid access status');
      return {
        ...result,
        mode: 'cloud' as const,
        display_name: result.access === 'operator' ? 'Operator' : 'Pending approval',
      };
    }
    return await operatorApi<Session>(client, '/session', { signal });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}
