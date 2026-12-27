import { Tabs, TabList, TabTrigger, TabSlot, type TabTriggerSlotProps } from 'expo-router/ui';
import type { ComponentProps } from 'react';
import { Pressable, Text, StyleSheet } from 'react-native';
import { Fonts, palette } from '@/constants/theme';

export default function AppTabs() {
  return (
    <Tabs style={{ flex: 1, backgroundColor: palette.background }}>
      <TabSlot style={{ flex: 1 }} />
      <TabList style={styles.nav}>
        <TabTrigger name="home" href="/" asChild><TabButton>냉장고</TabButton></TabTrigger>
        <TabTrigger name="recipes" href="/recipes" asChild><TabButton>레시피북</TabButton></TabTrigger>
        <TabTrigger name="cook" href="/cook" asChild><TabButton>요리하기</TabButton></TabTrigger>
      </TabList>
    </Tabs>
  );
}

type TabButtonProps = Omit<TabTriggerSlotProps, 'ref'> & Pick<ComponentProps<typeof Pressable>, 'ref'>;
function TabButton({ children, isFocused, ...props }: TabButtonProps) {
  return (
    <Pressable {...props} style={({ pressed }) => [styles.tab, isFocused && { backgroundColor: palette.surface }, pressed && { opacity: 0.6 }]}>
      <Text style={{ fontFamily: Fonts.body, color: isFocused ? palette.primary : palette.muted }}>{children}</Text>
    </Pressable>
  );
}
const styles = StyleSheet.create({
  nav: { width: '100%', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', borderTopWidth: 1, borderColor: palette.line, backgroundColor: palette.background },
  tab: { paddingVertical: 14, paddingHorizontal: 16, alignItems: 'center', flex: 1 },
});
