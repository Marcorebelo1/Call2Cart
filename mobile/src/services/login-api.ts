// Login pelo agente: serviço separado no PC, só por HTTPS (certificado local instalado no iPhone).
// As credenciais seguem apenas no pedido que inicia o login; nunca vão para o histórico.

export type LoginStatus = 'logged_in' | 'already_logged_in' | 'not_confirmed' | 'failed' | 'cancelled';
export type LoginWaiting = 'code' | 'human_check' | null;

export type LoginProgress = {
  id: string;
  state: 'running' | 'waiting' | 'finished';
  waiting: LoginWaiting;
  reason: string;
  activity: string;
  steps: number;
  result: { status: LoginStatus; message: string } | null;
};

export type LoginCredentials = { storeUrl: string; identifier: string; password: string };

export const LOGIN_PORT = 8443;

export const loginStatusLabel: Record<LoginStatus, string> = {
  logged_in: 'Sessão iniciada',
  already_logged_in: 'A sessão já estava iniciada',
  not_confirmed: 'Login não confirmado',
  failed: 'O login falhou',
  cancelled: 'Login cancelado',
};

export class LoginApiError extends Error {
  constructor(message: string, public readonly status?: number) {
    super(message);
  }
}

export function loginAddress(value: string): string {
  let url: URL;
  try {
    url = new URL(value.trim());
  } catch {
    throw new LoginApiError(`Indica o endereço do login, por exemplo https://192.168.1.10:${LOGIN_PORT}.`);
  }
  if (url.protocol !== 'https:' || url.username || url.password || url.pathname !== '/' || url.search || url.hash) {
    throw new LoginApiError(`O login só funciona por HTTPS: usa https://IP-do-PC:${LOGIN_PORT}, sem caminhos.`);
  }
  return url.origin;
}

/** The same PC as the backend address, on the login port: https://IP:8443. */
export function defaultLoginAddress(backend: string): string {
  try {
    const host = new URL(backend.trim()).hostname;
    return host ? `https://${host}:${LOGIN_PORT}` : '';
  } catch {
    return '';
  }
}

export function storeAddress(value: string): string {
  let url: URL;
  try {
    url = new URL(value.trim());
  } catch {
    throw new LoginApiError('Indica o endereço da loja, por exemplo https://www.continente.pt/.');
  }
  if (url.protocol !== 'https:' || url.username || url.password) {
    throw new LoginApiError('O endereço da loja tem de começar por https://.');
  }
  return url.href;
}

export function isLoginProgress(value: unknown): value is LoginProgress {
  const item = value as LoginProgress;
  return !!item && typeof item.id === 'string' && ['running', 'waiting', 'finished'].includes(item.state) &&
    (item.waiting === null || item.waiting === 'code' || item.waiting === 'human_check') &&
    typeof item.activity === 'string' && (item.result === null ||
      (typeof item.result?.status === 'string' && typeof item.result?.message === 'string'));
}

const errors: Record<number, string> = {
  401: 'Token inválido ou ausente. Confirma o token configurado no PC.',
  404: 'O login já não está disponível no PC. O serviço pode ter reiniciado.',
  409: 'O serviço de login está ocupado.',
  422: 'Dados de login inválidos. Confirma o endereço da loja, o email ou telemóvel e a password.',
  503: 'Configuração do login inválida no PC.',
};

async function loginRequest(url: string, token: string, body?: object): Promise<LoginProgress> {
  if (!token.trim()) throw new LoginApiError('Introduz primeiro o token de acesso ao PC.');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  let response: Response;
  try {
    response = await fetch(url, {
      method: body === undefined ? 'GET' : 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token.trim()}` },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
      redirect: 'error',
    });
  } catch {
    throw new LoginApiError('Não foi possível contactar o serviço de login. Confirma que está a correr no PC, ' +
      'o endereço https e o certificado instalado no iPhone.');
  } finally {
    clearTimeout(timer);
  }
  let data: unknown = null;
  try { data = await response.json(); } catch { data = null; }
  if (!response.ok) {
    const message = (data as { detail?: { message?: unknown } })?.detail?.message;
    throw new LoginApiError(typeof message === 'string' && response.status !== 422 ? message :
      errors[response.status] ?? `O serviço de login respondeu com erro HTTP ${response.status}.`, response.status);
  }
  if (!isLoginProgress(data)) throw new LoginApiError('Resposta inesperada do serviço de login.');
  return data;
}

export function startLogin(address: string, token: string, credentials: LoginCredentials) {
  return loginRequest(`${loginAddress(address)}/login/sessions`, token, {
    store_url: storeAddress(credentials.storeUrl),
    identifier: credentials.identifier.trim(),
    password: credentials.password,
  });
}

export function getLogin(address: string, token: string, id: string) {
  return loginRequest(`${loginAddress(address)}/login/sessions/${encodeURIComponent(id)}`, token);
}

export function sendLoginCode(address: string, token: string, id: string, code: string) {
  return loginRequest(`${loginAddress(address)}/login/sessions/${encodeURIComponent(id)}/code`, token, { code: code.trim() });
}

export function continueLogin(address: string, token: string, id: string) {
  return loginRequest(`${loginAddress(address)}/login/sessions/${encodeURIComponent(id)}/continue`, token, {});
}

export function cancelLogin(address: string, token: string, id: string) {
  return loginRequest(`${loginAddress(address)}/login/sessions/${encodeURIComponent(id)}/cancel`, token, {});
}
