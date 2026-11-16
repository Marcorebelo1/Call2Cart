import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, useColorScheme, View } from 'react-native';

import { ThemedText } from '@/components/theme/themed-text';
import { FrostedSurface } from '@/components/ui/frosted-surface';
import { HomeColors } from '@/constants/home-theme';
import type { CartApproval } from '@/services/agent-api';
import { approvalRows, approvalSeconds } from '@/services/approval-view';
import { elapsedTime } from '@/services/session-history';

export function CartApprovalPanel({ approval, blocked, busy, cancelBusy, onDecide, onCancel, onRefresh }: {
  approval: CartApproval; blocked: boolean; busy: boolean; cancelBusy: boolean;
  onDecide: (id: string, approved: boolean) => Promise<void>;
  onCancel: () => Promise<void>; onRefresh: () => Promise<void>;
}) {
  const colors = HomeColors[useColorScheme() === 'dark' ? 'dark' : 'light'];
  const [now, setNow] = useState(() => Date.now());
  const refresh = useRef(onRefresh);
  const refreshed = useRef(false);
  useEffect(() => { refresh.current = onRefresh; }, [onRefresh]);
  const remaining = approvalSeconds(approval, now);
  const disabled = blocked || busy || remaining === 0 || approval.status !== 'pending';
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    if (remaining === 0 && !refreshed.current) { refreshed.current = true; void refresh.current(); }
  }, [remaining]);

  return <FrostedSurface style={[styles.panel, { borderColor: colors.focus }]}>
    <ThemedText accessibilityRole="header" style={[styles.title, { color: colors.text }]}>Confirmar alteração ao carrinho</ThemedText>
    {approvalRows(approval).map(row => <View key={row.label} style={styles.row}>
      <ThemedText style={[styles.label, { color: colors.secondary }]}>{row.label}</ThemedText>
      <ThemedText selectable style={[styles.value, { color: colors.text }]}>{row.value}</ThemedText>
    </View>)}
    <ThemedText style={{ color: colors.secondary }}>Tempo restante: {elapsedTime(remaining * 1000)}</ThemedText>
    <ThemedText accessibilityLiveRegion="polite" style={{ color: colors.secondary }}>
      {remaining === 0 ? 'Prazo local terminado. A confirmar a expiração com o PC; esta proposta não pode ser aprovada aqui.' :
        busy ? 'A enviar a decisão…' : 'A aprovação autoriza a operação. O resultado será verificado depois pelo agente.'}
    </ThemedText>
    <View style={styles.buttons}>
      {[true, false].map(approved => <Pressable key={String(approved)} accessibilityRole="button"
        accessibilityLabel={approved ? 'Aprovar alteração ao carrinho' : 'Rejeitar alteração ao carrinho'}
        disabled={disabled} accessibilityState={{ disabled, busy }} onPress={() => { void onDecide(approval.id, approved); }}
        style={({ pressed }) => [styles.button, { backgroundColor: approved ? colors.focus : colors.iconSurface }, (disabled || pressed) && styles.dim]}>
        {busy && <ActivityIndicator color={approved ? colors.background : colors.text} />}
        <ThemedText style={{ color: approved ? colors.background : colors.text }}>{approved ? 'Aprovar' : 'Rejeitar'}</ThemedText>
      </Pressable>)}
    </View>
    <Pressable accessibilityRole="button" disabled={cancelBusy} accessibilityState={{ disabled: cancelBusy }}
      onPress={() => { void onCancel(); }} style={styles.cancel}>
      <ThemedText style={{ color: colors.text }}>Cancelar toda a sessão</ThemedText>
    </Pressable>
  </FrostedSurface>;
}

const styles = StyleSheet.create({
  panel: { padding: 18, gap: 14, borderWidth: 1 },
  title: { fontSize: 19, lineHeight: 26, fontWeight: '600' },
  row: { gap: 3 }, label: { fontSize: 12, lineHeight: 18 }, value: { fontSize: 16, lineHeight: 23 },
  buttons: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  button: { minHeight: 48, borderRadius: 24, paddingHorizontal: 22, paddingVertical: 12, flexDirection: 'row', gap: 8, alignItems: 'center' },
  cancel: { minHeight: 44, justifyContent: 'center', alignItems: 'center' }, dim: { opacity: 0.45 },
});
