import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, TextInput, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { HomeColors } from '@/constants/home-theme';
import { useAgentSession } from '@/hooks/agent-session';
import {
  cancelLogin, continueLogin, defaultLoginAddress, getLogin, loginStatusLabel, sendLoginCode, startLogin,
  type LoginProgress,
} from '@/services/login-api';
import { clearLoginSettings, loadLoginSettings, saveLoginSettings, type LoginSettings } from '@/services/login-credentials';

const empty: LoginSettings = { address: '', storeUrl: '', identifier: '', password: '' };
const POLL_MS = 1500;

function message(error: unknown) {
  return error instanceof Error ? error.message : 'Ocorreu um erro inesperado.';
}

export function LoginSection() {
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const { address: backend, token } = useAgentSession();
  const [form, setForm] = useState<LoginSettings>(empty);
  const [loaded, setLoaded] = useState(false);
  const [job, setJob] = useState<LoginProgress | null>(null);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');

  useEffect(() => {
    let alive = true;
    loadLoginSettings()
      .then(saved => { if (alive && saved) setForm(saved); })
      .catch(() => { if (alive) setNote('Não foi possível ler as credenciais guardadas.'); })
      .finally(() => { if (alive) setLoaded(true); });
    return () => { alive = false; };
  }, []);

  // Until the person edits it, the login address is the backend's PC on the login port.
  const settings = { ...form, address: form.address || defaultLoginAddress(backend) };
  const active = job !== null && job.state !== 'finished';
  useEffect(() => {
    if (!active || !job) return;
    let alive = true;
    const timer = setTimeout(async () => {
      try {
        const next = await getLogin(settings.address, token, job.id);
        if (alive) setJob(next);
      } catch (error) {
        // Reading the state again is safe; the next poll retries. POSTs are never repeated automatically.
        if (alive) { setNote(message(error)); setJob(previous => previous && { ...previous }); }
      }
    }, POLL_MS);
    return () => { alive = false; clearTimeout(timer); };
  }, [active, job, settings.address, token]);

  const update = (key: keyof LoginSettings) => (value: string) => setForm(previous => ({ ...previous, [key]: value }));

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setNote('');
    try { await action(); } catch (error) { setNote(message(error)); }
    finally { setBusy(false); }
  };

  const save = () => run(async () => { await saveLoginSettings(settings); setNote('Credenciais guardadas neste iPhone.'); });
  const start = () => run(async () => {
    if (!settings.storeUrl.trim() || !settings.identifier.trim() || !settings.password) {
      throw new Error('Preenche o endereço da loja, o email ou telemóvel e a password.');
    }
    await saveLoginSettings(settings);
    setCode('');
    setJob(await startLogin(settings.address, token, settings));
  });
  const remove = () => run(async () => {
    await clearLoginSettings();
    setForm({ ...empty, address: form.address });
    setNote('Credenciais apagadas deste iPhone.');
  });
  const submitCode = () => run(async () => {
    if (!job || !code.trim()) throw new Error('Escreve o código que recebeste.');
    setJob(await sendLoginCode(settings.address, token, job.id, code));
    setCode('');
  });
  const resume = () => run(async () => { if (job) setJob(await continueLogin(settings.address, token, job.id)); });
  const cancel = () => run(async () => { if (job) setJob(await cancelLogin(settings.address, token, job.id)); });

  const inputStyle = [styles.input, { color: colors.text, backgroundColor: colors.opaqueSurface, borderColor: colors.edge }];
  const editable = loaded && !active && !busy;
  const field = (label: string, key: keyof LoginSettings, placeholder: string, extra: object = {}) =>
    <View style={styles.field}>
      <ThemedText style={{ color: colors.text }}>{label}</ThemedText>
      <TextInput accessibilityLabel={label} value={settings[key]} onChangeText={update(key)} placeholder={placeholder}
        placeholderTextColor={colors.secondary} autoCapitalize="none" autoCorrect={false} editable={editable}
        style={inputStyle} {...extra} />
    </View>;
  const button = (label: string, onPress: () => void, disabled = false) =>
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: disabled || busy }}
      disabled={disabled || busy} onPress={onPress}
      style={[styles.button, { backgroundColor: colors.opaqueSurface, borderColor: colors.edge, opacity: disabled || busy ? 0.5 : 1 }]}>
      <ThemedText style={{ color: colors.text }}>{label}</ThemedText>
    </Pressable>;

  return <View style={styles.section}>
    <ThemedText style={{ color: colors.secondary }}>Login na loja</ThemedText>
    {field('Endereço do login', 'address', 'https://192.168.1.10:8443', { keyboardType: 'url' })}
    {field('Endereço da loja', 'storeUrl', 'https://www.continente.pt/', { keyboardType: 'url' })}
    {field('Email ou telemóvel', 'identifier', 'Email ou número de telemóvel', { textContentType: 'none' })}
    {field('Password', 'password', 'Password da loja', { secureTextEntry: true, textContentType: 'none' })}
    <View style={styles.row}>
      {button('Guardar', save, !editable)}
      {button('Fazer login', start, !editable)}
      {button('Apagar credenciais', remove, !editable)}
    </View>

    {job && <View style={[styles.status, { borderColor: colors.edge, backgroundColor: colors.opaqueSurface }]}>
      {job.state === 'running' && <View style={styles.row}>
        <ActivityIndicator color={colors.secondary} />
        <ThemedText style={{ color: colors.text, flexShrink: 1 }}>A fazer login… {job.activity}</ThemedText>
      </View>}
      {job.waiting === 'code' && <View style={styles.field}>
        <ThemedText style={{ color: colors.text }}>Introduz o código de verificação que recebeste.</ThemedText>
        <TextInput accessibilityLabel="Código de verificação" value={code} onChangeText={setCode} placeholder="Código"
          placeholderTextColor={colors.secondary} keyboardType="number-pad" textContentType="oneTimeCode"
          autoCorrect={false} style={inputStyle} />
        {button('Enviar código', submitCode)}
      </View>}
      {job.waiting === 'human_check' && <View style={styles.field}>
        <ThemedText style={{ color: colors.text }}>
          A loja pede uma verificação humana (CAPTCHA). Resolve-a no browser aberto no PC e depois carrega em Continuar.
        </ThemedText>
        {button('Continuar', resume)}
      </View>}
      {job.result && <View style={styles.field}>
        <ThemedText style={{ color: colors.text, fontWeight: '600' }}>{loginStatusLabel[job.result.status] ?? job.result.status}</ThemedText>
        <ThemedText style={{ color: colors.text }}>{job.result.message}</ThemedText>
      </View>}
      {active && button('Cancelar', cancel)}
    </View>}

    {note ? <ThemedText style={[styles.note, { color: colors.text }]}>{note}</ThemedText> : null}
    <ThemedText style={[styles.note, { color: colors.secondary }]}>
      As credenciais ficam no cofre deste iPhone e seguem por HTTPS só quando carregas em Fazer login. O agente
      preenche-as sem as ver. Usa o mesmo email ou telemóvel e password da loja indicada.
    </ThemedText>
  </View>;
}

const styles = StyleSheet.create({
  section: { gap: 16, marginTop: 8 },
  field: { gap: 8 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  input: { borderWidth: 1, borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, minHeight: 48 },
  button: { borderWidth: 1, borderRadius: 14, paddingHorizontal: 14, paddingVertical: 12, minHeight: 48, justifyContent: 'center' },
  status: { borderWidth: 1, borderRadius: 14, padding: 14, gap: 12 },
  note: { fontSize: 12, lineHeight: 18 },
});
