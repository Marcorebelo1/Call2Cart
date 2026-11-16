import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioRecorder, useAudioRecorderState } from 'expo-audio';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Platform } from 'react-native';

import { AgentApiError, backendAddress, checkBackend } from '@/services/agent-api';
import { deleteRecording, transcribeAudio } from '@/services/speech-api';

type Phase = 'idle' | 'preparing' | 'recording' | 'transcribing' | 'cancelling' | 'review' | 'error';

class VoiceStageTimeout extends AgentApiError {}

async function voiceDeadline<T>(action: () => Promise<T>, stage: string, milliseconds = 8000): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      Promise.resolve().then(action),
      new Promise<never>((_resolve, reject) => {
        timer = setTimeout(() => reject(new VoiceStageTimeout(`${stage}: o iPhone não respondeu. Recarrega a app no Expo Go antes de voltar a gravar.`)), milliseconds);
      }),
    ]);
  } finally { clearTimeout(timer); }
}

export function useVoiceInput(address: string, token: string, onText: (text: string) => void, stopSpeech: () => Promise<void>, maxRequestLength = 2000) {
  // Preset usado na cópia funcional; a conversão para 16 kHz é feita no PC.
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const recorderState = useAudioRecorderState(recorder, 250);
  const [phase, setPhase] = useState<Phase>('idle');
  const [message, setMessage] = useState('');
  const [needsReload, setNeedsReload] = useState(false);
  const blocked = useRef(false);
  const state = useRef<Phase>('idle');
  const mounted = useRef(true);
  const generation = useRef(0);
  const upload = useRef<AbortController | null>(null);
  const limitTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const finishRef = useRef<() => Promise<void>>(async () => {});

  const update = useCallback((next: Phase, detail = '') => {
    state.current = next;
    if (mounted.current) { setPhase(next); setMessage(detail); }
  }, []);

  const cleanup = useCallback(async () => {
    clearTimeout(limitTimer.current);
    try { if (recorder.isRecording) await voiceDeadline(() => recorder.stop(), 'A parar a gravação'); }
    finally {
      await voiceDeadline(() => setAudioModeAsync({ allowsRecording: false }), 'A libertar o microfone');
      deleteRecording(recorder.uri);
    }
  }, [recorder]);

  const start = useCallback(async () => {
    if (blocked.current || ['preparing', 'recording', 'transcribing', 'cancelling'].includes(state.current)) return;
    const current = ++generation.current;
    update('preparing');
    let failure = '';
    let stage = 'A verificar a ligação ao PC';
    const step = async <T,>(label: string, action: () => Promise<T>, milliseconds = 8000) => {
      stage = label;
      update('preparing', label);
      // Deixa o ecrã apresentar a etapa antes de chamar o código nativo.
      await new Promise<void>(resolve => setTimeout(resolve, 0));
      if (generation.current !== current) throw new AgentApiError('Preparação cancelada.');
      return voiceDeadline(action, label, milliseconds);
    };
    try {
      if (Platform.OS === 'web') throw new AgentApiError('Este incremento de gravação destina-se ao Expo Go no iPhone. Usa o campo de texto na web.');
      if (!token.trim()) throw new AgentApiError('Introduz o token do backend antes de gravar.');
      await step('A verificar a ligação ao PC', () => checkBackend(backendAddress(address)), 6000);
      if (generation.current !== current) return;
      await step('A parar a leitura da resposta', stopSpeech);
      const permission = await step('A verificar a permissão do microfone', () => AudioModule.requestRecordingPermissionsAsync(), 45000);
      if (generation.current !== current) return;
      if (!permission.granted) throw new AgentApiError('Microfone sem permissão. Ativa o acesso ao microfone para o Expo Go nas Definições do iPhone, ou escreve o pedido.');
      if (AppState.currentState !== 'active') throw new AgentApiError('Volta à app e toca em Falar para gravar.');
      // No iOS, allowsRecording exige playsInSilentMode para a sessão playAndRecord.
      await step('A ativar o áudio para gravação', () => setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true, shouldPlayInBackground: false, allowsBackgroundRecording: false }));
      await step('A preparar o gravador do iPhone', () => recorder.prepareToRecordAsync());
      if (generation.current !== current) return;
      await step('A iniciar a gravação', async () => { recorder.record({ forDuration: 30 }); });
      if (generation.current !== current) return;
      update('recording');
      // O limite nativo protege a gravação; o timer inicia a transcrição no fim.
      limitTimer.current = setTimeout(() => { void finishRef.current(); }, 30_000);
    } catch (error) {
      const nativeDetail = typeof error === 'object' && error !== null && 'message' in error && typeof error.message === 'string'
        ? error.message.replace(/\s+/g, ' ').slice(0, 350) : 'o sistema não devolveu detalhes do erro';
      failure = error instanceof AgentApiError ? error.message : `${stage}: ${nativeDetail}. Podes continuar a escrever o pedido.`;
      if (error instanceof VoiceStageTimeout) {
        blocked.current = true;
        if (mounted.current) setNeedsReload(true);
      }
    } finally {
      if (state.current !== 'recording') {
        try { await cleanup(); } catch {
          failure += ' Não foi possível libertar o microfone. Recarrega a app antes de gravar novamente.';
          blocked.current = true;
          if (mounted.current) setNeedsReload(true);
        }
        if (generation.current === current) update('error', failure);
        else if (state.current === 'cancelling') update('idle');
      }
    }
  }, [address, token, stopSpeech, recorder, cleanup, update]);

  const finish = useCallback(async () => {
    if (state.current !== 'recording') return;
    const current = generation.current;
    clearTimeout(limitTimer.current);
    update('transcribing');
    const controller = new AbortController();
    upload.current = controller;
    const timeout = setTimeout(() => controller.abort(), 140_000);
    let transcript: string | undefined;
    let failure = '';
    try {
      if (recorder.isRecording) await recorder.stop();
      await setAudioModeAsync({ allowsRecording: false });
      if (generation.current !== current) return;
      if (!recorder.uri) throw new AgentApiError('Não foi obtida uma gravação. Tenta novamente.');
      transcript = await transcribeAudio(address, token, recorder.uri, controller.signal);
    } catch (error) {
      failure = error instanceof AgentApiError ? error.message : 'Não foi possível transcrever. O pedido anterior foi mantido.';
    } finally {
      clearTimeout(timeout);
      upload.current = null;
      try { await cleanup(); } catch { failure = 'Não foi possível apagar a gravação temporária. Reinicia a app antes de gravar novamente.'; }
      if (generation.current === current && mounted.current) {
        if (transcript && !failure) {
          // Só altera o rascunho. Nunca invoca send() ou o agente.
          onText(transcript);
          update('review', transcript.length > maxRequestLength ? `A transcrição excede ${maxRequestLength} caracteres. Encurta o pedido antes de enviar.` : 'Revê a transcrição abaixo e toca em Enviar pedido quando estiver correta.');
        } else update('error', failure);
      } else if (['cancelling'].includes(state.current)) update('idle', 'Gravação ou transcrição cancelada. O pedido anterior foi mantido.');
    }
  }, [address, token, recorder, onText, cleanup, update, maxRequestLength]);

  useEffect(() => { finishRef.current = finish; }, [finish]);

  const cancel = useCallback(async () => {
    const previous = state.current;
    if (!['preparing', 'recording', 'transcribing'].includes(previous)) return;
    generation.current += 1;
    update('cancelling');
    clearTimeout(limitTimer.current);
    upload.current?.abort();
    // As operações pendentes fazem a limpeza no seu finally, sem reutilizar o recorder.
    if (previous === 'recording') {
      try { await cleanup(); update('idle', 'Gravação cancelada. O pedido anterior foi mantido.'); }
      catch { update('error', 'Não foi possível terminar a gravação. Reinicia a app.'); }
    }
  }, [cleanup, update]);

  useEffect(() => {
    mounted.current = true;
    const subscription = AppState.addEventListener('change', next => {
      // O diálogo de permissões pode tornar a app inactive durante a preparação.
      if (next === 'background' || (next === 'inactive' && state.current !== 'preparing')) void cancel();
    });
    return () => {
      mounted.current = false;
      generation.current += 1;
      clearTimeout(limitTimer.current);
      upload.current?.abort();
      subscription.remove();
      void cleanup().catch(() => {});
    };
  }, [cancel, cleanup]);

  return { phase, message, start, finish, cancel, needsReload, seconds: Math.min(30, Math.floor(recorderState.durationMillis / 1000)),
    busy: ['preparing', 'recording', 'transcribing', 'cancelling'].includes(phase) };
}
