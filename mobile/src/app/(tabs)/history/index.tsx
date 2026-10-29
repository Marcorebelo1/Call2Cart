import { Image } from 'expo-image';
import { router } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { Pressable, ScrollView, StyleSheet, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
export type DemoSession = {
  id: string; title: string; date: string; duration: string;
  status: 'Concluída' | 'Cancelada' | 'Interrompida';
  request: string; products: string[];
  cart: { name: string; quantity: number }[];
  operations: { time: string; description: string }[];
  note: string;
};

// Fictitious fixtures for validating the mobile flow.
export const demoSessions: DemoSession[] = [
  {
    id: 'demo-leite', title: 'Leite para a semana', date: '2026-10-29T10:42:00Z', duration: '2 min 18 s', status: 'Concluída',
    request: 'Procura leite meio-gordo no Continente e adiciona dois pacotes ao carrinho.',
    products: ['Leite meio-gordo · 1 L · 0,99 €', 'Leite meio-gordo sem lactose · 1 L · 1,29 €'],
    cart: [{ name: 'Leite meio-gordo · 1 L · 0,99 €', quantity: 2 }],
    operations: [
      { time: '00:08', description: 'Pesquisou leite meio-gordo no Continente.' },
      { time: '00:35', description: 'Consultou duas opções de produto.' },
      { time: '01:12', description: 'Pediu confirmação para adicionar duas unidades.' },
      { time: '01:40', description: 'Recebeu a confirmação do utilizador.' },
      { time: '02:05', description: 'Adicionou os artigos e verificou o carrinho.' },
    ], note: 'Pedido concluído neste exemplo. Não foi efetuada nenhuma compra.',
  },
  {
    id: 'demo-cafe', title: 'Comparar cafés', date: '2026-10-29T09:15:00Z', duration: '1 min 46 s', status: 'Cancelada',
    request: 'Compara duas opções de café moído e ajuda-me a escolher.',
    products: ['Café moído suave · 250 g · 3,49 €', 'Café moído intenso · 250 g · 3,79 €'], cart: [],
    operations: [
      { time: '00:10', description: 'Pesquisou café moído.' },
      { time: '00:44', description: 'Consultou as características de duas opções.' },
      { time: '01:46', description: 'O utilizador terminou a sessão antes de escolher.' },
    ], note: 'Sessão cancelada pelo utilizador. O carrinho não foi alterado.',
  },
  {
    id: 'demo-arroz', title: 'Procurar arroz', date: '2026-10-28T18:30:00Z', duration: '38 s', status: 'Interrompida',
    request: 'Encontra arroz agulha de um quilo.', products: [], cart: [],
    operations: [
      { time: '00:05', description: 'Tentou abrir a página de pesquisa.' },
      { time: '00:38', description: 'A ligação foi interrompida antes de obter resultados.' },
    ], note: 'Não foi possível concluir a pesquisa. O carrinho não foi alterado.',
  },
];

export const sessionDate = (value: string) => new Date(value).toLocaleDateString('pt-PT', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/Lisbon' });
export const sessionTime = (value: string) => new Date(value).toLocaleTimeString('pt-PT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Lisbon' });


export default function HistoryScreen() {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  const groups = new Map<string, DemoSession[]>();
  const orderedSessions = [...demoSessions].sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
  orderedSessions.forEach((session) => {
    const day = sessionDate(session.date);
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
            {/* <ThemedText style={[styles.meta, secondary]}>Demonstração · sessões e produtos fictícios.</ThemedText> */}
          </View>
          {groups.size === 0 && <ThemedText style={[styles.body, secondary]}>Ainda não há conversas. As tuas sessões vão aparecer aqui.</ThemedText>}
          {[...groups].map(([day, sessions]) => <View key={day} style={styles.section}>
            <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>{day}</ThemedText>
            {sessions.map((session) => <Pressable key={session.id} accessibilityRole="button" accessibilityLabel={`${session.title}, ${sessionTime(session.date)}, ${session.status}. Ver detalhes.`} onPress={() => router.push({ pathname: '/history/[id]', params: { id: session.id } })} style={({ pressed }) => [styles.action, pressed && styles.pressed]}>
              <FrostedSurface style={styles.card}>
                <View style={styles.row}>
                  <View style={styles.grow}>
                    <ThemedText style={[styles.meta, secondary]}>{sessionTime(session.date)} · {session.duration} · {session.status}</ThemedText>
                    <ThemedText style={[styles.cardTitle, text]}>{session.title}</ThemedText>
                  </View>
                  <SymbolView name={{ ios: 'chevron.right', android: 'chevron_right', web: 'chevron_right' }} size={18} tintColor={colors.secondary} accessible={false} />
                </View>
                <ThemedText numberOfLines={2} style={[styles.body, secondary]}>“{session.request}”</ThemedText>
                <ThemedText style={[styles.meta, secondary]}>{session.products.length} produtos encontrados · {session.cart.reduce((sum, item) => sum + item.quantity, 0)} artigos adicionados</ThemedText>
              </FrostedSurface>
            </Pressable>)}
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


