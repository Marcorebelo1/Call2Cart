import { File, Paths } from 'expo-file-system';
import { Platform } from 'react-native';

export type Activity = { elapsed_ms: number; description: string };

export type SessionSummary = {
  id: string;
  started_at: string;
  duration_ms: number;
  status: 'completed' | 'error' | 'cancelled';
  request: string;
  description: string;
  products: { name: string; url: string }[];
  cart: { name: string; quantity: number }[];
  operations: Activity[];
};

const storageKey = 'call2cart-history-v1';

function historyFile() {
  return new File(Paths.document, storageKey + '.json');
}

const validTime = (ms: unknown) => typeof ms === 'number' && Number.isFinite(ms) && ms >= 0;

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
        item && typeof item.name === 'string' && typeof item.url === 'string' &&
        /^https:\/\/www\.continente\.pt\/produto\//.test(item.url)) ||
      !Array.isArray(session.cart) || !session.cart.every((item) =>
        item && typeof item.name === 'string' && Number.isInteger(item.quantity) && item.quantity > 0) ||
      !isActivityList(session.operations)) return;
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
  const data = JSON.stringify(sessions);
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

export function elapsedTime(ms: number) {
  const seconds = Math.floor(ms / 1000);
  return [Math.floor(seconds / 60), seconds % 60].map((value) => String(value).padStart(2, '0')).join(':');
}
