import type { ReactNode } from 'react';
import { StyleSheet, useColorScheme, View } from 'react-native';

import { ExternalLink } from '@/components/external-link';
import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import type { DemoSession } from '@/constants/demo-sessions';
import { cartChangeText, elapsedTime, modelName, sessionDate, sessionStatus, sessionTime, type SessionSummary } from '@/services/session-history';

export function SessionDetails({ session, requestActions }: {
  session: SessionSummary | DemoSession;
  requestActions?: ReactNode;
}) {
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  const demo = 'title' in session;
  const date = demo ? session.date : session.started_at;
  const duration = demo ? session.duration : elapsedTime(session.duration_ms);
  const status = demo ? session.status : sessionStatus(session);
  const changes = 'cart_changes' in session ? session.cart_changes ?? [] : [];

  return (
    <>
      <View style={styles.section}>
        {demo && <ThemedText style={[styles.meta, secondary]}>Demonstração · dados fictícios</ThemedText>}
        <ThemedText accessibilityRole="header" style={[styles.title, text]}>{demo ? session.title : 'Detalhes do pedido'}</ThemedText>
        <ThemedText style={[styles.meta, secondary]}>{sessionDate(date)} · {sessionTime(date)}</ThemedText>
        <ThemedText style={[styles.body, text]}>{status} · {duration}</ThemedText>
        {!demo && session.model && <ThemedText style={[styles.meta, secondary]}>Modelo: {modelName(session.model)}</ThemedText>}
      </View>

      <View style={styles.section}>
        <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>O teu pedido</ThemedText>
        <FrostedSurface style={styles.card}>
          <ThemedText style={[styles.body, text]}>“{session.request}”</ThemedText>
          <ThemedText selectable style={[styles.body, secondary]}>{demo ? session.note : session.description}</ThemedText>
          {requestActions}
        </FrostedSurface>
      </View>

      <View style={styles.section}>
        <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>Produtos encontrados</ThemedText>
        {session.products.length ? <FrostedSurface style={styles.card}>
          {session.products.map((product) => typeof product === 'string'
            ? <ThemedText key={product} style={[styles.body, text]}>{product}</ThemedText>
            : <ExternalLink key={product.url} href={product.url as `https://${string}` | `http://${string}`} style={[styles.body, { color: colors.focus }]}>
              {product.name} ↗
            </ExternalLink>)}
        </FrostedSurface> : <ThemedText style={[styles.body, secondary]}>Sem lista estruturada de produtos. Consulta o resultado do pedido acima.</ThemedText>}
      </View>

      <View style={styles.section}>
        <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>Alterações no carrinho</ThemedText>
        {changes.length ? <FrostedSurface style={styles.card}>
          {changes.map(change => <View key={change.approval_id} style={styles.change}>
            <ThemedText style={[styles.body, text]}>{cartChangeText(change)}</ThemedText>
            {change.url && <ExternalLink href={change.url as `https://${string}` | `http://${string}`} style={[styles.body, { color: colors.focus }]}>
              Ver produto no website ↗
            </ExternalLink>}
          </View>)}
        </FrostedSurface> : session.cart.length ? <FrostedSurface style={styles.card}>
          {session.cart.map((item) => <ThemedText key={item.name} style={[styles.body, text]}>{item.name} · {item.quantity} un.</ThemedText>)}
        </FrostedSurface> : <ThemedText style={[styles.body, secondary]}>Sem alterações confirmadas registadas nesta sessão. Consulta o resultado do pedido acima.</ThemedText>}
      </View>

      <View style={styles.section}>
        <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>Atividade do agente</ThemedText>
        {!session.operations.length && <ThemedText style={[styles.body, secondary]}>Ainda não tinha sido registada atividade.</ThemedText>}
        {session.operations.map((operation, index) => (
          <View key={index} style={styles.operation}>
            <ThemedText style={[styles.meta, secondary, styles.time]}>{'time' in operation ? operation.time : elapsedTime(operation.elapsed_ms)}</ThemedText>
            <ThemedText style={[styles.body, text, styles.description]}>{operation.description}</ThemedText>
          </View>
        ))}
      </View>
    </>
  );
}

const styles = StyleSheet.create({
  title: { fontSize: 32, lineHeight: 39, fontWeight: '400', letterSpacing: -0.8 },
  body: { fontSize: 15, lineHeight: 23 },
  meta: { fontSize: 12, lineHeight: 19 },
  section: { gap: 12 },
  sectionTitle: { fontSize: 17, lineHeight: 24, fontWeight: '500' },
  card: { padding: 20, gap: 14 },
  operation: { flexDirection: 'row', alignItems: 'flex-start', gap: 12 },
  time: { minWidth: 42 },
  description: { flex: 1 },
  change: { gap: 6 },
});
