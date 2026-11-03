import { readSession, type SessionSummary } from '@/services/session-history';

export type AgentAnswer = { run_id: string; status: 'completed'; answer: string; session?: SessionSummary };

export class AgentApiError extends Error {
  constructor(message: string, public readonly runId?: string, public readonly session?: SessionSummary) {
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
  404: 'Este servidor não disponibiliza /agent/query. Reinicia o backend com o código atual e confirma o endereço do PC.',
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

export async function queryAgent(address: string, token: string, text: string): Promise<AgentAnswer> {
  const base = backendAddress(address);
  if (!token.trim()) throw new AgentApiError('Introduz o token de acesso configurado no PC.');
  if (!text.trim() || text.trim().length > 500) throw new AgentApiError(errors[422]);
  // Distingue um servidor inacessível de uma tarefa longa do Qwen.
  await checkBackend(base);
  const controller = new AbortController();
  // Margem acima dos 360 s do agente; interromper HTTP não cancela a tarefa no PC.
  const timer = setTimeout(() => controller.abort(), 420_000);
  try {
    const response = await fetch(`${base}/agent/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token.trim()}` },
      body: JSON.stringify({ text: text.trim(), mode: 'search' }),
      signal: controller.signal,
      redirect: 'error',
    });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      throw new AgentApiError(errors[response.status] ?? `O backend respondeu com erro HTTP ${response.status}.`,
        typeof body?.detail?.run_id === 'string' ? body.detail.run_id : undefined, readSession(body?.detail?.session));
    }
    if (body?.status !== 'completed' || typeof body.run_id !== 'string' || !body.run_id.trim() ||
        typeof body.answer !== 'string' || !body.answer.trim()) {
      throw new AgentApiError('O backend devolveu uma resposta inesperada.');
    }
    return { run_id: body.run_id, status: 'completed', answer: body.answer, session: readSession(body.session) };
  } catch (error) {
    if (error instanceof AgentApiError) throw error;
    throw new AgentApiError(controller.signal.aborted
      ? 'A espera pela resposta excedeu 7 minutos. O pedido pode continuar no PC; verifica-o antes de repetir.'
      : 'Não foi possível receber a resposta. Verifica o IP, Wi-Fi e backend. O pedido pode ter chegado ao PC; verifica-o antes de repetir.');
  } finally {
    clearTimeout(timer);
  }
}
