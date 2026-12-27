import type { ReactNode } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type TextInputProps, type StyleProp, type ViewStyle } from 'react-native';
import { Image } from 'expo-image';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Fonts, palette } from '@/constants/theme';

export { palette };
export const photos = {
  fridge: require('../../assets/backgrounds/01-produce-frame-10873329.jpg'),
  add: require('../../assets/backgrounds/02-avocado-greens-1660027.jpg'),
  register: require('../../assets/backgrounds/03-citrus-herbs-5208222.jpg'),
  cook: require('../../assets/backgrounds/04-sliced-vegetables-7223295.jpg'),
  recipes: require('../../assets/backgrounds/05-pasta-ingredients-4038829.jpg'),
} as const;

export const ui = StyleSheet.create({
  screen: { flex: 1, backgroundColor: palette.background },
  content: { padding: 18, gap: 20, paddingBottom: 28, width: '100%', maxWidth: 720, alignSelf: 'center' },
  title: { fontFamily: Fonts.display, fontSize: 32, lineHeight: 40, color: palette.primary },
  heading: { fontFamily: Fonts.display, fontSize: 23, lineHeight: 29, color: palette.primary },
  text: { fontFamily: Fonts.body, fontSize: 15, color: palette.ink, lineHeight: 23 },
  muted: { fontFamily: Fonts.body, fontSize: 13, color: palette.muted, lineHeight: 19 },
  section: { gap: 12 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  line: { borderBottomWidth: StyleSheet.hairlineWidth, borderColor: palette.line, paddingVertical: 12, gap: 6 },
  panel: { backgroundColor: palette.surface, borderRadius: 22, padding: 16, gap: 12 },
  list: { backgroundColor: palette.white, borderRadius: 22, paddingHorizontal: 14, overflow: 'hidden' },
  input: { borderWidth: 1, borderColor: palette.line, borderRadius: 24, paddingHorizontal: 17, paddingVertical: 12, minHeight: 48, minWidth: 0, color: palette.ink, fontFamily: Fonts.body, fontSize: 15, backgroundColor: palette.white },
  footer: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 14, borderTopWidth: StyleSheet.hairlineWidth, borderColor: palette.line, gap: 8, backgroundColor: palette.background },
});

function PageHero({ title, subtitle, photo }: { title: string; subtitle?: string; photo: keyof typeof photos }) {
  return <View style={styles.hero}>
    <View style={styles.heroCopy}>
      <Text style={styles.wordmark}>한끼발견</Text>
      <Text accessibilityRole="header" style={styles.heroTitle}>{title}</Text>
      {subtitle ? <Text style={ui.muted}>{subtitle}</Text> : null}
    </View>
    <View style={styles.heroPicture}>
      <Image source={photos[photo]} style={StyleSheet.absoluteFill} contentFit="cover" accessible={false} />
    </View>
  </View>;
}

export function Screen({ title, subtitle, photo, greenHeader = false, children, footer, safeBottom = false }: { title?: string; subtitle?: string; photo?: keyof typeof photos; greenHeader?: boolean; children: ReactNode; footer?: ReactNode; safeBottom?: boolean }) {
  return <SafeAreaView style={ui.screen} edges={safeBottom ? ['top', 'bottom', 'left', 'right'] : ['top', 'left', 'right']}>
    {greenHeader && title ? <View style={styles.greenHeader}>
      <Text accessibilityRole="header" style={[ui.title, { color: palette.white }]}>{title}</Text>
      {subtitle ? <Text style={[ui.text, { color: palette.surface }]}>{subtitle}</Text> : null}
    </View> : null}
    <ScrollView keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false} contentContainerStyle={ui.content}>
      {!greenHeader && title ? photo ? <PageHero title={title} subtitle={subtitle} photo={photo} /> : <View style={{ gap: 5 }}>
        <Text accessibilityRole="header" style={ui.title}>{title}</Text>
        {subtitle ? <Text style={ui.muted}>{subtitle}</Text> : null}
      </View> : null}
      {children}
    </ScrollView>
    {footer ? <View style={ui.footer}><View style={styles.footerInner}>{footer}</View></View> : null}
  </SafeAreaView>;
}

