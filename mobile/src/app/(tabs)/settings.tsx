import { ScrollView, StyleSheet, TextInput, useColorScheme, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { LoginSection } from '@/components/login-section';
import { ModelPicker } from '@/components/model-picker';
import { ThemedText } from '@/components/theme/themed-text';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';

export default function SettingsScreen() {
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const { address, setAddress, token, setToken, query } = useAgentSession();
  const editable = query.status !== 'processing';
  const inputStyle = [styles.input, {
    color: colors.text,
    backgroundColor: colors.opaqueSurface,
    borderColor: colors.edge,
  }];

  return (
    <SafeAreaView style={[styles.screen, { backgroundColor: colors.background }]} edges={['top', 'left', 'right']}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.scroll}>
        <View style={styles.content}>
          <ThemedText accessibilityRole="header" style={[styles.title, { color: colors.text }]}>Definições</ThemedText>
          <ThemedText style={{ color: colors.secondary }}>Modelo</ThemedText>
          <ModelPicker editable={editable} />
          <ThemedText style={{ color: colors.secondary }}>Ligação ao PC</ThemedText>
          <View style={styles.field}>
            <ThemedText style={{ color: colors.text }}>Endereço do backend</ThemedText>
            <TextInput
              accessibilityLabel="Endereço do backend"
              value={address}
              onChangeText={setAddress}
              placeholder="http://192.168.1.10:8000"
              placeholderTextColor={colors.secondary}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
              editable={editable}
              style={inputStyle}
            />
          </View>
          <View style={styles.field}>
            <ThemedText style={{ color: colors.text }}>Token de acesso</ThemedText>
            <TextInput
              accessibilityLabel="Token de acesso ao backend"
              value={token}
              onChangeText={setToken}
              placeholder="Token configurado no PC"
              placeholderTextColor={colors.secondary}
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
              textContentType="none"
              editable
              style={inputStyle}
            />
          </View>
          <ThemedText style={[styles.note, { color: colors.secondary }]}>
            O endereço pode vir pré-preenchido da configuração local. Introduz o token configurado no PC; fica apenas em memória até recarregares a app. O ID e endereço de uma sessão ativa são guardados para retomar a consulta. A escolha do modelo fica guardada neste dispositivo; a lista vem sempre do PC.
          </ThemedText>
          <ThemedText style={[styles.note, { color: colors.secondary }]}>Com HTTP, o token Bearer circula sem encriptação. Usa apenas uma rede local de confiança; não exponhas o backend à Internet.</ThemedText>
          <LoginSection />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scroll: { paddingHorizontal: 24, paddingTop: 20, paddingBottom: 140 },
  content: { width: '100%', maxWidth: 560, alignSelf: 'center', gap: 16 },
  title: { fontSize: 32, lineHeight: 39, fontWeight: '400', letterSpacing: -0.8 },
  field: { gap: 8 },
  input: { borderWidth: 1, borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, minHeight: 48 },
  note: { fontSize: 12, lineHeight: 18 },
});
