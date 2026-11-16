import { Image } from 'expo-image';
import { router } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { Pressable, ScrollView, StyleSheet, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import { demoSessions, type DemoSession } from '@/constants/demo-sessions';
import { useAgentSession } from '@/hooks/agent-session';
import { elapsedTime, sessionDate, sessionStatus, sessionTime, type SessionSummary } from '@/services/session-history';

export default function HistoryScreen() {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  const { history } = useAgentSession();
  const groups = new Map<string, (SessionSummary | DemoSession)[]>();
  const dateOf = (session: SessionSummary | DemoSession) => 'date' in session ? session.date : session.started_at;
  const orderedSessions = [...history.sessions, ...demoSessions].sort((a, b) => Date.parse(dateOf(b)) - Date.parse(dateOf(a)));
  orderedSessions.forEach((session) => {
    const day = sessionDate(dateOf(session));
    groups.set(day, [...(groups.get(day) ?? []), session]);
  });
  return <SafeAreaProvider style={[styles.screen, { backgroundColor: colors.background }]}>
    <Image source={scheme === 'dark' ? require('@/assets/images/history-dark.svg') : require('@/assets/images/history-light.svg')} style={StyleSheet.absoluteFill} contentFit="cover" accessible={false} pointerEvents="none" />
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.content}>
          <View style={styles.heading}>
            <ThemedText accessibilityRole="header" style={[styles.title, text]}>Histórico</ThemedText>
            <ThemedText style={[styles.body, secondary]}>As tuas conversas, num só lugar.</ThemedText>
          </View>
          {history.error && <ThemedText style={[styles.body, secondary]}>{history.error}</ThemedText>}
          {[...groups].map(([day, sessions]) => <View key={day} style={styles.section}>
            <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>{day}</ThemedText>
            {sessions.map((session) => {
              const demo = 'title' in session;
              const title = demo ? session.title : session.request;
              const status = demo ? session.status : sessionStatus(session);
              const duration = demo ? session.duration : elapsedTime(session.duration_ms);
              const time = sessionTime(dateOf(session));
              return <Pressable key={session.id} accessibilityRole="button" accessibilityLabel={`${title}, ${time}, ${status}${demo ? ', demonstração' : ''}. Ver detalhes.`} onPress={() => router.push({ pathname: '/history/[id]', params: { id: session.id } })} style={({ pressed }) => [styles.action, pressed && styles.pressed]}>
                <FrostedSurface style={styles.card}>
                  <View style={styles.row}>
                    <View style={styles.grow}>
                      <ThemedText style={[styles.meta, secondary]}>{time} · {duration} · {status}{demo ? ' · Demonstração' : ''}</ThemedText>
                      <ThemedText style={[styles.cardTitle, text]} numberOfLines={2}>{title}</ThemedText>
                    </View>
                    <SymbolView name={{ ios: 'chevron.right', android: 'chevron_right', web: 'chevron_right' }} size={18} tintColor={colors.secondary} accessible={false} />
                  </View>
                  <ThemedText numberOfLines={2} style={[styles.body, secondary]}>{demo ? `“${session.request}”` : session.description}</ThemedText>
                  <ThemedText style={[styles.meta, secondary]}>{'cart_changes' in session && session.cart_changes?.length
                    ? `${session.products.length} produtos encontrados · ${session.cart_changes.length} alterações confirmadas`
                    : !demo && !session.products.length && !session.cart.length ? 'Resultado textual disponível nos detalhes'
                      : `${session.products.length} produtos registados · ${session.cart.reduce((sum, item) => sum + item.quantity, 0)} artigos registados no carrinho`}</ThemedText>
                </FrostedSurface>
              </Pressable>;
            })}
          </View>)}
        </View>
      </ScrollView>
    </SafeAreaView>
  </SafeAreaProvider>;
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scroll: { flexGrow: 1, paddingHorizontal: 24, paddingTop: 20, paddingBottom: 140 },
  content: { width: '100%', maxWidth: 560, alignSelf: 'center', gap: 28 },
  heading: { gap: 10 },
  title: { fontSize: 32, lineHeight: 39, fontWeight: '400', letterSpacing: -0.8 },
  body: { fontSize: 15, lineHeight: 23, fontWeight: '400' },
  meta: { fontSize: 12, lineHeight: 19, fontWeight: '400' },
  section: { gap: 12 },
  sectionTitle: { fontSize: 17, lineHeight: 24, fontWeight: '500' },
  card: { padding: 20, gap: 14 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  grow: { flex: 1, minWidth: 0, gap: 5 },
  cardTitle: { fontSize: 18, lineHeight: 25, fontWeight: '500', letterSpacing: -0.2 },
  action: { borderRadius: 28 },
  pressed: { opacity: 0.7 },
});