export function Action({ label, accessibilityLabel, onPress, disabled = false, primary = false, selected = false, inverse = false, quiet = false, compact = false, icon, style }: {
  label: string; accessibilityLabel?: string; onPress: () => void; disabled?: boolean; primary?: boolean; selected?: boolean; inverse?: boolean; quiet?: boolean; compact?: boolean; icon?: ReactNode; style?: StyleProp<ViewStyle>;
}) {
  return <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel ?? label} accessibilityState={{ disabled, selected }} disabled={disabled} onPress={onPress}
    style={({ pressed }) => [styles.action, compact && styles.compact, quiet && styles.quiet, primary && styles.primary, selected && styles.selected, inverse && styles.inverse, style, disabled && { opacity: 0.48 }, pressed && { opacity: 0.72 }]}>
    {icon}
    <Text style={[styles.actionText, compact && { fontSize: 13 }, primary && !selected && !inverse && { color: palette.white }, quiet && { color: palette.primary }]}>{label}</Text>
  </Pressable>;
}

export function Field(props: TextInputProps) {
  return <TextInput placeholderTextColor={palette.muted} {...props} style={[ui.input, props.multiline && { minHeight: 124, textAlignVertical: 'top', borderRadius: 18 }, props.style]} />;
}
export function Heading({ children }: { children: ReactNode }) { return <Text accessibilityRole="header" style={ui.heading}>{children}</Text>; }
export function Status({ loading, error, empty, retry }: { loading?: boolean; error?: string; empty?: string; retry?: () => void }) {
  if (loading) return <View style={styles.status}><ActivityIndicator color={palette.primary}/><Text style={ui.muted}>불러오는 중…</Text></View>;
  if (error) return <View style={[ui.section, { padding: 16, borderRadius: 16, backgroundColor: palette.warmSurface }]}><Text accessibilityRole="alert" style={[ui.text, { color: palette.error }]}>{error}</Text>{retry ? <Action label="다시 시도" onPress={retry} /> : null}</View>;
  return empty ? <View style={styles.status}><Text style={[ui.muted, { textAlign: 'center' }]}>{empty}</Text></View> : null;
}

const styles = StyleSheet.create({
  hero: { flexDirection: 'row', minHeight: 142, backgroundColor: palette.surface, borderRadius: 24, overflow: 'hidden' },
  heroCopy: { flex: 1, paddingHorizontal: 18, paddingVertical: 18, justifyContent: 'center', gap: 4, minWidth: 0 },
  wordmark: { fontFamily: Fonts.display, fontSize: 18, color: palette.muted, marginBottom: 2 },
  heroTitle: { fontFamily: Fonts.display, fontSize: 34, lineHeight: 42, color: palette.primary },
  heroPicture: { width: '40%', borderTopLeftRadius: 60, borderBottomLeftRadius: 60, overflow: 'hidden', backgroundColor: palette.sage },
  action: { borderRadius: 26, minHeight: 48, minWidth: 44, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 18, paddingVertical: 11, flexDirection: 'row', gap: 7, backgroundColor: palette.surface },
  compact: { minHeight: 44, paddingHorizontal: 12, paddingVertical: 8 },
  quiet: { backgroundColor: 'transparent' },
  primary: { backgroundColor: palette.primary },
  selected: { backgroundColor: palette.selected, borderWidth: 1, borderColor: palette.primary },
  inverse: { backgroundColor: palette.white },
  actionText: { color: palette.ink, fontFamily: Fonts.body, fontSize: 15, textAlign: 'center', flexShrink: 1 },
  greenHeader: { backgroundColor: palette.primary, paddingHorizontal: 24, paddingTop: 18, paddingBottom: 19, gap: 5 },
  footerInner: { width: '100%', maxWidth: 684, alignSelf: 'center', gap: 8 },
  status: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10, paddingVertical: 22, paddingHorizontal: 9 },
});
