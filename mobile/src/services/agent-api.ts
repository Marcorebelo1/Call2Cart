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

async function sessionRequest(url: string, token: string, body?: string,
  messages = errors, signal?: AbortSignal) {
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, { once: true });
  if (signal?.aborted) controller.abort();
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
      throw new AgentApiError(messages[response.status] ?? `O backend respondeu com erro HTTP ${response.status}.`, response.status);
    }
    return await response.json();
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', abort);
  }
}

export type CartProposal = {
  shop: string;
  operation: 'add' | 'remove' | 'set_quantity' | 'clear';
  product_name?: string | null;
  quantity?: number | null;
  package?: string | null;
  total_price?: string | number | null;
  unit_price?: string | number | null;
  unit?: string | null;
  currency?: string | null;
  product_url?: string | null;
  substitution?: string | null;
};
export type CartApproval = {
  id: string; proposal: CartProposal; created_at: string; expires_at: string;
  status: 'pending' | 'approved' | 'rejected' | 'expired' | 'cancelled';
};
export type CodexOperation = Activity & { id: string; status: 'running' | 'completed' | 'error' | 'cancelled' };
export type CodexProgress = {
  id: string; status: 'running' | 'waiting_approval' | 'cancelling' | 'completed' | 'error' | 'cancelled';
  operations: CodexOperation[]; session: SessionSummary | null;
  run_id?: string; error_code?: string | null;
  pending_approval: CartApproval | null; approvals: CartApproval[];
};

const codexErrors: Record<number, string> = {
  ...errors,
  404: 'A sessão Codex não está disponível. O backend pode ter reiniciado ou não ter esta integração.',
  422: 'Pedido inválido. Escreve entre 1 e 2000 caracteres.',
};
const validDate = (value: unknown): value is string => typeof value === 'string' && Number.isFinite(Date.parse(value));
const optionalText = (value: unknown) => value == null || typeof value === 'string';
const validPrice = (value: unknown) => value == null ||
  ((typeof value === 'number' || (typeof value === 'string' && /^\d+(\.\d+)?$/.test(value))) &&
    Number.isFinite(Number(value)) && Number(value) >= 0);

function isApproval(value: unknown): value is CartApproval {
  if (!value || typeof value !== 'object') return false;
  const a = value as CartApproval;
  const p = a.proposal;
  if (!a.id || typeof a.id !== 'string' || !validDate(a.created_at) || !validDate(a.expires_at) ||
      !['pending', 'approved', 'rejected', 'expired', 'cancelled'].includes(a.status) ||
      !p || typeof p.shop !== 'string' || !p.shop.trim() ||
      !['add', 'remove', 'set_quantity', 'clear'].includes(p.operation)) return false;
  if (p.operation !== 'clear' && (typeof p.product_name !== 'string' || !p.product_name.trim())) return false;
  if ((p.operation === 'add' || p.operation === 'set_quantity') && p.quantity == null) return false;
  if (p.quantity != null && (!Number.isInteger(p.quantity) || p.quantity < 0)) return false;
  if ((p.operation === 'add' || p.operation === 'remove') && p.quantity === 0) return false;
  if (p.operation === 'clear' && (p.product_name != null || p.quantity != null)) return false;
  return [p.product_name, p.package, p.unit, p.currency, p.product_url, p.substitution].every(optionalText) &&
    validPrice(p.total_price) && validPrice(p.unit_price);
}

export function readCodexProgress(value: unknown, expectedId?: string): CodexProgress {
  const fail = () => { throw new AgentApiError('O backend devolveu um estado Codex inesperado. Não foi enviado outro pedido.'); };
  if (!value || typeof value !== 'object') return fail();
  const p = value as CodexProgress;
  if (typeof p.id !== 'string' || !p.id || (expectedId && p.id !== expectedId) ||
      !['running', 'waiting_approval', 'cancelling', 'completed', 'error', 'cancelled'].includes(p.status) ||
      !isActivityList(p.operations) || !p.operations.every(op => typeof op.id === 'string' &&
        ['running', 'completed', 'error', 'cancelled'].includes(op.status)) ||
      !Array.isArray(p.approvals) || !p.approvals.every(isApproval) ||
      (p.pending_approval != null && (!isApproval(p.pending_approval) || p.pending_approval.status !== 'pending')) ||
      (p.status === 'waiting_approval' && !p.pending_approval)) return fail();
  if (['completed', 'error', 'cancelled'].includes(p.status)) {
    const summary = readSession(p.session);
    if (!summary || summary.id !== p.id || summary.status !== p.status) return fail();
  }
  return p;
}

