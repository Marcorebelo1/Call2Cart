import { File, Paths } from 'expo-file-system';
import { Platform } from 'react-native';

export type Activity = { elapsed_ms: number; description: string };
export type CartChange = {
  approval_id: string;
  operation: 'add' | 'remove' | 'set_quantity' | 'clear';
  name: string | null;
  quantity: number | null;
  quantity_after: number;
  url: string | null;
};

export type SessionSummary = {
  id: string;
  // Absent in sessions saved before the model choice existed.
  model?: string | null;
  started_at: string;
  duration_ms: number;
  status: 'completed' | 'error' | 'cancelled';
  request: string;
  description: string;
  products: { name: string; url: string }[];
  cart: { name: string; quantity: number }[];
  operations: Activity[];
  cart_changes?: CartChange[];
};

const storageKey = 'call2cart-history-v1';

export type ActiveSession = { id: string; address: string; request: string; cancelling?: boolean };
const activeKey = 'call2cart-active-codex-v1';

export function loadActiveSession(): ActiveSession | null {
  const file = Platform.OS === 'web' ? null : new File(Paths.document, activeKey + '.json');
  const stored = Platform.OS === 'web' ? globalThis.localStorage?.getItem(activeKey) : file?.exists ? file.textSync() : null;
  if (!stored) return null;
  const value = JSON.parse(stored);
  if (!value || typeof value.id !== 'string' || !value.id || typeof value.request !== 'string' ||
      typeof value.address !== 'string' || (value.cancelling !== undefined && typeof value.cancelling !== 'boolean')) {
    throw new Error('Sessão ativa inválida.');
  }
  const url = new URL(value.address);
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash || url.pathname !== '/') {
    throw new Error('Endereço da sessão ativa inválido.');
  }
  return { id: value.id, address: url.origin, request: value.request, cancelling: value.cancelling === true };
}

export async function saveActiveSession(active: ActiveSession | null) {
  // Whitelist: credentials and full tool/browser outputs never enter this file.
  const data = JSON.stringify(active && { id: active.id, address: active.address, request: active.request, cancelling: active.cancelling === true });
  if (Platform.OS === 'web') {
    if (active) globalThis.localStorage.setItem(activeKey, data);
    else globalThis.localStorage.removeItem(activeKey);
  } else {
    const file = new File(Paths.document, activeKey + '.json');
    if (!active) { if (file.exists) file.delete(); return; }
    const temporary = new File(Paths.document, activeKey + '.tmp');
    temporary.create({ overwrite: true });
    temporary.write(data);
    await temporary.move(file, { overwrite: true });
  }
}

function historyFile() {
  return new File(Paths.document, storageKey + '.json');
}

const validTime = (ms: unknown) => typeof ms === 'number' && Number.isFinite(ms) && ms >= 0;

export function isProductUrl(value: unknown): value is string {
  if (typeof value !== 'string' || value.length > 1500 || /[\s\\]/.test(value)) return false;
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) && !!url.hostname && !url.username && !url.password &&
      ![...url.searchParams.keys()].some(key => ['token', 'password', 'access_token', 'refresh_token', 'id_token', 'code', 'session', 'sessionid', 'session_id', 'cookie', 'authorization'].includes(key.toLowerCase()));
  } catch { return false; }
}

function isCartChange(value: unknown): value is CartChange {
  if (!value || typeof value !== 'object') return false;
  const change = value as CartChange;
  if ((change.operation === 'add' && (change.quantity == null || change.quantity <= 0)) ||
      (change.operation === 'set_quantity' && (change.quantity == null || change.quantity_after !== change.quantity)) ||
      (change.operation === 'clear' && change.quantity_after !== 0) ||
      (change.operation === 'remove' && (change.quantity === 0 || (change.quantity === null && change.quantity_after !== 0)))) return false;
  return typeof change.approval_id === 'string' && !!change.approval_id &&
    ['add', 'remove', 'set_quantity', 'clear'].includes(change.operation) &&
    (change.operation === 'clear' ? change.name === null && change.quantity === null : typeof change.name === 'string' && !!change.name) &&
    (change.quantity === null || (Number.isInteger(change.quantity) && change.quantity >= 0)) &&
    Number.isInteger(change.quantity_after) && change.quantity_after >= 0 &&
    (change.url === null || isProductUrl(change.url));
}

