import { SymbolView } from 'expo-symbols';
import { Pressable, StyleSheet, Switch, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';

export function SpeechControls({ disabled = false }: { disabled?: boolean }) {
  const { speech, query } = useAgentSession();
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];

  return (
    <FrostedSurface style={styles.container}>
      <View style={styles.row}>
        <SymbolView name={{ ios: 'speaker.wave.2', android: 'volume_up', web: 'volume_up' }} size={20} tintColor={colors.text} />
        <View style={styles.description}>
          <ThemedText style={[styles.title, { color: colors.text }]}>Leitura automática</ThemedText>
          <ThemedText accessibilityLiveRegion="polite" style={[styles.caption, { color: colors.secondary }]}>
            {speech.speaking ? 'A ler a resposta…' : speech.muted ? 'Desativada' : 'Ativa'}
          </ThemedText>
        </View>
        <Switch accessibilityLabel="Leitura automática" value={!speech.muted} onValueChange={speech.toggleMuted} />
      </View>
      {(speech.speaking || (query.status === 'completed' && !speech.muted && !disabled)) && (
        <Pressable
          accessibilityRole="button"
          onPress={() => {
            if (speech.speaking) speech.stop();
            else if (query.status === 'completed') void speech.read(query.answer);
          }}
          style={({ pressed }) => [styles.action, { borderColor: colors.edge }, pressed && styles.pressed]}>
          <ThemedText style={[styles.caption, { color: colors.text }]}>
            {speech.speaking ? 'Parar leitura' : 'Ouvir resposta'}
          </ThemedText>
        </Pressable>
      )}
      {speech.error && <ThemedText accessibilityLiveRegion="polite" style={[styles.caption, { color: colors.text }]}>{speech.error}</ThemedText>}
    </FrostedSurface>
  );
}

const styles = StyleSheet.create({
  container: { paddingHorizontal: 16, paddingVertical: 10 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 44 },
  description: { flex: 1, minWidth: 0 },
  title: { fontSize: 14, lineHeight: 20, fontWeight: '600' },
  caption: { fontSize: 13, lineHeight: 19 },
  action: { minHeight: 44, borderTopWidth: 1, marginTop: 6, justifyContent: 'center' },
  pressed: { opacity: 0.65 },
});
