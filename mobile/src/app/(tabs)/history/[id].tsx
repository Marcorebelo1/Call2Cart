import { Image } from 'expo-image';
import { router, useLocalSearchParams } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { Pressable, ScrollView, StyleSheet, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { SessionDetails } from '@/components/session-details';
import { HomeColors } from '@/constants/home-theme';
import { demoSessions } from '@/constants/demo-sessions';

import { useAgentSession } from '@/hooks/agent-session';

export default function SessionDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { history } = useAgentSession();
  const session = demoSessions.find((item) => item.id === id) ?? history.sessions.find((item) => item.id === id);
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
          </View> : <SessionDetails session={session} />}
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
  back: { flexDirection: 'row', alignItems: 'center', gap: 8, alignSelf: 'flex-start', minHeight: 44, paddingRight: 12, borderRadius: 12 },
  pressed: { opacity: 0.7 },
});


