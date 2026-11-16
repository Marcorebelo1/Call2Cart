import { Image } from 'expo-image';
import { router, useFocusEffect } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Keyboard, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, TextInput, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';
import { AgentResult } from '@/components/agent-result';
import { CartApprovalPanel } from '@/components/cart-approval';
import { SpeechControls } from '@/components/speech-controls';
import { VoiceInput } from '@/components/voice-input';
import { useVoiceInput } from '@/hooks/use-voice-input';
import { elapsedTime } from '@/services/session-history';

const activityStatus = (status: string) => ({ running: 'em curso', completed: 'concluída', error: 'falhou', cancelled: 'interrompida' })[status] ?? 'estado desconhecido';

export default function CallScreen() {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const { address, token, text: request, setText, query, send, speech, cancel, canCancel, cancelling, cancelError, resetCall, decide, refresh, maxRequestLength } = useAgentSession();
  const processing = query.status === 'processing';
  const stopping = processing && query.cancelling;
  const following = useRef(processing);
  useEffect(() => {
    if (query.status === 'processing') following.current = true;
    else if (following.current && query.status !== 'idle') {
      following.current = false;
      router.replace('/summary');
    }
  }, [query.status]);
  const operations = query.status === 'idle' ? [] : query.operations ?? [];
  const latest = operations.at(-1);
  const voice = useVoiceInput(address, token, setText, speech.stop, maxRequestLength);
  const [micMuted, setMicMuted] = useState(false);
  const [micNotice, setMicNotice] = useState(false);
  useFocusEffect(useCallback(() => {
    resetCall();
    setMicMuted(false);
    setMicNotice(false);
  }, [resetCall]));
  const inputLocked = processing || voice.busy;
  const connectionConfigured = Boolean(address.trim() && token.trim());
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  const canSend = !inputLocked && request.length <= maxRequestLength && Boolean(request.trim()) && connectionConfigured;

  function toggleMicrophone() {
    if (!micMuted && (voice.phase === 'preparing' || voice.phase === 'recording')) void voice.cancel();
    setMicNotice(false);
    setMicMuted(!micMuted);
  }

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
                {voice.busy ? 'A preparar o teu pedido por voz' : processing ? (stopping ? 'A aguardar cancelamento' : query.pendingApproval ? 'A aguardar aprovação' : 'A processar') : query.status === 'completed' ? 'Concluído' : query.status === 'error' ? 'Erro' : query.status === 'cancelled' ? 'Cancelado' : 'Fala ou escreve o teu pedido'}
              </ThemedText>
            </View>

            <View style={styles.progress}>
              {processing && query.pendingApproval && <CartApprovalPanel key={query.pendingApproval.id}
                approval={query.pendingApproval} blocked={query.decisionBlocked} busy={query.decisionSending}
                cancelBusy={cancelling} onDecide={decide} onCancel={cancel} onRefresh={refresh} />}
              <FrostedSurface style={styles.composer}>
                <ThemedText accessibilityRole="header" style={[styles.sectionLabel, text]}>O teu pedido</ThemedText>
                {!connectionConfigured && <ThemedText style={[styles.disclaimer, secondary]}>Preenche o endereço e o token em Definições.</ThemedText>}
                <VoiceInput voice={voice} disabled={processing || !connectionConfigured}
                  onMutedPress={micMuted ? () => setMicNotice(true) : undefined} />
                {micNotice && <ThemedText accessibilityLiveRegion="polite" style={[styles.disclaimer, secondary]}>
                  O microfone está desligado.
                </ThemedText>}
                <TextInput
                  accessibilityLabel="Pedido ao agente"
                  value={request}
                  onChangeText={setText}
                  placeholder="Escreve o que queres procurar…"
                  placeholderTextColor={colors.secondary}
                  multiline
                  maxLength={maxRequestLength}
                  editable={!inputLocked}
                  style={[styles.input, text, { backgroundColor: colors.opaqueSurface, borderColor: colors.edge }]}
                />
                <View style={styles.composerFooter}>
                  <ThemedText style={[styles.disclaimer, secondary]}>{request.length}/{maxRequestLength}</ThemedText>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel="Enviar pedido ao agente"
                    accessibilityState={{ disabled: !canSend, busy: processing }}
                    disabled={!canSend}
                    onPress={() => { Keyboard.dismiss(); void send(); }}
                    style={({ pressed }) => [styles.send, { backgroundColor: colors.text },
                      !canSend && styles.disabled, pressed && styles.pressed]}>
                    {processing
                      ? <ActivityIndicator color={colors.background} />
                      : <SymbolView name={{ ios: 'arrow.up', android: 'arrow_upward', web: 'arrow_upward' }} size={16} tintColor={colors.background} />}
                    <ThemedText style={[styles.sendLabel, { color: colors.background }]}>{processing ? (stopping ? 'A cancelar…' : 'A processar…') : 'Enviar'}</ThemedText>
                  </Pressable>
                  {processing && canCancel && (
                    <Pressable accessibilityRole="button" disabled={cancelling}
                      accessibilityState={{ disabled: cancelling, busy: cancelling }}
                      onPress={() => { Keyboard.dismiss(); void cancel(); }}
                      style={({ pressed }) => [styles.cancel, cancelling && styles.disabled, pressed && styles.pressed]}>
                      <ThemedText style={[styles.sendLabel, text]}>Cancelar pedido</ThemedText>
                    </Pressable>
                  )}
                </View>
                {!!cancelError && <ThemedText accessibilityLiveRegion="polite" style={[styles.disclaimer, secondary]}>{cancelError}</ThemedText>}
              </FrostedSurface>
              {processing && !!query.notice && <ThemedText accessibilityLiveRegion="polite" style={[styles.disclaimer, secondary]}>{query.notice}</ThemedText>}
              {processing && query.reconnecting && <Pressable accessibilityRole="button" onPress={() => router.push('/settings')} style={styles.cancel}>
                <ThemedText style={[styles.sendLabel, text]}>Verificar ligação nas Definições</ThemedText>
              </Pressable>}
              {processing || latest ? (
                <FrostedSurface style={styles.liveActivity}>
                  <ThemedText style={[styles.disclaimer, secondary]}>Atividade do agente</ThemedText>
                  <ThemedText accessibilityLiveRegion="polite" style={[styles.activityMessage, text]}>
                    {latest ? `${elapsedTime(latest.elapsed_ms)} · ${latest.description}${'status' in latest ? ` (${activityStatus(String(latest.status))})` : ''}` : 'A preparar o pedido…'}
                  </ThemedText>
                  {operations.slice(0, -1).reverse().map((operation, index) => (
                    <ThemedText key={operations.length - index - 2} style={[styles.disclaimer, secondary]}>
                      {elapsedTime(operation.elapsed_ms)} · {operation.description}{'status' in operation ? ` (${activityStatus(String(operation.status))})` : ''}
                    </ThemedText>
                  ))}
                  {processing && query.reconnecting && <ThemedText accessibilityLiveRegion="polite" style={[styles.disclaimer, secondary]}>
                    A restabelecer a ligação…
                  </ThemedText>}
                </FrostedSurface>
              ) : <ThemedText style={[styles.disclaimer, styles.scope, secondary]}>
                Pesquisa de produtos e gestão do carrinho
              </ThemedText>}
              <SpeechControls disabled={voice.busy} />
              <AgentResult />
            </View>
            </View>
            <View style={styles.footer}>
              <FrostedSurface style={styles.controls}>
                <Pressable accessibilityRole="togglebutton" accessibilityLabel="Silenciar microfone"
                  accessibilityState={{ checked: micMuted }} onPress={toggleMicrophone}
                  style={({ pressed }) => [styles.control, pressed && styles.pressed]}>
                  <View style={[styles.controlIcon, { backgroundColor: micMuted ? colors.focus + '26' : colors.iconSurface, borderColor: colors.edge }]}>
                    <SymbolView name={micMuted
                      ? { ios: 'mic.slash.fill', android: 'mic_off', web: 'mic_off' }
                      : { ios: 'mic.fill', android: 'mic', web: 'mic' }}
                      size={25} tintColor={micMuted ? colors.focus : colors.text} />
                  </View>
                  <ThemedText style={[styles.controlLabel, text]}>{micMuted ? 'Sem microfone' : 'Microfone'}</ThemedText>
                </Pressable>
                <Pressable accessibilityRole="togglebutton" accessibilityLabel="Usar o altifalante"
                  disabled={Platform.OS === 'web'}
                  accessibilityState={{ checked: speech.speaker, disabled: Platform.OS === 'web' }}
                  onPress={() => { void speech.toggleSpeaker(); }}
                  style={({ pressed }) => [styles.control, Platform.OS === 'web' && styles.disabled, pressed && styles.pressed]}>
                  <View style={[styles.controlIcon, { backgroundColor: speech.speaker ? colors.focus + '26' : colors.iconSurface, borderColor: colors.edge }]}>
                    <SymbolView name={speech.speaker
                      ? { ios: 'speaker.wave.2.fill', android: 'volume_up', web: 'volume_up' }
                      : { ios: 'speaker.wave.1.fill', android: 'volume_down', web: 'volume_down' }}
                      size={25} tintColor={speech.speaker ? colors.focus : colors.text} />
                  </View>
                  <ThemedText style={[styles.controlLabel, text]}>Altifalante</ThemedText>
                </Pressable>
                <Pressable accessibilityRole="button" accessibilityLabel="Terminar e ver resumo" disabled={inputLocked} accessibilityState={{ disabled: inputLocked }} onPress={endCall} style={({ pressed }) => [styles.control, inputLocked && styles.disabled, pressed && styles.pressed]}>
                  <View style={[styles.controlIcon, styles.endIcon]}>
                    <SymbolView name={{ ios: 'phone.down.fill', android: 'call_end', web: 'call_end' }} size={27} tintColor="#FFFFFF" />
                  </View>
                  <ThemedText style={[styles.controlLabel, text]}>Terminar</ThemedText>
                </Pressable>
              </FrostedSurface>
            </View>
          </ScrollView>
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
  composer: { gap: 10, padding: 16 },
  sectionLabel: { fontSize: 16, lineHeight: 22, fontWeight: '600' },
  input: { borderWidth: 1, borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, minHeight: 84, textAlignVertical: 'top' },
  composerFooter: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  send: { minHeight: 44, borderRadius: 22, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7, paddingHorizontal: 15, paddingVertical: 8 },
  cancel: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 10 },
  sendLabel: { fontSize: 14, lineHeight: 20, fontWeight: '600' },
  disabled: { opacity: 0.45 },
  scope: { textAlign: 'center' },
  liveActivity: { paddingHorizontal: 16, paddingVertical: 12, gap: 4 },
  activityMessage: { fontSize: 15, lineHeight: 22 },
  disclaimer: { fontSize: 12, lineHeight: 18, marginTop: 4 },
  footer: { width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 20, paddingBottom: 12, paddingTop: 12 },
  controls: { flexDirection: 'row', alignItems: 'flex-start', paddingHorizontal: 8, paddingVertical: 16, gap: 4 },
  control: { flex: 1, alignItems: 'center', gap: 8, borderRadius: 20, paddingVertical: 4 },
  controlIcon: { minWidth: 60, minHeight: 60, borderRadius: 30, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  endIcon: { backgroundColor: '#BD303B' },
  controlLabel: { fontSize: 12, lineHeight: 18, textAlign: 'center' },
  pressed: { opacity: 0.65 },
});
