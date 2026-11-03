import { Image } from 'expo-image';
import { ScrollView, StyleSheet, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { SessionDetails } from '@/components/session-details';
import { HomeColors } from '@/constants/home-theme';
import { AgentResult } from '@/components/agent-result';
import { SpeechControls } from '@/components/speech-controls';
import { useAgentSession } from '@/hooks/agent-session';

export default function SummaryScreen() {
  const { query, history } = useAgentSession();
  const session = history.sessions[0];
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  return <SafeAreaProvider style={[styles.screen, { backgroundColor: colors.background }]}>
    <Image source={scheme === 'dark' ? require('@/assets/images/summary-dark.svg') : require('@/assets/images/summary-light.svg')} style={StyleSheet.absoluteFill} contentFit="cover" accessible={false} pointerEvents="none" />
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.content}>
          {query.status === 'processing' ? (
            <ThemedText style={[styles.body, secondary]}>A processar. Volta à Chamada para acompanhar o pedido.</ThemedText>
          ) : query.status !== 'idle' && (!session || query.runId !== session.id) ? (
            <>
              {query.status === 'completed' && <SpeechControls />}
              <AgentResult />
            </>
          ) : session ? (
            <>
              <SessionDetails session={session} />
              {query.status === 'completed' && <SpeechControls />}
            </>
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
});



