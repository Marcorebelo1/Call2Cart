import * as Speech from 'expo-speech';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';

import { speechText } from '@/services/speech-text';

export function useAgentSpeech() {
  const [muted, setMuted] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState<string>();
  const mutedRef = useRef(false);
  // Ignora callbacks de leituras anteriores após parar, silenciar ou trocar de pedido.
  const generation = useRef(0);

  const stop = useCallback(() => {
    const current = ++generation.current;
    setSpeaking(false);
    return Speech.stop().catch(() => {
      if (generation.current === current) setError('Não foi possível parar a leitura.');
    });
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
      setSpeaking(true);
      const finish = () => {
        if (generation.current === current) setSpeaking(false);
      };
      Speech.speak(text, {
        language: 'pt-PT',
        rate: 1,
        onDone: finish,
        onStopped: finish,
        onError: () => {
          if (generation.current !== current) return;
          setSpeaking(false);
          setError('Não foi possível ler a resposta. Podes tentar novamente ou consultar o texto.');
        },
      });
    } catch {
      if (generation.current !== current) return;
      setSpeaking(false);
      setError('Não foi possível iniciar a leitura. Podes consultar a resposta em texto.');
    }
  }, []);

  const toggleMuted = useCallback(() => {
    mutedRef.current = !mutedRef.current;
    setMuted(mutedRef.current);
    if (mutedRef.current) stop();
    // Voltar a ativar o som não reinicia uma resposta que o utilizador interrompeu.
  }, [stop]);

  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => {
      if (state !== 'active') stop();
    });
    return () => {
      subscription.remove();
      generation.current += 1;
      void Speech.stop().catch(() => {});
    };
  }, [stop]);

  return { muted, speaking, error, stop, toggleMuted, read };
}
