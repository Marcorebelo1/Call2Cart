import { createContext, type PropsWithChildren, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { AppState, Platform } from 'react-native';

import { AgentApiError, followAgent } from '@/services/agent-api';
import { CodexSession, type QueryState } from '@/services/codex-session';
import { useAgentSpeech } from '@/hooks/use-agent-speech';
import { loadActiveSession, loadHistory, saveActiveSession, saveHistory, type SessionSummary } from '@/services/session-history';

const initialRequest = 'Procura leite meio-gordo no Continente e mostra duas opções com preço.';

function useSessionState() {
  const [stored] = useState(() => {
    let error = '';
    let sessions: SessionSummary[] = [];
    let active: ReturnType<typeof loadActiveSession> = null;
    try { sessions = loadHistory(); } catch { error = 'Não foi possível ler o histórico guardado. O ficheiro existente será preservado.'; }
    const historyReadable = !error;
    try { active = loadActiveSession(); } catch { error += ' Não foi possível recuperar a sessão ativa.'; }
    return { sessions, active, error, historyReadable };
  });
  // Local development defaults; edits remain in memory and both fields stay editable.
  const [address, setAddress] = useState(stored.active?.address ?? process.env.EXPO_PUBLIC_CALL2CART_BACKEND_URL ?? '');
  const [token, setToken] = useState(process.env.EXPO_PUBLIC_CALL2CART_CLIENT_TOKEN ?? '');
  const [agent, setAgent] = useState<'codex' | 'ollama'>('codex');
  const [text, setText] = useState(stored.active?.request ?? initialRequest);
  const [history, setHistory] = useState({ sessions: stored.sessions, error: stored.error });
  const sessions = useRef(stored.sessions);
  const mounted = useRef(true);
  const foreground = useRef(AppState.currentState === 'active');
  const speech = useAgentSpeech();
  const speechRef = useRef(speech);
  const lastRead = useRef<string | null>(null);
  useEffect(() => { speechRef.current = speech; }, [speech]);
  const legacy = useRef<AbortController | null>(null);
  const legacyCancel = useRef<(() => Promise<void>) | null>(null);
  const [legacyCancelling, setLegacyCancelling] = useState(false);
  const [legacyCanCancel, setLegacyCanCancel] = useState(false);
  const [legacyCancelError, setLegacyCancelError] = useState('');
  const activeWrites = useRef<Promise<void>>(Promise.resolve());

  const remember = useCallback(async (session: SessionSummary) => {
    const next = [session, ...sessions.current.filter(item => item.id !== session.id)];
    sessions.current = next;
    let error = stored.error;
    let saved = false;
    if (stored.historyReadable) {
      try { await saveHistory(next); saved = true; }
      catch { error = 'Não foi possível guardar o histórico. O resultado continua disponível nesta app.'; }
    }
    if (mounted.current) setHistory({ sessions: next, error });
    return saved;
  }, [stored]);

  const [controller] = useState(() => new CodexSession({
    onChange: () => {}, onActive: async () => {}, onResult: async () => false,
  }, stored.active));
  const [query, setQuery] = useState<QueryState>(controller.state);

  useEffect(() => {
    controller.observe({
    onChange: state => { if (mounted.current) setQuery(state); },
    onActive: active => {
      // Serialize the atomic JSON writes (ID first, cancellation intent, then removal).
      const snapshot = active && { ...active };
      activeWrites.current = activeWrites.current.then(() => saveActiveSession(snapshot)).catch(() => {
        if (mounted.current) setHistory(previous => ({ ...previous, error: 'Não foi possível guardar o ID ativo. Mantém a app aberta para acompanhar esta sessão.' }));
      });
      return activeWrites.current;
    },
    onResult: remember,
    });
  }, [controller, remember]);

  useEffect(() => {
    if (query.status === 'completed' && foreground.current && lastRead.current !== query.sessionId) {
      lastRead.current = query.sessionId;
      void speechRef.current.read(query.answer);
    }
  }, [query]);

  useEffect(() => {
    mounted.current = true;
    const update = (state: string) => {
      foreground.current = state === 'active';
      controller.configure(token, foreground.current);
    };
    update(AppState.currentState ?? 'active');
    const subscription = AppState.addEventListener('change', update);
    return () => { subscription.remove(); };
  }, [controller, token]);

  useEffect(() => () => {
    mounted.current = false;
    controller.dispose();
    legacy.current?.abort();
  }, [controller]);

  const processing = query.status === 'processing';
  const resetCall = useCallback(() => {
    if (controller.active || legacy.current) return;
    controller.reset();
    setText(initialRequest);
    speechRef.current.resetCallAudio();
  }, [controller]);

  async function send() {
    if (processing || legacy.current || controller.active) return;
    void speech.stop();
    if (agent === 'codex') { await controller.start(address, token, text); return; }
    const request = text.trim();
    const abort = legacy.current = new AbortController();
    setQuery({ status: 'processing', request, operations: [], reconnecting: false, cancelling: false,
      cancelBusy: false, notice: '', pendingApproval: null, decisionSending: false, decisionBlocked: true });
    try {
      const { session, runId } = await followAgent(address, token, request, progress => {
        if (mounted.current) setQuery(previous => previous.status === 'processing'
          ? { ...previous, ...progress, cancelling: progress.cancelling === true }
          : previous);
      }, cancel => { legacyCancel.current = cancel; if (mounted.current) setLegacyCanCancel(true); },
      { signal: abort.signal, foreground: () => foreground.current });
      await remember(session);
      if (!mounted.current) return;
      const result = { request, sessionId: session.id, operations: session.operations, runId };
      setQuery(session.status === 'completed' ? { ...result, status: 'completed', answer: session.description }
        : { ...result, status: session.status, message: session.description });
    } catch (error) {
      if (mounted.current && !abort.signal.aborted) setQuery({ status: 'error', request,
        message: error instanceof AgentApiError ? error.message : 'Não foi possível concluir o pedido.' });
    } finally {
      legacy.current = null;
      legacyCancel.current = null;
      if (mounted.current) { setLegacyCanCancel(false); setLegacyCancelling(false); }
    }
  }

  async function cancel() {
    if (agent === 'codex') { await controller.cancel(); return; }
    if (!legacyCancel.current || legacyCancelling) return;
    setLegacyCancelling(true);
    setLegacyCancelError('');
    try { await legacyCancel.current(); }
    catch { setLegacyCancelling(false); setLegacyCancelError('Cancelamento não confirmado. Podes tentar novamente.'); }
  }

  return { address, setAddress, token, setToken, text, setText, query, send, speech, history, agent, setAgent,
    cancel, canCancel: processing && (agent === 'codex' || legacyCanCancel),
    cancelling: query.status === 'processing' ? query.cancelBusy || legacyCancelling : false,
    cancelError: legacyCancelError, resetCall,
    decide: (id: string, approved: boolean) => controller.decide(id, approved),
    refresh: () => controller.refresh(),
    maxRequestLength: agent === 'codex' ? 2000 : 500 };
}

const AgentSession = createContext<ReturnType<typeof useSessionState> | null>(null);
const hydrationSubscription = () => () => {};

function ReadyAgentSessionProvider({ children }: PropsWithChildren) {
  const session = useSessionState();
  return <AgentSession.Provider value={session}>{children}</AgentSession.Provider>;
}

export function AgentSessionProvider({ children }: PropsWithChildren) {
  // Web SSR cannot see localStorage. Mount storage-dependent screens after hydration.
  const hydrated = useSyncExternalStore(hydrationSubscription, () => true, () => false);
  return Platform.OS !== 'web' || hydrated ? <ReadyAgentSessionProvider>{children}</ReadyAgentSessionProvider> : null;
}

export function useAgentSession() {
  const session = useContext(AgentSession);
  if (!session) throw new Error('AgentSessionProvider em falta.');
  return session;
}