function codexUrl(address: string, id?: string) {
  return `${backendAddress(address)}/agent/codex/sessions${id ? '/' + encodeURIComponent(id) : ''}`;
}

export async function createCodexSession(address: string, token: string, text: string, signal?: AbortSignal) {
  if (!token.trim()) throw new AgentApiError('Introduz o token de acesso configurado no PC.');
  if (!text.trim() || text.trim().length > 2000) throw new AgentApiError(codexErrors[422]);
  try {
    return readCodexProgress(await sessionRequest(codexUrl(address), token.trim(), JSON.stringify({ text: text.trim() }), codexErrors, signal));
  } catch (error) {
    if (error instanceof AgentApiError) throw error;
    throw new AgentApiError('Não foi possível confirmar o início. O pedido pode ter chegado ao PC; não foi reenviado.');
  }
}

export async function getCodexSession(address: string, token: string, id: string, signal?: AbortSignal) {
  return readCodexProgress(await sessionRequest(codexUrl(address, id), token.trim(), undefined, codexErrors, signal), id);
}

export async function decideCodexApproval(address: string, token: string, id: string, approvalId: string, approved: boolean, signal?: AbortSignal) {
  const messages = { ...codexErrors, 409: 'A proposta já foi decidida, expirou ou deixou de estar pendente. A atualizar o estado.' };
  return readCodexProgress(await sessionRequest(`${codexUrl(address, id)}/approvals/${encodeURIComponent(approvalId)}/decision`,
    token.trim(), JSON.stringify({ approved }), messages, signal), id);
}

export async function cancelCodexSession(address: string, token: string, id: string, signal?: AbortSignal) {
  return readCodexProgress(await sessionRequest(`${codexUrl(address, id)}/cancel`, token.trim(), '{}', codexErrors, signal), id);
}

export async function followAgent(address: string, token: string, text: string,
  onProgress: (progress: AgentProgress) => void,
  onStarted: (cancel: () => Promise<void>) => void,
  options: { signal?: AbortSignal; foreground?: () => boolean } = {}): Promise<{ session: SessionSummary; runId?: string }> {
  const base = backendAddress(address);
  token = token.trim();
  if (!token) throw new AgentApiError('Introduz o token de acesso configurado no PC.');
  if (!text.trim() || text.trim().length > 500) throw new AgentApiError(errors[422]);
  await checkBackend(base);
  options.signal?.throwIfAborted();
  const url = `${base}/agent/sessions`;
  let started;
  try {
    started = await sessionRequest(url, token, JSON.stringify({ text: text.trim(), mode: 'cart' }), errors, options.signal);
  } catch (error) {
    if (error instanceof AgentApiError) throw error;
    throw new AgentApiError('Não foi possível confirmar o início. O pedido pode ter chegado ao PC.');
  }
  if (!started || typeof started.id !== 'string' || !started.id) {
    throw new AgentApiError('O backend não devolveu o identificador da sessão.');
  }
  const sessionUrl = `${url}/${encodeURIComponent(started.id)}`;
  onStarted(async () => { await sessionRequest(`${sessionUrl}/cancel`, token, '{}', errors, options.signal); });

  const deadline = Date.now() + 420_000;
  let operations: Activity[] = [];
  while (Date.now() < deadline) {
    await new Promise<void>((resolve) => {
      const abort = () => { clearTimeout(timer); resolve(); };
      const timer = setTimeout(() => { options.signal?.removeEventListener('abort', abort); resolve(); }, 2000);
      options.signal?.addEventListener('abort', abort, { once: true });
      if (options.signal?.aborted) abort();
    });
    options.signal?.throwIfAborted();
    if (options.foreground && !options.foreground()) continue;
    let progress;
    try {
      progress = await sessionRequest(sessionUrl, token, undefined, errors, options.signal);
    } catch (error) {
      options.signal?.throwIfAborted();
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
