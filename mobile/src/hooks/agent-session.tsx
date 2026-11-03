import { createContext, type PropsWithChildren, useCallback, useContext, useRef, useState } from 'react';

import { AgentApiError, followAgent } from '@/services/agent-api';
import { useAgentSpeech } from '@/hooks/use-agent-speech';
import { loadHistory, saveHistory, type Activity, type SessionSummary } from '@/services/session-history';

type QueryState =
  | { status: 'idle' }
  | { status: 'processing'; request: string; operations: Activity[]; reconnecting: boolean; cancelling?: boolean }
  | { status: 'completed'; request: string; answer: string; sessionId: string; operations: Activity[]; runId?: string }
  | { status: 'error' | 'cancelled'; request: string; message: string; sessionId?: string; operations?: Activity[]; runId?: string };

const initialRequest = 'Procura leite meio-gordo no Continente e mostra duas opções com preço.';

function useSessionState() {
  // Memória da app apenas: não persiste o token nem o inclui nos artefactos.
  const [address, setAddress] = useState('http://192.168.68.104:8000');
  // Valor demonstrativo pedido para testes locais.
  const [token, setToken] = useState('123');
  const [text, setText] = useState(initialRequest);
  const [query, setQuery] = useState<QueryState>({ status: 'idle' });
  const [history, setHistory] = useState(() => {
    try {
      return { sessions: loadHistory(), error: '' };
    } catch {
      return { sessions: [], error: 'Não foi possível ler o histórico guardado.' };
    }
  });
  const speech = useAgentSpeech();
  const pending = useRef(false);
  const cancelRequest = useRef<(() => Promise<void>) | null>(null);
  const [canCancel, setCanCancel] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState('');
  const { resetCallAudio } = speech;

  const resetCall = useCallback(() => {
    if (pending.current) return;
    setText(initialRequest);
    setQuery({ status: 'idle' });
    resetCallAudio();
  }, [resetCallAudio]);

  async function cancel() {
    const request = cancelRequest.current;
    if (!request || cancelling) return;
    setCancelling(true);
    setCancelError('');
    try {
      await request();
    } catch {
      if (cancelRequest.current === request) {
        setCancelling(false);
        setCancelError('Não foi possível confirmar o cancelamento. Podes tentar novamente.');
      }
    }
  }

  async function remember(session: SessionSummary) {
    const sessions = [session, ...history.sessions.filter((item) => item.id !== session.id)];
    let error = '';
    try {
      await saveHistory(sessions);
    } catch {
      error = 'Não foi possível guardar o histórico no dispositivo.';
    }
    setHistory({ sessions, error });
  }

  async function send() {
    if (pending.current) return;
    pending.current = true;
    speech.stop();
    const request = text.trim();
    setQuery({ status: 'processing', request, operations: [], reconnecting: false });
    try {
      const { session, runId } = await followAgent(address, token, request, (progress) => {
        setQuery({ status: 'processing', request, ...progress });
      }, (cancel) => {
        cancelRequest.current = cancel;
        setCanCancel(true);
      });
      await remember(session);
      const result = { request, sessionId: session.id, operations: session.operations, runId };
      if (session.status !== 'completed') {
        setQuery({ ...result, status: session.status, message: session.description });
      } else {
        setQuery({ ...result, status: 'completed', answer: session.description });
        void speech.read(session.description);
      }
    } catch (error) {
      setQuery({ status: 'error', request,
        message: error instanceof AgentApiError ? error.message : 'Não foi possível concluir o pedido.' });
    } finally {
      pending.current = false;
      cancelRequest.current = null;
      setCanCancel(false);
      setCancelling(false);
      setCancelError('');
    }
  }

  return { address, setAddress, token, setToken, text, setText, query, send, speech, history,
    cancel, canCancel, cancelling, cancelError, resetCall };
}

const AgentSession = createContext<ReturnType<typeof useSessionState> | null>(null);

export function AgentSessionProvider({ children }: PropsWithChildren) {
  const session = useSessionState();
  return <AgentSession.Provider value={session}>{children}</AgentSession.Provider>;
}

export function useAgentSession() {
  const session = useContext(AgentSession);
  if (!session) throw new Error('AgentSessionProvider em falta.');
  return session;
}
