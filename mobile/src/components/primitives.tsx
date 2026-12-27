import type { ReactNode } from 'react';
import { ActivityIndicator, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { SafeAreaView as TabSafeAreaView } from 'react-native-screens/experimental';

// Neutral functional styling. Final design tokens will be supplied separately.
export const palette = { background: '#fff', ink: '#171717', muted: '#666', line: '#ddd', surface: '#f5f5f5', selected: '#e7e7e7', error: '#9a2424' };
export const ui = StyleSheet.create({
  screen: { flex: 1, backgroundColor: palette.background },
  content: { padding: 16, gap: 18, paddingBottom: 24, width: '100%', maxWidth: 720, alignSelf: 'center' },
  title: { fontSize: 26, fontWeight: '700', color: palette.ink },
  heading: { fontSize: 18, fontWeight: '600', color: palette.ink },
  text: { fontSize: 15, color: palette.ink, lineHeight: 22 },
  muted: { fontSize: 13, color: palette.muted, lineHeight: 19 },
  section: { gap: 10 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  line: { borderBottomWidth: StyleSheet.hairlineWidth, borderColor: palette.line, paddingVertical: 12, gap: 4 },
  input: { borderWidth: 1, borderColor: palette.line, borderRadius: 6, paddingHorizontal: 12, paddingVertical: 10, minHeight: 44, color: palette.ink, fontSize: 15, backgroundColor: palette.background },
  footer: { padding: 16, borderTopWidth: StyleSheet.hairlineWidth, borderColor: palette.line, gap: 8, backgroundColor: palette.background },
});

// iOS 탭 화면의 하단 버튼은 탭 바에 가려지므로 그 높이만큼 올린다. (Android는 자동 처리)
function Footer({ children, inTabs }: { children: ReactNode; inTabs: boolean }) {
  const view = <View style={ui.footer}>{children}</View>;
  return inTabs && Platform.OS === 'ios'
    ? <TabSafeAreaView edges={{ bottom: true }} style={{ flex: 0 }}>{view}</TabSafeAreaView>
    : view;
}

export function Screen({ title, children, footer, safeBottom = false }: { title?: string; children: ReactNode; footer?: ReactNode; safeBottom?: boolean }) {
  return <SafeAreaView style={ui.screen} edges={safeBottom ? ['top', 'bottom', 'left', 'right'] : ['top', 'left', 'right']}>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={ui.content}>
      {title ? <Text style={ui.title}>{title}</Text> : null}{children}
    </ScrollView>
    {footer ? <Footer inTabs={!safeBottom}>{footer}</Footer> : null}
  </SafeAreaView>;
}

export function Action({ label, accessibilityLabel, onPress, disabled = false, primary = false, selected = false }: { label: string; accessibilityLabel?: string; onPress: () => void; disabled?: boolean; primary?: boolean; selected?: boolean }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel ?? label} accessibilityState={{ disabled, selected }} disabled={disabled} onPress={onPress}
    style={({ pressed }) => [styles.action, primary && styles.primary, selected && styles.selected, (pressed || disabled) && { opacity: 0.48 }]}>
    <Text style={[styles.actionText, primary && { color: '#fff' }]}>{label}</Text>
  </Pressable>;
}

export function Field(props: TextInputProps) { return <TextInput placeholderTextColor={palette.muted} {...props} style={[ui.input, props.multiline && { minHeight: 110, textAlignVertical: 'top' }, props.style]} />; }
export function Heading({ children }: { children: ReactNode }) { return <Text style={ui.heading}>{children}</Text>; }
export function Status({ loading, error, empty, retry }: { loading?: boolean; error?: string; empty?: string; retry?: () => void }) {
  if (loading) return <View style={ui.row}><ActivityIndicator color={palette.ink}/><Text style={ui.muted}>불러오는 중…</Text></View>;
  if (error) return <View style={ui.section}><Text accessibilityRole="alert" style={[ui.text, { color: palette.error }]}>{error}</Text>{retry ? <Action label="다시 시도" onPress={retry} /> : null}</View>;
  return empty ? <Text style={ui.muted}>{empty}</Text> : null;
}

const styles = StyleSheet.create({
  action: { borderWidth: 1, borderColor: palette.line, borderRadius: 6, minHeight: 44, minWidth: 44, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 12, paddingVertical: 10 },
  primary: { backgroundColor: palette.ink, borderColor: palette.ink },
  selected: { backgroundColor: palette.selected, borderColor: palette.ink },
  actionText: { color: palette.ink, fontSize: 15, fontWeight: '500', textAlign: 'center' },
});
