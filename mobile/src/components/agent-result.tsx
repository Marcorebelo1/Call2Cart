import { StyleSheet, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';

export function AgentResult() {
  const { query } = useAgentSession();
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  if (query.status !== 'completed' && query.status !== 'error') return null;
  return <FrostedSurface style={styles.card}>
    <ThemedText accessibilityRole="header" accessibilityLiveRegion="polite" style={{ color: colors.text }}>
      {query.status === 'completed' ? 'Concluído' : 'Erro'}
    </ThemedText>
    <ThemedText selectable style={{ color: colors.secondary }}>Pedido: {query.request}</ThemedText>
    <ThemedText selectable style={{ color: colors.text }}>
      {query.status === 'completed' ? query.answer : query.message}
    </ThemedText>
    {query.runId && <View style={styles.identifier}>
      <ThemedText selectable style={{ color: colors.text }}>run_id: {query.runId}</ThemedText>
      <ThemedText selectable style={{ color: colors.secondary }}>No PC: backend/tests/artifacts/{query.runId}/agent.md</ThemedText>
    </View>}
    <ThemedText style={{ color: colors.secondary }}>Resultado guardado apenas enquanto a app estiver aberta.</ThemedText>
  </FrostedSurface>;
}

const styles = StyleSheet.create({ card: { padding: 20, gap: 14 }, identifier: { gap: 8 } });
