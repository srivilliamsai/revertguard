export type RuntimeConfig =
  | { mode: 'local' }
  | {
      mode: 'cloud';
      authority: string;
      clientId: string;
      authDomain: string;
      region: string;
      registration?: 'open' | 'closed';
    };

export let runtime: RuntimeConfig = { mode: 'local' };

export function configureRuntime(value: unknown, hostname = window.location.hostname) {
  const config = value as Partial<Omit<Extract<RuntimeConfig, { mode: 'cloud' }>, 'mode'>> & {
    mode?: 'local' | 'cloud';
  };
  if (config.mode === 'local' && ['localhost', '127.0.0.1'].includes(hostname)) {
    runtime = { mode: 'local' };
    return;
  }
  if (
    config.mode !== 'cloud' ||
    config.region !== 'us-east-1' ||
    !/^https:\/\/cognito-idp\.us-east-1\.amazonaws\.com\/us-east-1_[\w]+$/.test(
      config.authority ?? '',
    ) ||
    !/^https:\/\/[a-z0-9-]+\.auth\.us-east-1\.amazoncognito\.com$/.test(config.authDomain ?? '') ||
    !/^[a-z0-9]+$/.test(config.clientId ?? '')
  ) {
    throw new Error('Invalid runtime configuration');
  }
  runtime = config as Extract<RuntimeConfig, { mode: 'cloud' }>;
}

export async function loadRuntime() {
  const response = await fetch('/config.json', { cache: 'no-store', credentials: 'omit' });
  if (!response.ok) throw new Error('Runtime configuration is unavailable');
  configureRuntime(await response.json());
}
