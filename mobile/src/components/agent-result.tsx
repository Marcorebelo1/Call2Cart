import { StyleSheet, useColorScheme } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';

export function AgentResult() {
  const { query } = useAgentSession();
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  if (query.status !== 'completed' && query.status !== 'error' && query.status !== 'cancelled') return null;
  return <FrostedSurface style={styles.card}>
    <ThemedText accessibilityRole="header" accessibilityLiveRegion="polite" style={{ color: colors.text }}>
      {query.status === 'completed' ? 'Concluído' : query.status === 'cancelled' ? 'Cancelado' : 'Erro'}
    </ThemedText>
    <ThemedText selectable style={{ color: colors.secondary }}>Pedido: {query.request}</ThemedText>
    <ThemedText selectable style={{ color: colors.text }}>
      {query.status === 'completed' ? query.answer : query.message}
    </ThemedText>
    {query.runId && (
      <ThemedText selectable style={{ color: colors.secondary }}>No PC: backend/tests/artifacts/{query.runId}/agent.md</ThemedText>
    )}
  </FrostedSurface>;
}

const styles = StyleSheet.create({ card: { padding: 20, gap: 14 } });
