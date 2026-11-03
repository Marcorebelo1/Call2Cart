import { SymbolView } from 'expo-symbols';
import { Pressable, StyleSheet, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { HomeColors } from '@/constants/home-theme';
import type { useVoiceInput } from '@/hooks/use-voice-input';

export function VoiceInput({ voice, disabled, onMutedPress }: {
  voice: ReturnType<typeof useVoiceInput>;
  disabled: boolean;
  onMutedPress?: () => void;
}) {
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const recording = voice.phase === 'recording';
  const canStart = !disabled && !voice.busy && !voice.needsReload;
  const canPress = onMutedPress ? !voice.busy : recording || canStart;
  const labels = { idle: '', preparing: 'A preparar o microfone…', recording: `A gravar · ${voice.seconds}/30 s`,
    transcribing: 'A transcrever no PC…', cancelling: 'A cancelar…', review: 'Revê a transcrição', error: 'Entrada por voz indisponível' };
  return <View style={styles.container}>
    {voice.phase !== 'idle' && <ThemedText accessibilityLiveRegion="polite" style={[styles.hint, { color: colors.secondary }]}>{labels[voice.phase]}</ThemedText>}
    <View style={styles.buttons}>
      <Pressable accessibilityRole="button" accessibilityLabel={recording ? 'Parar e transcrever' : 'Falar'}
        accessibilityHint={recording ? 'Envia a gravação para transcrição no PC.' : undefined}
        accessibilityState={{ disabled: !canPress }} disabled={!canPress}
        onPress={onMutedPress ?? (() => { void (recording ? voice.finish() : voice.start()); })}
        style={({ pressed }) => [styles.button, { backgroundColor: colors.iconSurface },
          !canPress && styles.disabled, pressed && styles.pressed]}>
        <SymbolView
          name={recording
            ? { ios: 'stop.fill', android: 'stop', web: 'stop' }
            : { ios: 'mic.fill', android: 'mic', web: 'mic' }}
          size={16}
          tintColor={colors.text}
        />
        <ThemedText style={[styles.label, { color: colors.text }]}>{recording ? 'Parar e transcrever' : 'Falar'}</ThemedText>
      </Pressable>
      {voice.busy && <Pressable accessibilityRole="button" accessibilityLabel="Cancelar gravação ou transcrição"
        onPress={() => { void voice.cancel(); }} disabled={voice.phase === 'cancelling'}
        style={({ pressed }) => [styles.button, pressed && styles.pressed]}>
        <ThemedText style={{ color: colors.text }}>Cancelar</ThemedText>
      </Pressable>}
    </View>
    {!!voice.message && <ThemedText accessibilityLiveRegion="polite" style={{ color: colors.text }}>{voice.message}</ThemedText>}
  </View>;
}

const styles = StyleSheet.create({
  container: { gap: 10 }, buttons: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  button: { minHeight: 44, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 22, flexDirection: 'row', alignItems: 'center', gap: 7, justifyContent: 'center' },
  label: { fontSize: 14, lineHeight: 20 },
  disabled: { opacity: 0.45 }, pressed: { opacity: 0.7 }, hint: { fontSize: 12, lineHeight: 18 },
});
