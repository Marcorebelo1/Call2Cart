import { router } from 'expo-router';
import { Image } from 'expo-image';
import { SymbolView } from 'expo-symbols';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, useColorScheme, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';

const suggestions = [
  { title: 'Encontrar', request: 'Encontra leite meio-gordo no Continente.' },
  { title: 'Comparar', request: 'Qual destes cafés compensa mais?' },
  { title: 'Adicionar', request: 'Adiciona dois pacotes de arroz ao meu carrinho.' },
];

export default function HomeScreen() {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const { fontScale, height } = useWindowDimensions();
  const [showExamples, setShowExamples] = useState(false);
  const [focusedAction, setFocusedAction] = useState<string | null>(null);
  const text = { color: colors.text };
  const secondary = { color: colors.secondary };
  const focusStyle = [styles.focused, { outlineColor: colors.focus }];

  return (
    <View style={[styles.screen, { backgroundColor: colors.background }]}>
      <Image
        source={scheme === 'dark' ? require('@/assets/images/home-dark.svg') : require('@/assets/images/home-light.svg')}
        style={StyleSheet.absoluteFill}
        contentFit="cover"
        accessible={false}
        pointerEvents="none"
      />
      <SafeAreaView edges={['top', 'left', 'right']} style={styles.screen}>
        <ScrollView contentContainerStyle={styles.content}>
          <View style={styles.header}>
            <View style={styles.brandMark} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
              {[8, 18, 26, 18, 8].map((barHeight, index) => (
                <View key={index} style={[styles.waveBar, { height: barHeight, backgroundColor: colors.text }]} />
              ))}
            </View>
            <ThemedText style={[styles.brand, text]}>Call2Cart</ThemedText>
          </View>

          <View style={[styles.intro, { marginTop: height < 750 ? 16 : 8 }]}>
            <ThemedText accessibilityRole="header" dynamicTypeRamp="largeTitle" style={[styles.title, text]}>
              As compras começam numa conversa.
            </ThemedText>
            <ThemedText dynamicTypeRamp="body" style={[styles.description, secondary]}>
              O teu assistente de compras.
            </ThemedText>
          </View>

          <View style={styles.actions}>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Iniciar chamada com pedido por texto"
              onPress={() => router.push('/call')}
              style={({ pressed }) => [styles.action, pressed && styles.pressed]}>
              <FrostedSurface style={styles.callSurface}>
                <View style={[styles.iconCircle, { backgroundColor: colors.iconSurface }]}>
                  <SymbolView name={{ ios: 'phone', android: 'call', web: 'call' }} size={24 * fontScale} tintColor={colors.text} accessible={false} />
                </View>
                <View style={styles.callBottom}>
                  <View style={styles.copy}>
                    <ThemedText dynamicTypeRamp="title2" style={[styles.actionTitle, text]}>Iniciar chamada</ThemedText>
                    <ThemedText style={[styles.caption, secondary]}>Escreve ao assistente o que precisas.</ThemedText>
                  </View>
                  <SymbolView name={{ ios: 'arrow.up.right', android: 'north_east', web: 'north_east' }} size={22 * fontScale} tintColor={colors.text} accessible={false} />
                </View>
              </FrostedSurface>
            </Pressable>

            <Pressable
              accessibilityRole="link"
              accessibilityLabel="Ver histórico de conversas"
              onPress={() => router.push('/history')}
              onFocus={() => setFocusedAction('history')}
              onBlur={() => setFocusedAction(null)}
              style={({ pressed }) => [styles.action, focusedAction === 'history' && focusStyle, pressed && styles.pressed]}>
              <FrostedSurface style={styles.historySurface}>
                <SymbolView name={{ ios: 'clock.arrow.circlepath', android: 'history', web: 'history' }} size={22 * fontScale} tintColor={colors.text} accessible={false} />
                <ThemedText style={[styles.historyTitle, text]}>Ver histórico</ThemedText>
                <SymbolView name={{ ios: 'chevron.right', android: 'chevron_right', web: 'chevron_right' }} size={18 * fontScale} tintColor={colors.secondary} accessible={false} />
              </FrostedSurface>
            </Pressable>
            <Pressable
              accessibilityRole="link"
              accessibilityLabel="Ver resumo da última sessão"
              onPress={() => router.push('/summary')}
              onFocus={() => setFocusedAction('summary')}
              onBlur={() => setFocusedAction(null)}
              style={({ pressed }) => [styles.action, focusedAction === 'summary' && focusStyle, pressed && styles.pressed]}>
              <FrostedSurface style={styles.historySurface}>
                <SymbolView name={{ ios: 'doc.text', android: 'description', web: 'description' }} size={22 * fontScale} tintColor={colors.text} accessible={false} />
                <ThemedText style={[styles.historyTitle, text]}>Última sessão</ThemedText>
                <SymbolView name={{ ios: 'chevron.right', android: 'chevron_right', web: 'chevron_right' }} size={18 * fontScale} tintColor={colors.secondary} accessible={false} />
              </FrostedSurface>
            </Pressable>
          </View>

          {/* <View style={styles.notes}>
            <ThemedText style={[styles.footnote, secondary]}>O assistente executa os pedidos de alteração ao carrinho.</ThemedText>
          </View> */}

          <View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Experimenta pedir"
              accessibilityHint={showExamples ? 'Oculta sugestões de pedidos.' : 'Mostra exemplos de pedidos para o assistente.'}
              accessibilityState={{ expanded: showExamples }}
              onPress={() => setShowExamples((value) => !value)}
              onFocus={() => setFocusedAction('examples')}
              onBlur={() => setFocusedAction(null)}
              style={({ pressed }) => [styles.examplesToggle, focusedAction === 'examples' && focusStyle, pressed && styles.pressed]}>
              <View style={styles.examplesCopy}>
                <ThemedText style={[styles.examplesTitle, text]}>Experimenta pedir</ThemedText>
                {!showExamples && <ThemedText style={[styles.examplesHint, secondary]}>Ideias para começares uma conversa.</ThemedText>}
              </View>
              <SymbolView name={showExamples ? { ios: 'chevron.up', android: 'expand_less', web: 'expand_less' } : { ios: 'chevron.down', android: 'expand_more', web: 'expand_more' }} size={18 * fontScale} tintColor={colors.secondary} accessible={false} />
            </Pressable>
            {showExamples && suggestions.map((suggestion) => (
              <View key={suggestion.title} style={styles.example}>
                <ThemedText style={[styles.exampleTitle, secondary]}>{suggestion.title}</ThemedText>
                <ThemedText style={[styles.exampleRequest, text]}>“{suggestion.request}”</ThemedText>
              </View>
            ))}
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  content: { width: '100%', maxWidth: 560, alignSelf: 'center', paddingHorizontal: 24, paddingTop: 20, paddingBottom: 120, gap: 24 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  brandMark: { flexDirection: 'row', alignItems: 'center', gap: 3 },
  waveBar: { width: 2, borderRadius: 2 },
  brand: { fontSize: 19, lineHeight: 26, fontWeight: '500', letterSpacing: -0.4 },
  intro: { gap: 12 },
  title: { fontSize: 32, lineHeight: 37, fontWeight: '400', letterSpacing: -0.8 },
  description: { fontSize: 16, lineHeight: 24, fontWeight: '400' },
  actions: { gap: 12 },
  action: { borderRadius: 28 },
  callSurface: { minHeight: 190, padding: 22, gap: 32, justifyContent: 'space-between' },
  iconCircle: { alignSelf: 'flex-start', minHeight: 48, minWidth: 48, padding: 12, borderRadius: 28, alignItems: 'center', justifyContent: 'center' },
  callBottom: { flexDirection: 'row', alignItems: 'center', gap: 16 },
  copy: { flex: 1, minWidth: 0, gap: 6 },
  actionTitle: { fontSize: 23, lineHeight: 29, fontWeight: '500', letterSpacing: -0.4 },
  caption: { fontSize: 15, lineHeight: 22, fontWeight: '400' },
  historySurface: { minHeight: 76, paddingHorizontal: 22, paddingVertical: 20, flexDirection: 'row', alignItems: 'center', gap: 14 },
  historyTitle: { flex: 1, minWidth: 0, fontSize: 17, lineHeight: 24, fontWeight: '500' },
  notes: { gap: 6, paddingHorizontal: 4 },
  footnote: { fontSize: 13, lineHeight: 19, fontWeight: '400' },
  examplesToggle: { minHeight: 56, flexDirection: 'row', alignItems: 'center', gap: 16, paddingHorizontal: 4, paddingVertical: 10, borderRadius: 8 },
  examplesCopy: { flex: 1, minWidth: 0, gap: 2 },
  examplesTitle: { fontSize: 16, lineHeight: 23, fontWeight: '500' },
  examplesHint: { fontSize: 13, lineHeight: 19, fontWeight: '400' },
  example: { gap: 5, paddingHorizontal: 4, paddingVertical: 12 },
  exampleTitle: { fontSize: 12, lineHeight: 17, fontWeight: '500', letterSpacing: 0.5, textTransform: 'uppercase' },
  exampleRequest: { fontSize: 16, lineHeight: 23, fontWeight: '400' },
  focused: { outlineWidth: 2, outlineOffset: 4, outlineStyle: 'solid' },
  pressed: { opacity: 0.8 },
});
