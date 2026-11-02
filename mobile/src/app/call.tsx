import { Image } from 'expo-image';
import { router } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { ActivityIndicator, Keyboard, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, TextInput, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';
import { AgentResult } from '@/components/agent-result';
import { SpeechControls } from '@/components/speech-controls';
import { VoiceInput } from '@/components/voice-input';
import { useVoiceInput } from '@/hooks/use-voice-input';

export default function CallScreen() {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const { address, setAddress, token, setToken, text: request, setText, query, send, speech } = useAgentSession();
  const processing = query.status === 'processing';
  const voice = useVoiceInput(address, token, setText, speech.stop);
  const inputLocked = processing || voice.busy;
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  const inputStyle = [styles.input, text, { backgroundColor: colors.opaqueSurface, borderColor: colors.edge }];

  function endCall() {
    speech.stop();
    router.replace('/summary');
  }

  return (
    <SafeAreaProvider style={[styles.screen, { backgroundColor: colors.background }]}>
      <Image
        source={scheme === 'dark' ? require('@/assets/images/call-dark.svg') : require('@/assets/images/call-light.svg')}
        style={StyleSheet.absoluteFill}
        contentFit="cover"
        accessible={false}
        pointerEvents="none"
      />
      <SafeAreaView style={styles.screen}>
        <KeyboardAvoidingView style={styles.screen} behavior={Platform.OS === 'ios' ? 'padding' : 'height'}>
          <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
            <View style={styles.header}>
              <ThemedText style={[styles.brand, text]}>Call2Cart</ThemedText>
              <ThemedText style={[styles.modeLabel, secondary]}>Voz ou texto</ThemedText>
            </View>
            <View style={styles.content}>
            <View style={styles.identity}>
              <Image
                source={scheme === 'dark' ? require('@/assets/images/call-glow-dark.svg') : require('@/assets/images/call-glow-light.svg')}
                style={styles.agentGlow}
                contentFit="contain"
                accessible={false}
                pointerEvents="none"
              />
              <View style={[styles.avatar, { backgroundColor: colors.opaqueSurface, borderColor: colors.edge }]} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
                {[16, 30, 44, 30, 16].map((height, index) => (
                  <View key={index} style={[styles.waveBar, { height, backgroundColor: colors.text }]} />
                ))}
              </View>
              <ThemedText accessibilityRole="header" style={[styles.title, text]}>O teu assistente</ThemedText>
              <ThemedText accessibilityLiveRegion="polite" style={[styles.subtitle, secondary]}>
                {voice.busy ? 'A preparar o teu pedido por voz' : processing ? 'A processar' : query.status === 'completed' ? 'Concluído' : query.status === 'error' ? 'Erro' : 'Fala ou escreve o teu pedido'}
              </ThemedText>
            </View>

            <View style={styles.progress}>
              <ThemedText style={[styles.sectionLabel, secondary]}>LIGAÇÃO AO PC</ThemedText>
              <ThemedText style={text}>Endereço do backend</ThemedText>
              <TextInput accessibilityLabel="Endereço do backend" value={address} onChangeText={setAddress}
                placeholder="http://192.168.68.104:8000" placeholderTextColor={colors.secondary}
                autoCapitalize="none" autoCorrect={false} keyboardType="url" editable={!inputLocked} style={inputStyle} />
              <ThemedText style={text}>Token de acesso</ThemedText>
              <TextInput accessibilityLabel="Token de acesso ao backend" value={token} onChangeText={setToken}
                placeholder="Token configurado no PC" placeholderTextColor={colors.secondary}
                autoCapitalize="none" autoCorrect={false} secureTextEntry textContentType="none"
                editable={!inputLocked} style={inputStyle} />
              <ThemedText style={[styles.disclaimer, secondary]}>IP e token ficam apenas na memória da app. Usa a mesma rede Wi-Fi confiável do PC.</ThemedText>
              <ThemedText style={[styles.sectionLabel, secondary]}>O TEU PEDIDO</ThemedText>
              <VoiceInput voice={voice} disabled={processing} />
              <TextInput accessibilityLabel="Pedido ao agente" value={request} onChangeText={setText}
                placeholder="Procura leite meio-gordo e mostra duas opções com preço e link."
                placeholderTextColor={colors.secondary} multiline maxLength={500} editable={!inputLocked}
                style={[...inputStyle, styles.requestInput]} />
              <ThemedText style={[styles.disclaimer, secondary]}>{request.length}/500 · Apenas leitura e pesquisa. Sem alterações ao carrinho.</ThemedText>
              <Pressable accessibilityRole="button" accessibilityLabel="Enviar pedido ao agente"
                disabled={inputLocked || request.length > 500 || !request.trim() || !address.trim() || !token.trim()}
                accessibilityState={{ disabled: inputLocked || request.length > 500 || !request.trim() || !address.trim() || !token.trim(), busy: processing }}
                onPress={() => { Keyboard.dismiss(); void send(); }}
                style={({ pressed }) => [styles.send, { backgroundColor: colors.text },
                  (inputLocked || request.length > 500 || !request.trim() || !address.trim() || !token.trim()) && styles.disabled, pressed && styles.pressed]}>
                <ThemedText style={{ color: colors.background }}>{processing ? 'A processar…' : 'Enviar pedido'}</ThemedText>
              </Pressable>
              {processing && <View style={styles.processing}>
                <ActivityIndicator color={colors.text} />
                <ThemedText accessibilityLiveRegion="polite" style={[styles.disclaimer, secondary]}>À espera da resposta do backend. Pode demorar vários minutos. Ainda não há progresso por etapas.</ThemedText>
              </View>}
              <SpeechControls disabled={voice.busy} />
              <AgentResult />
            </View>
            </View>
          </ScrollView>

          <View style={styles.footer}>
            <FrostedSurface style={styles.controls}>
              <Pressable accessibilityRole="button" accessibilityLabel="Terminar e ver resumo" disabled={inputLocked} accessibilityState={{ disabled: inputLocked }} onPress={endCall} style={({ pressed }) => [styles.control, inputLocked && styles.disabled, pressed && styles.pressed]}>
                <View style={[styles.controlIcon, styles.endIcon]}>
                  <SymbolView name={{ ios: 'phone.down.fill', android: 'call_end', web: 'call_end' }} size={27} tintColor="#FFFFFF" />
                </View>
                <ThemedText style={[styles.controlLabel, text]}>Terminar</ThemedText>
              </Pressable>
            </FrostedSurface>
          </View>
          {processing && <ThemedText style={[styles.waitNote, secondary]}>Espera pela resposta para terminar. A API ainda não permite cancelar a tarefa.</ThemedText>}
        </KeyboardAvoidingView>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { flexGrow: 1 },
  header: { width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 24, paddingTop: 18, paddingBottom: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  brand: { fontSize: 19, lineHeight: 26, fontWeight: '500', letterSpacing: -0.4 },
  modeLabel: { fontSize: 12, lineHeight: 18 },
  content: { flexGrow: 1, width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 28, paddingTop: 18, paddingBottom: 24, justifyContent: 'center', gap: 36 },
  identity: { alignItems: 'center', gap: 8 },
  agentGlow: { position: 'absolute', top: -52, width: 226, height: 200, alignSelf: 'center', opacity: 0.55 },
  avatar: { width: 104, height: 104, borderRadius: 52, borderWidth: 1, overflow: 'hidden', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, marginBottom: 12 },
  waveBar: { width: 3, borderRadius: 3 },
  title: { fontSize: 28, lineHeight: 35, fontWeight: '400', letterSpacing: -0.6, textAlign: 'center' },
  subtitle: { fontSize: 15, lineHeight: 22, textAlign: 'center' },
  progress: { gap: 16 },
  sectionLabel: { fontSize: 11, lineHeight: 17, letterSpacing: 1, fontWeight: '500' },
  input: { borderWidth: 1, borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, minHeight: 48 },
  requestInput: { minHeight: 110, textAlignVertical: 'top' },
  send: { minHeight: 48, borderRadius: 14, alignItems: 'center', justifyContent: 'center', padding: 12 },
  disabled: { opacity: 0.45 },
  processing: { gap: 10, alignItems: 'center' },
  waitNote: { textAlign: 'center', fontSize: 12, paddingHorizontal: 24, paddingBottom: 10 },
  disclaimer: { fontSize: 12, lineHeight: 18, marginTop: 4 },
  footer: { width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 20, paddingBottom: 12, paddingTop: 12 },
  controls: { flexDirection: 'row', alignItems: 'flex-start', paddingHorizontal: 8, paddingVertical: 16, gap: 4 },
  control: { flex: 1, alignItems: 'center', gap: 8, borderRadius: 20, paddingVertical: 4 },
  controlIcon: { minWidth: 60, minHeight: 60, borderRadius: 30, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  endIcon: { backgroundColor: '#BD303B' },
  controlLabel: { fontSize: 12, lineHeight: 18, textAlign: 'center' },
  pressed: { opacity: 0.65 },
});
