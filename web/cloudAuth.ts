import { runtime } from './runtime';
import type { UserManager } from 'oidc-client-ts';

let manager: UserManager | undefined;
let callback: Promise<void> | undefined;

async function getManager() {
  if (runtime.mode !== 'cloud') throw new Error('Cloud authentication is unavailable');
  if (!manager) {
    const { UserManager, WebStorageStateStore } = await import('oidc-client-ts');
    manager = new UserManager({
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

export async function beginCloudSignIn() {
  callback = undefined;
  await (await getManager()).signinRedirect();
}

export function finishCloudSignIn() {
  // React StrictMode can mount the callback twice; consume OAuth state only once.
  callback ??= (async () => {
    await (await getManager()).signinRedirectCallback();
    window.history.replaceState({}, '', '/auth/callback');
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
