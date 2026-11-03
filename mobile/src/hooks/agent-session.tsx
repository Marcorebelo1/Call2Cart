import { createContext, type PropsWithChildren, useContext, useRef, useState } from 'react';

import { AgentApiError, queryAgent } from '@/services/agent-api';
import { useAgentSpeech } from '@/hooks/use-agent-speech';
import { loadHistory, saveHistory, type SessionSummary } from '@/services/session-history';

type QueryState =
  | { status: 'idle' }
  | { status: 'processing'; request: string }
  | { status: 'completed'; request: string; answer: string; runId: string }
  | { status: 'error'; request: string; message: string; runId?: string };

function useSessionState() {
  // Memória da app apenas: não persiste o token nem o inclui nos artefactos.
  const [address, setAddress] = useState('http://192.168.68.104:8000');
  // Valor demonstrativo pedido para testes locais.
  const [token, setToken] = useState('123');
  const [text, setText] = useState('Procura leite meio-gordo no Continente e mostra duas opções com preço.');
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

  async function remember(session?: SessionSummary) {
    if (!session) return;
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
    setQuery({ status: 'processing', request });
    try {
      const answer = await queryAgent(address, token, request);
      await remember(answer.session);
      setQuery({ status: 'completed', request, answer: answer.answer, runId: answer.run_id });
      // A conclusão HTTP inicia a voz uma vez; navegar para o Resumo não a repete.
      void speech.read(answer.answer);
    } catch (error) {
      if (error instanceof AgentApiError) await remember(error.session);
      setQuery({ status: 'error', request,
        message: error instanceof AgentApiError ? error.message : 'Não foi possível concluir o pedido.',
        runId: error instanceof AgentApiError ? error.runId : undefined });
    } finally {
      pending.current = false;
    }
  }

  return { address, setAddress, token, setToken, text, setText, query, send, speech, history };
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
