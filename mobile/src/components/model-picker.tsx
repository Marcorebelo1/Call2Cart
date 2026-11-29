import { useEffect } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';
import { modelGroups } from '@/services/model-choice';

export function ModelPicker({ editable }: { editable: boolean }) {
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const { address, token, models, savedModel, selectedModel, chooseModel, refreshModels } = useAgentSession();

  useEffect(() => {
    // Wait for typing to settle before asking the PC.
    const controller = new AbortController();
    const timer = setTimeout(() => { void refreshModels(controller.signal); }, 400);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [address, token, refreshModels]);

  if (!models.list) {
    return <View style={styles.status}>
      {models.loading && <ActivityIndicator color={colors.secondary} />}
      <ThemedText style={[styles.note, { color: colors.secondary }]}>
        {models.error || (token.trim() ? 'A obter os modelos do PC…' : 'Introduz o endereço e o token do PC para escolher o modelo.')}
      </ThemedText>
    </View>;
  }

  return <View style={styles.groups}>
    {savedModel !== null && !selectedModel && <ThemedText style={[styles.note, { color: colors.text }]}>
      O modelo guardado ({savedModel}) já não está disponível no PC. Escolhe outro.
    </ThemedText>}
    {modelGroups.map(group => {
      const entries = models.list!.filter(model => model.kind === group.kind);
      if (!entries.length) return null;
      return <View key={group.kind} style={styles.group}>
        <ThemedText style={[styles.note, { color: colors.secondary }]}>{group.title}</ThemedText>
        {entries.map(model => {
          const selected = selectedModel?.id === model.id;
          return <Pressable key={model.id} accessibilityRole="radio" accessibilityLabel={`${group.title}: ${model.label}`}
            accessibilityState={{ selected, disabled: !editable }} disabled={!editable}
            onPress={() => chooseModel(model.id)}
            style={[styles.option, { backgroundColor: colors.opaqueSurface, borderColor: selected ? colors.focus : colors.edge }]}>
            <ThemedText style={{ color: colors.text }}>{model.label}</ThemedText>
            {selected && <ThemedText style={{ color: colors.focus }}>✓</ThemedText>}
          </Pressable>;
        })}
      </View>;
    })}
    {models.error ? <ThemedText style={[styles.note, { color: colors.secondary }]}>{models.error}</ThemedText> : null}
  </View>;
}

const styles = StyleSheet.create({
  groups: { gap: 12 },
  group: { gap: 8 },
  status: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  option: {
    borderWidth: 1, borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, minHeight: 48,
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
  },
  note: { fontSize: 12, lineHeight: 18 },
});
