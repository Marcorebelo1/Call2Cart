import { createContext, type PropsWithChildren, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { AppState, Platform } from 'react-native';

import { AgentApiError, listModels, type AgentModel } from '@/services/agent-api';
import { CodexSession, type QueryState } from '@/services/codex-session';
import { effectiveModel, loadModelChoice, saveModelChoice } from '@/services/model-choice';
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
  // Only the public address may be bundled; the token stays in memory.
  const [address, setAddress] = useState(stored.active?.address ?? process.env.EXPO_PUBLIC_CALL2CART_BACKEND_URL ?? '');
  const [token, setToken] = useState('');
  const [text, setText] = useState(stored.active?.request ?? initialRequest);
  const [history, setHistory] = useState({ sessions: stored.sessions, error: stored.error });
  const sessions = useRef(stored.sessions);
  const mounted = useRef(true);
  const foreground = useRef(AppState.currentState === 'active');
  const speech = useAgentSpeech();
  const speechRef = useRef(speech);
  const lastRead = useRef<string | null>(null);
  useEffect(() => { speechRef.current = speech; }, [speech]);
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

  const [savedModel, setSavedModel] = useState<string | null>(() => {
    try { return loadModelChoice(); } catch { return null; }
  });
  const [models, setModels] = useState<{ list: AgentModel[] | null; error: string; loading: boolean }>(
    { list: null, error: '', loading: false });

  const refreshModels = useCallback(async (signal?: AbortSignal) => {
    if (!address.trim() || !token.trim()) return;
    setModels(previous => ({ ...previous, loading: true, error: '' }));
    try {
      const list = await listModels(address, token, signal);
      if (mounted.current && !signal?.aborted) setModels({ list, error: '', loading: false });
    } catch (error) {
      if (!mounted.current || signal?.aborted) return;
      const message = error instanceof AgentApiError ? error.message : 'Não foi possível obter os modelos do backend.';
      setModels(previous => ({ ...previous, error: message, loading: false }));
    }
  }, [address, token]);

  const chooseModel = useCallback((id: string) => {
    setSavedModel(id);
    saveModelChoice(id).catch(() => {
      if (mounted.current) setModels(previous => ({ ...previous, error: 'Não foi possível guardar a escolha do modelo neste dispositivo.' }));
    });
  }, []);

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
  }, [controller]);

  const processing = query.status === 'processing';
  const resetCall = useCallback(() => {
    if (controller.active) return;
    controller.reset();
    setText(initialRequest);
    speechRef.current.resetCallAudio();
  }, [controller]);

  async function send() {
    if (processing || controller.active) return;
    void speech.stop();
    // A saved model the backend no longer offers is sent as is: the backend refuses it with a clear message.
    await controller.start(address, token, text, savedModel ?? models.list?.[0]?.id);
  }

  const selectedModel = effectiveModel(models.list, savedModel);

  return { address, setAddress, token, setToken, text, setText, query, send, speech, history,
    models, savedModel, selectedModel, chooseModel, refreshModels,
    cancel: () => controller.cancel(), canCancel: processing,
    cancelling: query.status === 'processing' && query.cancelBusy, resetCall,
    decide: (id: string, approved: boolean) => controller.decide(id, approved),
    refresh: () => controller.refresh(),
    maxRequestLength: 2000 };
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
