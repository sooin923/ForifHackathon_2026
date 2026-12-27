import { NativeTabs } from 'expo-router/native-tabs';

import { Fonts, palette } from '@/constants/theme';

export default function AppTabs() {
  return (
    <NativeTabs
      backgroundColor={palette.background}
      indicatorColor={palette.sage}
      iconColor={{ default: palette.muted, selected: palette.primary }}
      labelStyle={{
        default: { color: palette.muted, fontFamily: Fonts.body },
        selected: { color: palette.primary, fontFamily: Fonts.body },
      }}>
      <NativeTabs.Trigger name="index">
        <NativeTabs.Trigger.Label>냉장고</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf="refrigerator" md="kitchen" />
      </NativeTabs.Trigger>

      <NativeTabs.Trigger name="recipes">
        <NativeTabs.Trigger.Label>레시피북</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf="book" md="menu_book" />
      </NativeTabs.Trigger>

      <NativeTabs.Trigger name="cook">
        <NativeTabs.Trigger.Label>요리하기</NativeTabs.Trigger.Label>
        <NativeTabs.Trigger.Icon sf="frying.pan" md="skillet" />
      </NativeTabs.Trigger>
    </NativeTabs>
  );
}
