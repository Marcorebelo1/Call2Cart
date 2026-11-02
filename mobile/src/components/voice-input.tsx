import { Pressable, StyleSheet, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { HomeColors } from '@/constants/home-theme';
import type { useVoiceInput } from '@/hooks/use-voice-input';

export function VoiceInput({ voice, disabled }: { voice: ReturnType<typeof useVoiceInput>; disabled: boolean }) {
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const recording = voice.phase === 'recording';
  const canStart = !disabled && !voice.busy && !voice.needsReload;
  const labels = { idle: 'Pede por voz', preparing: 'A preparar o microfone…', recording: `A gravar · ${voice.seconds}/30 s`,
    transcribing: 'A transcrever no PC…', cancelling: 'A cancelar…', review: 'Revê a transcrição', error: 'Entrada por voz indisponível' };
  return <View style={styles.container}>
    <ThemedText accessibilityLiveRegion="polite" style={{ color: colors.text }}>{labels[voice.phase]}</ThemedText>
    <View style={styles.buttons}>
      <Pressable accessibilityRole="button" accessibilityLabel={recording ? 'Parar e transcrever' : 'Falar'}
        accessibilityState={{ disabled: !recording && !canStart }} disabled={!recording && !canStart}
        onPress={() => { void (recording ? voice.finish() : voice.start()); }}
        style={({ pressed }) => [styles.button, { backgroundColor: colors.iconSurface, borderColor: colors.edge },
          !recording && !canStart && styles.disabled, pressed && styles.pressed]}>
        <ThemedText style={{ color: colors.text }}>{recording ? 'Parar e transcrever' : 'Falar'}</ThemedText>
      </Pressable>
      {voice.busy && <Pressable accessibilityRole="button" accessibilityLabel="Cancelar gravação ou transcrição"
        onPress={() => { void voice.cancel(); }} disabled={voice.phase === 'cancelling'}
        style={({ pressed }) => [styles.button, { borderColor: colors.edge }, pressed && styles.pressed]}>
        <ThemedText style={{ color: colors.text }}>Cancelar</ThemedText>
      </Pressable>}
    </View>
    <ThemedText style={[styles.hint, { color: colors.secondary }]}>O áudio é enviado ao PC para transcrever. O pedido só segue para o agente quando tocares em Enviar pedido.</ThemedText>
    {!!voice.message && <ThemedText accessibilityLiveRegion="polite" style={{ color: colors.text }}>{voice.message}</ThemedText>}
  </View>;
}

const styles = StyleSheet.create({
  container: { gap: 10 }, buttons: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  button: { minHeight: 44, padding: 12, borderRadius: 14, borderWidth: 1, justifyContent: 'center' },
  disabled: { opacity: 0.45 }, pressed: { opacity: 0.7 }, hint: { fontSize: 12, lineHeight: 18 },
});
