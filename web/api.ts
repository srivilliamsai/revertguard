import { cloudAccessToken } from './cloudAuth';
import { runtime } from './runtime';

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  const token = runtime.mode === 'cloud' ? await cloudAccessToken() : undefined;
  const headers = new Headers({ 'Content-Type': 'application/json' });
  new Headers(init?.headers).forEach((value, key) => headers.set(key, value));
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await fetch(`/api${path}`, {
    ...init,
    credentials: 'same-origin',
    headers,
  });
  if (!response.ok) {
    const data = await response.json();
    const detail =
      typeof data.detail === 'string' ? data.detail : 'Please check the submitted fields.';
    throw new ApiError(response.status, data.code ?? 'request_failed', detail);
  }
  return response;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  return (await request(path, init)).json() as Promise<T>;
}

export async function apiBlob(path: string): Promise<Blob> {
  return (await request(path)).blob();
}

export const post = <T>(path: string, body?: unknown, headers?: Record<string, string>) =>
  api<T>(path, {
    method: 'POST',
    body: body === undefined ? undefined : JSON.stringify(body),
    headers,
  });
