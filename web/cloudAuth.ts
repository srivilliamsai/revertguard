import { runtime } from './runtime';
import type { UserManager } from 'oidc-client-ts';

let manager: UserManager | undefined;
let callback: Promise<string> | undefined;

async function getManager(signup = false) {
  if (runtime.mode !== 'cloud') throw new Error('Cloud authentication is unavailable');
  if (!manager || signup) {
    const { UserManager, WebStorageStateStore } = await import('oidc-client-ts');
    const auth = new UserManager({
      ...(signup
        ? { metadataSeed: { authorization_endpoint: runtime.authDomain + '/signup' } }
        : {}),
      authority: runtime.authority,
      client_id: runtime.clientId,
      redirect_uri: `${window.location.origin}/auth/callback`,
      response_type: 'code',
      scope: 'openid email',
      disablePKCE: false,
      automaticSilentRenew: false,
      userStore: new WebStorageStateStore({ store: window.sessionStorage }),
      stateStore: new WebStorageStateStore({ store: window.sessionStorage }),
    });
    if (signup) return auth;
    manager = auth;
  }
  return manager;
}

export async function cloudAccessToken() {
  if (runtime.mode !== 'cloud') return undefined;
  const auth = await getManager();
  const user = await auth.getUser();
  if (!user || user.expired) {
    await auth.removeUser();
    return undefined;
  }
  return user.access_token;
}

export function appReturnPath(value: unknown): string {
  if (typeof value !== 'string' || !/^\/app(?:[/?#]|$)/.test(value) || value.includes('\\'))
    return '/app/dashboard';
  try {
    const url = new URL(value, window.location.origin);
    if (
      url.origin !== window.location.origin ||
      !(url.pathname === '/app' || url.pathname.startsWith('/app/'))
    )
      return '/app/dashboard';
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return '/app/dashboard';
  }
}

export async function beginCloudSignIn(
  returnTo?: string,
  intent: 'signin' | 'signup' | 'reauth' = 'signin',
) {
  const signup = intent === 'signup';
  if (signup && (runtime.mode !== 'cloud' || runtime.registration !== 'open'))
    throw new Error('Public registration is closed.');
  callback = undefined;
  await (
    await getManager(signup)
  ).signinRedirect({
    state: { returnTo: appReturnPath(returnTo) },
    ...(intent === 'reauth' ? { prompt: 'login' } : {}),
  });
}

export function finishCloudSignIn() {
  // React StrictMode can mount the callback twice; consume OAuth state only once.
  callback ??= (async () => {
    const user = await (await getManager()).signinRedirectCallback();
    const state = user.state as { returnTo?: unknown } | undefined;
    window.history.replaceState({}, '', '/auth/callback');
    return appReturnPath(state?.returnTo);
  })();
  return callback;
}

export async function cloudSignOut() {
  if (runtime.mode !== 'cloud') return;
  await (await getManager()).removeUser();
  const params = new URLSearchParams({
    client_id: runtime.clientId,
    logout_uri: `${window.location.origin}/`,
  });
  window.location.assign(`${runtime.authDomain}/logout?${params}`);
}
