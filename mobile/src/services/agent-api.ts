import { isActivityList, readSession, type Activity, type SessionSummary } from '@/services/session-history';

type AgentProgress = { operations: Activity[]; reconnecting: boolean; cancelling?: boolean };

export class AgentApiError extends Error {
  constructor(message: string, public readonly status?: number) {
    super(message);
  }
}

export function backendAddress(value: string): string {
  let url: URL;
  try {
    url = new URL(value.trim());
  } catch {
    throw new AgentApiError('Indica o endereço completo do PC, por exemplo http://192.168.1.10:8000.');
  }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
      url.pathname !== '/' || url.search || url.hash) {
    throw new AgentApiError('Usa apenas http://IP-do-PC:8000, sem caminhos nem credenciais.');
  }
  return url.origin;
}

const errors: Record<number, string> = {
  401: 'Token inválido ou ausente. Confirma o token configurado no PC.',
  404: 'Este servidor não disponibiliza /agent/sessions. Reinicia o backend com o código atual e confirma o endereço do PC.',
  409: 'O agente está ocupado. Espera que o pedido anterior termine antes de tentar novamente.',
  422: 'Pedido inválido. Escreve entre 1 e 500 caracteres.',
  502: 'O agente não conseguiu concluir o pedido. Consulta o registo no PC.',
  503: 'Configura CALL2CART_API_TOKEN no terminal do backend e reinicia o servidor.',
  504: 'O agente excedeu o tempo disponível. Consulta o registo no PC.',
};

export async function checkBackend(base: string): Promise<void> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch(`${base}/health`, { signal: controller.signal, redirect: 'error' });
    const body = await response.json();
    if (!response.ok || body?.status !== 'ok') {
      throw new AgentApiError('O endereço não respondeu como backend Call2Cart. Confirma o IP e a porta.');
    }
  } catch (error) {
    if (error instanceof AgentApiError) throw error;
    throw new AgentApiError(controller.signal.aborted
      ? 'O backend não respondeu em 5 segundos. Confirma que está ligado e verifica o IP e o Wi-Fi. O pedido não foi enviado ao agente.'
      : 'Não foi possível contactar o backend. Confirma que está ligado e verifica o IP e o Wi-Fi. O pedido não foi enviado ao agente.');
  } finally {
    clearTimeout(timer);
  }
}

async function sessionRequest(url: string, token: string, body?: string) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch(url, {
      method: body === undefined ? 'GET' : 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body,
      signal: controller.signal,
      redirect: 'error',
    });
    if (!response.ok) {
      throw new AgentApiError(errors[response.status] ?? `O backend respondeu com erro HTTP ${response.status}.`, response.status);
    }
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function followAgent(address: string, token: string, text: string,
  onProgress: (progress: AgentProgress) => void,
  onStarted: (cancel: () => Promise<void>) => void): Promise<{ session: SessionSummary; runId?: string }> {
  const base = backendAddress(address);
  token = token.trim();
  if (!token) throw new AgentApiError('Introduz o token de acesso configurado no PC.');
  if (!text.trim() || text.trim().length > 500) throw new AgentApiError(errors[422]);
  await checkBackend(base);
  const url = `${base}/agent/sessions`;
  let started;
  try {
    started = await sessionRequest(url, token, JSON.stringify({ text: text.trim(), mode: 'search' }));
  } catch (error) {
    if (error instanceof AgentApiError) throw error;
    throw new AgentApiError('Não foi possível confirmar o início. O pedido pode ter chegado ao PC.');
  }
  if (!started || typeof started.id !== 'string' || !started.id) {
    throw new AgentApiError('O backend não devolveu o identificador da sessão.');
  }
  const sessionUrl = `${url}/${encodeURIComponent(started.id)}`;
  onStarted(async () => { await sessionRequest(`${sessionUrl}/cancel`, token, '{}'); });

  const deadline = Date.now() + 420_000;
  let operations: Activity[] = [];
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    let progress;
    try {
      progress = await sessionRequest(sessionUrl, token);
    } catch (error) {
      if (error instanceof AgentApiError) {
        if (error.status === 404) {
          throw new AgentApiError('A sessão já não está disponível no PC. Verifica se o backend foi reiniciado.');
        }
        if (error.status !== undefined && error.status < 500) throw error;
      }
      onProgress({ operations, reconnecting: true });
      continue;
    }
    if (progress?.id !== started.id || !isActivityList(progress.operations)) {
      throw new AgentApiError('O backend devolveu um estado de sessão inesperado.');
    }
    operations = progress.operations;
    onProgress({ operations, reconnecting: false, cancelling: progress.status === 'cancelling' });
    if (progress.status === 'running' || progress.status === 'cancelling') continue;
    const session = readSession(progress.session);
    if (!session || session.id !== started.id || session.status !== progress.status) {
      throw new AgentApiError('O backend devolveu um resumo de sessão inesperado.');
    }
    return { session, runId: typeof progress.run_id === 'string' ? progress.run_id : undefined };
  }
  throw new AgentApiError('A espera pela sessão excedeu 7 minutos. Verifica o estado do pedido no PC.');
}
