import { setAudioModeAsync, setIsAudioActiveAsync } from 'expo-audio';
import * as Speech from 'expo-speech';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Platform } from 'react-native';

import { speechText } from '@/services/speech-text';


//Função que faz a troca entre auricular e altifalante
function routeSpeech(speaker: boolean) {
  return setAudioModeAsync({
    allowsRecording: Platform.OS === 'ios',
    playsInSilentMode: true,
    shouldRouteThroughEarpiece: !speaker,
  });
}

export function useAgentSpeech() {
  const [muted, setMuted] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState<string>();
  const mutedRef = useRef(false);
  const [speaker, setSpeaker] = useState(false);
  const speakerRef = useRef(false);
  const routed = useRef(false);
  // Ignora callbacks de leituras anteriores após parar, silenciar ou trocar de pedido.
  const generation = useRef(0);

  const releaseRoute = useCallback(async () => {
    if (!routed.current) return;
    routed.current = false;
    await setAudioModeAsync({ allowsRecording: false, shouldRouteThroughEarpiece: false });
  }, []);

  const stop = useCallback(() => {
    const current = ++generation.current;
    setSpeaking(false);
    return Speech.stop().then(() => {
      if (generation.current === current) return releaseRoute();
    }).catch(() => {
      if (generation.current === current) setError('Não foi possível parar a leitura.');
    });
  }, [releaseRoute]);

  const toggleSpeaker = useCallback(async () => {
    const next = !speakerRef.current;
    speakerRef.current = next;
    setSpeaker(next);
    if (!routed.current) return;
    try {
      await routeSpeech(next);
    } catch {
      if (speakerRef.current !== next || !routed.current) return;
      speakerRef.current = !next;
      setSpeaker(!next);
      setError('Não foi possível alterar a saída de áudio.');
    }
  }, []);

  const read = useCallback(async (value: string, { manual = false } = {}) => {
    const current = ++generation.current;
    setSpeaking(false);
    setError(undefined);
    try {
      // speak() acrescenta à fila; stop() evita sobrepor respostas e repetições.
      await Speech.stop();
      if (generation.current !== current || (!manual && mutedRef.current) || AppState.currentState !== 'active') return;
      const text = speechText(value);
      if (!text) return;
      if (text.length > Speech.maxSpeechInputLength) {
        setError('A resposta é demasiado longa para a leitura neste dispositivo. Consulta o texto.');
        return;
      }
      const useCallRoute = !manual && Platform.OS !== 'web';
      if (useCallRoute) {
        routed.current = true;
        await routeSpeech(speakerRef.current);
        if (generation.current !== current) return;
        if (Platform.OS === 'ios') await setIsAudioActiveAsync(true);
      } else {
        await releaseRoute();
      }
      if (generation.current !== current) return;
      setSpeaking(true);
      const finish = () => {
        if (generation.current === current) {
          setSpeaking(false);
          void releaseRoute().catch(() => {});
        }
      };
      Speech.speak(text, {
        language: 'pt-PT',
        rate: 1,
        useApplicationAudioSession: useCallRoute,
        onDone: finish,
        onStopped: finish,
        onError: () => {
          if (generation.current !== current) return;
          finish();
          setError('Não foi possível ler a resposta. Podes tentar novamente ou consultar o texto.');
        },
      });
    } catch {
      if (generation.current !== current) return;
      void releaseRoute().catch(() => {});
      setSpeaking(false);
      setError('Não foi possível iniciar a leitura. Podes consultar a resposta em texto.');
    }
  }, [releaseRoute]);

  const toggleMuted = useCallback(() => {
    mutedRef.current = !mutedRef.current;
    setMuted(mutedRef.current);
    if (mutedRef.current) stop();
    // Voltar a ativar o som não reinicia uma resposta que o utilizador interrompeu.
  }, [stop]);

  const resetCallAudio = useCallback(() => {
    void stop();
    setError(undefined);
    mutedRef.current = false;
    setMuted(false);
    speakerRef.current = false;
    setSpeaker(false);
  }, [stop]);

  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => {
      if (state !== 'active') stop();
    });
    return () => {
      subscription.remove();
      generation.current += 1;
      void Speech.stop().catch(() => {});
      void releaseRoute().catch(() => {});
    };
  }, [releaseRoute, stop]);

  return { muted, speaking, error, stop, toggleMuted, read, speaker, toggleSpeaker, resetCallAudio };
}
