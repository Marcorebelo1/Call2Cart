import { GlassView, isGlassEffectAPIAvailable, isLiquidGlassAvailable } from 'expo-glass-effect';
import { useEffect, useState } from 'react';
import { AccessibilityInfo, Platform, StyleSheet, useColorScheme, View, type ViewProps } from 'react-native';

import { HomeColors } from '@/constants/home-theme';

export function FrostedSurface({ style, ...props }: ViewProps) {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = HomeColors[scheme];
  const [reduceTransparency, setReduceTransparency] = useState(Platform.OS === 'ios');

  useEffect(() => {
    if (Platform.OS !== 'ios') return;
    let active = true;
    AccessibilityInfo.isReduceTransparencyEnabled()
      .then((value) => { if (active) setReduceTransparency(value); })
      .catch(() => { if (active) setReduceTransparency(true); });
    const subscription = AccessibilityInfo.addEventListener('reduceTransparencyChanged', setReduceTransparency);
    return () => { active = false; subscription.remove(); };
  }, []);

  const nativeGlass = Platform.OS === 'ios' && !reduceTransparency
    && isGlassEffectAPIAvailable() && isLiquidGlassAvailable();
  const surfaceStyle = [styles.surface, { borderColor: colors.edge }, style];

  if (nativeGlass) {
    return <GlassView {...props} glassEffectStyle="regular" tintColor={colors.tint} colorScheme={scheme} style={surfaceStyle} />;
  }

  return <View {...props} style={[surfaceStyle, { backgroundColor: reduceTransparency ? colors.opaqueSurface : colors.surface }]} />;
}

const styles = StyleSheet.create({
  surface: { borderRadius: 28, borderWidth: 1, overflow: 'hidden' },
});
