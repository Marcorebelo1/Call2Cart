import { Pressable, StyleSheet, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';

export function SpeechControls({ disabled = false }: { disabled?: boolean }) {
  const { speech, query } = useAgentSession();
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const buttons = [
    { label: speech.muted ? 'Ativar som' : 'Silenciar', action: speech.toggleMuted, disabled: false },
    { label: 'Parar leitura', action: speech.stop, disabled: !speech.speaking },
    { label: 'Ouvir resposta', action: () => { if (query.status === 'completed') void speech.read(query.answer); }, disabled: disabled || speech.muted || query.status !== 'completed' || speech.speaking },
  ];
  return <View style={styles.container}>
    <ThemedText accessibilityLiveRegion="polite" style={{ color: colors.secondary }}>
      {speech.muted ? 'Leitura automática silenciada' : speech.speaking ? 'A ler a resposta…' : 'Leitura automática ativa'}
    </ThemedText>
    <View style={styles.buttons}>
      {buttons.map(button => <Pressable key={button.label} accessibilityRole="button"
        accessibilityLabel={button.label} accessibilityState={{ disabled: button.disabled }}
        disabled={button.disabled} onPress={button.action}
        style={({ pressed }) => [styles.button, { backgroundColor: colors.iconSurface, borderColor: colors.edge },
          button.disabled && styles.disabled, pressed && styles.pressed]}>
        <ThemedText style={{ color: colors.text }}>{button.label}</ThemedText>
      </Pressable>)}
    </View>
    {speech.error && <ThemedText accessibilityLiveRegion="polite" style={{ color: colors.text }}>{speech.error}</ThemedText>}
    <ThemedText style={[styles.hint, { color: colors.secondary }]}>No iPhone, desativa o modo silencioso e confirma o volume.</ThemedText>
  </View>;
}

const styles = StyleSheet.create({
  container: { gap: 10 },
  buttons: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  button: { minHeight: 44, paddingHorizontal: 14, paddingVertical: 10, borderRadius: 14, borderWidth: 1, justifyContent: 'center' },
  disabled: { opacity: 0.45 },
  pressed: { opacity: 0.7 },
  hint: { fontSize: 12, lineHeight: 18 },
});
