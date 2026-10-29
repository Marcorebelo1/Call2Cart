import { Image } from 'expo-image';
import { router } from 'expo-router';
import { SymbolView } from 'expo-symbols';
import { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, useColorScheme, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';

const demoSteps = [
  { title: 'A interpretar o pedido', detail: 'A perceber o produto que procuras.' },
  { title: 'A pesquisar no Continente', detail: 'A procurar opções para o teu pedido.' },
  { title: 'A consultar os resultados', detail: 'A reunir a informação dos produtos.' },
];

export default function CallScreen() {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const [step, setStep] = useState(0);
  const [speaker, setSpeaker] = useState(true);
  const [muted, setMuted] = useState(false);
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };

  useEffect(() => {
    const timer = setInterval(() => setStep((current) => Math.min(current + 1, demoSteps.length)), 4000);
    return () => clearInterval(timer);
  }, []);

  function endCall() {
    if (router.canGoBack()) router.back();
    else router.replace('/');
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
        <ScrollView contentContainerStyle={styles.scrollContent}>
          <View style={styles.header}>
            <ThemedText style={[styles.brand, text]}>Call2Cart</ThemedText>
            <ThemedText style={[styles.demoLabel, secondary]}>Demonstração</ThemedText>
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
              {step < demoSteps.length ? 'A tratar do teu pedido' : 'Pronto para o próximo pedido'}
            </ThemedText>
          </View>

          <View style={styles.progress}>
            <ThemedText style={[styles.sectionLabel, secondary]}>ATIVIDADE SIMULADA</ThemedText>
            <View style={styles.request}>
              <ThemedText style={[styles.requestText, text]}>“Procura leite meio-gordo no Continente.”</ThemedText>
            </View>
            {demoSteps.map((item, index) => {
              const complete = index < step;
              const active = index === step;
              return (
                <View key={item.title} style={styles.step} accessible accessibilityLabel={`${item.title}. ${complete ? 'Concluído na demonstração' : active ? 'Em curso na demonstração' : 'Por iniciar'}`}>
                  <View style={[styles.stepMarker, { borderColor: colors.edge, backgroundColor: active || complete ? colors.iconSurface : 'transparent' }]}>
                    {complete ? (
                      <SymbolView name={{ ios: 'checkmark', android: 'check', web: 'check' }} size={15} tintColor={colors.text} />
                    ) : <View style={[styles.dot, { backgroundColor: active ? colors.focus : colors.secondary }]} />}
                  </View>
                  <View style={styles.stepCopy}>
                    <ThemedText style={[styles.stepTitle, active || complete ? text : secondary]}>{item.title}</ThemedText>
                    {active && <ThemedText style={[styles.stepDetail, secondary]}>{item.detail}</ThemedText>}
                  </View>
                  {active && <ThemedText style={[styles.activeLabel, secondary]}>Em curso</ThemedText>}
                </View>
              );
            })}
            <ThemedText style={[styles.disclaimer, secondary]}>Exemplo visual · sem pesquisa real nem captação de áudio.</ThemedText>
          </View>
          </View>
        </ScrollView>

        <View style={styles.footer}>
          <FrostedSurface style={styles.controls}>
            <Pressable accessibilityRole="button" accessibilityLabel={muted ? 'Ativar microfone simulado' : 'Silenciar microfone simulado'} accessibilityState={{ selected: muted }} onPress={() => setMuted((value) => !value)} style={({ pressed }) => [styles.control, pressed && styles.pressed]}>
              <View style={[styles.controlIcon, { backgroundColor: colors.iconSurface, borderColor: colors.edge }]}>
                <SymbolView name={muted ? { ios: 'mic.slash', android: 'mic_off', web: 'mic_off' } : { ios: 'mic', android: 'mic', web: 'mic' }} size={25} tintColor={colors.text} />
              </View>
              <ThemedText style={[styles.controlLabel, text]}>{muted ? 'Silenciado' : 'Microfone'}</ThemedText>
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityLabel={speaker ? 'Desativar altifalante simulado' : 'Ativar altifalante simulado'} accessibilityState={{ selected: speaker }} onPress={() => setSpeaker((value) => !value)} style={({ pressed }) => [styles.control, pressed && styles.pressed]}>
              <View style={[styles.controlIcon, { backgroundColor: colors.iconSurface, borderColor: colors.edge }]}>
                <SymbolView name={speaker ? { ios: 'speaker.wave.2', android: 'volume_up', web: 'volume_up' } : { ios: 'speaker.slash', android: 'volume_off', web: 'volume_off' }} size={25} tintColor={colors.text} />
              </View>
              <ThemedText style={[styles.controlLabel, text]}>Altifalante</ThemedText>
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityLabel="Terminar demonstração e voltar à Home" onPress={endCall} style={({ pressed }) => [styles.control, pressed && styles.pressed]}>
              <View style={[styles.controlIcon, styles.endIcon]}>
                <SymbolView name={{ ios: 'phone.down.fill', android: 'call_end', web: 'call_end' }} size={27} tintColor="#FFFFFF" />
              </View>
              <ThemedText style={[styles.controlLabel, text]}>Terminar</ThemedText>
            </Pressable>
          </FrostedSurface>
        </View>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { flexGrow: 1 },
  header: { width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 24, paddingTop: 18, paddingBottom: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  brand: { fontSize: 19, lineHeight: 26, fontWeight: '500', letterSpacing: -0.4 },
  demoLabel: { fontSize: 12, lineHeight: 18 },
  content: { flexGrow: 1, width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 28, paddingTop: 18, paddingBottom: 24, justifyContent: 'center', gap: 36 },
  identity: { alignItems: 'center', gap: 8 },
  agentGlow: { position: 'absolute', top: -52, width: 226, height: 200, alignSelf: 'center', opacity: 0.55 },
  avatar: { width: 104, height: 104, borderRadius: 52, borderWidth: 1, overflow: 'hidden', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, marginBottom: 12 },
  waveBar: { width: 3, borderRadius: 3 },
  title: { fontSize: 28, lineHeight: 35, fontWeight: '400', letterSpacing: -0.6, textAlign: 'center' },
  subtitle: { fontSize: 15, lineHeight: 22, textAlign: 'center' },
  progress: { gap: 16 },
  sectionLabel: { fontSize: 11, lineHeight: 17, letterSpacing: 1, fontWeight: '500' },
  request: { paddingBottom: 4 },
  requestText: { fontSize: 18, lineHeight: 26, fontWeight: '400' },
  step: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 40 },
  stepMarker: { width: 28, height: 28, borderRadius: 14, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  dot: { width: 6, height: 6, borderRadius: 3 },
  stepCopy: { flex: 1, minWidth: 0, gap: 3 },
  stepTitle: { fontSize: 15, lineHeight: 22, fontWeight: '500' },
  stepDetail: { fontSize: 13, lineHeight: 19 },
  activeLabel: { fontSize: 11, lineHeight: 17, maxWidth: 52 },
  disclaimer: { fontSize: 12, lineHeight: 18, marginTop: 4 },
  footer: { width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 20, paddingBottom: 12, paddingTop: 12 },
  controls: { flexDirection: 'row', alignItems: 'flex-start', paddingHorizontal: 8, paddingVertical: 16, gap: 4 },
  control: { flex: 1, alignItems: 'center', gap: 8, borderRadius: 20, paddingVertical: 4 },
  controlIcon: { minWidth: 60, minHeight: 60, borderRadius: 30, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  endIcon: { backgroundColor: '#BD303B' },
  controlLabel: { fontSize: 12, lineHeight: 18, textAlign: 'center' },
  pressed: { opacity: 0.65 },
});
