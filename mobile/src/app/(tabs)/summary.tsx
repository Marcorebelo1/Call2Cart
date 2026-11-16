import { Image } from 'expo-image';
import { router } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { Pressable, ScrollView, StyleSheet, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { SessionDetails } from '@/components/session-details';
import { HomeColors } from '@/constants/home-theme';
import { AgentResult } from '@/components/agent-result';
import { useAgentSession } from '@/hooks/agent-session';

export default function SummaryScreen() {
  const { query, history, speech } = useAgentSession();
  const session = history.sessions[0];
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  const answer = query.status === 'completed' ? query.answer
    : query.status === 'idle' && session?.status === 'completed' ? session.description : undefined;
  const playback = answer && (
    <View>
      <Pressable accessibilityRole="button"
        onPress={() => { if (speech.speaking) void speech.stop(); else void speech.read(answer, { manual: true }); }}
        style={({ pressed }) => [styles.playback, { backgroundColor: colors.focus + '1A' }, pressed && styles.pressed]}>
        <SymbolView name={speech.speaking
          ? { ios: 'stop.fill', android: 'stop', web: 'stop' }
          : { ios: 'speaker.wave.2', android: 'volume_up', web: 'volume_up' }}
          size={16} tintColor={colors.focus} />
        <ThemedText style={[styles.playbackLabel, { color: colors.focus }]}>{speech.speaking ? 'Parar leitura' : 'Ouvir resposta'}</ThemedText>
      </Pressable>
      {!!speech.error && <ThemedText accessibilityLiveRegion="polite" style={[styles.playbackLabel, secondary]}>{speech.error}</ThemedText>}
    </View>
  );
  return <SafeAreaProvider style={[styles.screen, { backgroundColor: colors.background }]}>
    <Image source={scheme === 'dark' ? require('@/assets/images/summary-dark.svg') : require('@/assets/images/summary-light.svg')} style={StyleSheet.absoluteFill} contentFit="cover" accessible={false} pointerEvents="none" />
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.content}>
          {query.status === 'processing' ? (
            <View style={styles.heading}>
              <ThemedText style={[styles.body, secondary]}>{query.pendingApproval ? 'Há uma alteração ao carrinho à espera da tua decisão.' : 'A sessão está ativa no PC.'}</ThemedText>
              <Pressable accessibilityRole="button" onPress={() => router.push('/call')} style={styles.playback}>
                <ThemedText style={{ color: colors.focus }}>Retomar Chamada</ThemedText>
              </Pressable>
            </View>
          ) : query.status !== 'idle' && (!session || query.sessionId !== session.id) ? (
            <>
              <AgentResult />
              {playback}
            </>
          ) : session ? (
            <SessionDetails
              session={session}
              requestActions={playback}
            />
          ) : (
            <View style={styles.heading}>
              <ThemedText accessibilityRole="header" style={[styles.title, text]}>Ainda não há sessões</ThemedText>
              <ThemedText style={[styles.body, secondary]}>{history.error || 'O resumo do último pedido vai aparecer aqui.'}</ThemedText>
            </View>
          )}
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
  playback: { alignSelf: 'flex-end', minHeight: 44, borderRadius: 22, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 8 },
  playbackLabel: { fontSize: 13, lineHeight: 19 },
  pressed: { opacity: 0.65 },
});