export function isActivityList(value: unknown): value is Activity[] {
  return Array.isArray(value) && value.every((item) =>
    item && validTime(item.elapsed_ms) && typeof item.description === 'string');
}

export function readSession(value: unknown): SessionSummary | undefined {
  if (!value || typeof value !== 'object') return;
  const session = value as SessionSummary;
  if (typeof session.id !== 'string' || !session.id ||
      typeof session.started_at !== 'string' || !Number.isFinite(Date.parse(session.started_at)) ||
      !validTime(session.duration_ms) || !['completed', 'error', 'cancelled'].includes(session.status) ||
      typeof session.request !== 'string' || typeof session.description !== 'string' ||
      !Array.isArray(session.products) || !session.products.every((item) =>
        item && typeof item.name === 'string' && isProductUrl(item.url)) ||
      !Array.isArray(session.cart) || !session.cart.every((item) =>
        item && typeof item.name === 'string' && Number.isInteger(item.quantity) && item.quantity > 0) ||
      !isActivityList(session.operations) ||
      (session.model != null && typeof session.model !== 'string') ||
      (session.cart_changes !== undefined && (!Array.isArray(session.cart_changes) || !session.cart_changes.every(isCartChange)))) return;
  return session;
}

export function loadHistory(): SessionSummary[] {
  const stored = Platform.OS === 'web'
    ? globalThis.localStorage?.getItem(storageKey)
    : historyFile().exists ? historyFile().textSync() : null;
  if (!stored) return [];
  const sessions: unknown = JSON.parse(stored);
  if (!Array.isArray(sessions)) throw new Error('Histórico inválido.');
  const valid = sessions.map(readSession).filter((session) => session !== undefined);
  if (valid.length !== sessions.length) throw new Error('Histórico inválido.');
  return valid;
}

export async function saveHistory(sessions: SessionSummary[]) {
  const data = JSON.stringify(sessions.map(session => ({
    id: session.id, ...(typeof session.model === 'string' ? { model: session.model } : {}),
    started_at: session.started_at, duration_ms: session.duration_ms, status: session.status,
    request: session.request, description: session.description,
    products: session.products.map(({ name, url }) => ({ name, url })),
    cart: session.cart.map(({ name, quantity }) => ({ name, quantity })),
    operations: session.operations.map(({ elapsed_ms, description }) => ({ elapsed_ms, description })),
    ...(session.cart_changes === undefined ? {} : { cart_changes: session.cart_changes.map(({ approval_id, operation, name, quantity, quantity_after, url }) =>
      ({ approval_id, operation, name, quantity, quantity_after, url })) }),
  })));
  if (Platform.OS === 'web') {
    globalThis.localStorage.setItem(storageKey, data);
  } else {
    const file = historyFile();
    const temporary = new File(Paths.document, storageKey + '.tmp');
    temporary.create({ overwrite: true });
    temporary.write(data);
    await temporary.move(file, { overwrite: true });
  }
}

export const sessionDate = (value: string) => new Date(value).toLocaleDateString('pt-PT', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/Lisbon' });
export const sessionTime = (value: string) => new Date(value).toLocaleTimeString('pt-PT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Lisbon' });
export const sessionStatus = (session: SessionSummary) => ({
  completed: 'Concluída', error: 'Falhou', cancelled: 'Cancelada',
})[session.status];

/** "codex" → "Codex (harness externo)"; "ollama:qwen3:8b" → "qwen3:8b (agente local)". */
export function modelName(id: string) {
  if (id === 'codex') return 'Codex (harness externo)';
  return id.startsWith('ollama:') ? `${id.slice(7)} (agente local)` : id;
}

export function elapsedTime(ms: number) {
  const seconds = Math.floor(ms / 1000);
  return [Math.floor(seconds / 60), seconds % 60].map((value) => String(value).padStart(2, '0')).join(':');
}

export function cartChangeText(change: CartChange) {
  switch (change.operation) {
    case 'add': return `Adicionado: ${change.name} · +${change.quantity} un. · total observado: ${change.quantity_after} un.`;
    case 'remove': return `Removido: ${change.name} · ${change.quantity == null ? 'linha completa' : `${change.quantity} un. retiradas`} · total observado: ${change.quantity_after} un.`;
    case 'set_quantity': return `Quantidade alterada: ${change.name} · total: ${change.quantity_after} un.`;
    case 'clear': return 'Carrinho esvaziado.';
  }
}
