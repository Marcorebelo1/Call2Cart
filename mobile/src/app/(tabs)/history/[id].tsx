import { Image } from 'expo-image';
import { router, useLocalSearchParams } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { Pressable, ScrollView, StyleSheet, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';

import { demoSessions, sessionDate, sessionTime } from './index';

export default function SessionDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const session = demoSessions.find((item) => item.id === id);
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  return <SafeAreaProvider style={[styles.screen, { backgroundColor: colors.background }]}>
    <Image source={scheme === 'dark' ? require('@/assets/images/summary-dark.svg') : require('@/assets/images/summary-light.svg')} style={StyleSheet.absoluteFill} contentFit="cover" accessible={false} pointerEvents="none" />
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.content}>
          <Pressable accessibilityRole="button" accessibilityLabel="Voltar ao histórico" onPress={() => router.canGoBack() ? router.back() : router.replace('/history')} style={({ pressed }) => [styles.back, pressed && styles.pressed]}>
            <SymbolView name={{ ios: 'chevron.left', android: 'chevron_left', web: 'chevron_left' }} size={18} tintColor={colors.text} accessible={false} />
            <ThemedText style={[styles.body, text]}>Histórico</ThemedText>
          </Pressable>
          {!session ? <View style={styles.heading}>
            <ThemedText accessibilityRole="header" style={[styles.title, text]}>Sessão não encontrada</ThemedText>
            <ThemedText style={[styles.body, secondary]}>Volta ao histórico para escolher outra conversa.</ThemedText>
          </View> : <>
      
            <View style={styles.heading}>
              <ThemedText style={[styles.meta, secondary]}>Demonstração · dados fictícios</ThemedText>
              <ThemedText accessibilityRole="header" style={[styles.title, text]}>{session.title}</ThemedText>
              <ThemedText style={[styles.meta, secondary]}>{sessionDate(session.date)} · {sessionTime(session.date)}</ThemedText>
              <ThemedText style={[styles.body, secondary]}>{session.status} · {session.duration}</ThemedText>
            </View>
      
            <View style={styles.section}>
              <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>O teu pedido</ThemedText>
              <FrostedSurface style={styles.card}>
                <ThemedText style={[styles.body, text]}>“{session.request}”</ThemedText>
                <ThemedText style={[styles.meta, secondary]}>{session.note}</ThemedText>
              </FrostedSurface>
            </View>
      
            <View style={styles.section}>
              <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>Produtos encontrados</ThemedText>
              {session.products.length ? <FrostedSurface style={styles.card}>
                {session.products.map((product) => <ThemedText key={product} style={[styles.body, text]}>{product}</ThemedText>)}
              </FrostedSurface> : <ThemedText style={[styles.body, secondary]}>Não foram obtidos resultados nesta sessão.</ThemedText>}
            </View>
      
            <View style={styles.section}>
              <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>Adicionados ao carrinho</ThemedText>
              {session.cart.length ? <FrostedSurface style={styles.card}>
                {session.cart.map((item) => <View key={item.name} style={styles.row}>
                  <ThemedText style={[styles.body, text, styles.grow]}>{item.name}</ThemedText>
                  <ThemedText style={[styles.body, text]}>{item.quantity} un.</ThemedText>
                </View>)}
                <ThemedText style={[styles.meta, secondary]}>Adição confirmada pelo utilizador neste exemplo.</ThemedText>
              </FrostedSurface> : <ThemedText style={[styles.body, secondary]}>Nenhum artigo foi adicionado ao carrinho.</ThemedText>}
            </View>
      
            <View style={styles.section}>
              <ThemedText accessibilityRole="header" style={[styles.sectionTitle, text]}>Atividade do agente</ThemedText>
              {session.operations.map((operation) => <View key={operation.time} style={styles.operation}>
                <ThemedText style={[styles.meta, secondary, styles.time]}>{operation.time}</ThemedText>
                <ThemedText style={[styles.body, text, styles.grow]}>{operation.description}</ThemedText>
              </View>)}
            </View>
          </>}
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
  grow: { flex: 1, minWidth: 0 },
  back: { flexDirection: 'row', alignItems: 'center', gap: 8, alignSelf: 'flex-start', minHeight: 44, paddingRight: 12, borderRadius: 12 },
  pressed: { opacity: 0.7 },
  operation: { flexDirection: 'row', alignItems: 'flex-start', gap: 12 },
  time: { minWidth: 42 },
});


