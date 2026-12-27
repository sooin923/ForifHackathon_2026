import { Tabs } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { BrandIcon } from './brand-icon';
import { Fonts, palette } from '@/constants/theme';

// 기본 높이(49)에는 30px 아이콘과 글자가 다 들어가지 않아 글자 아래가 잘린다
const TAB_BAR_HEIGHT = 60;

export default function AppTabs() {
  const { bottom } = useSafeAreaInsets();
  return (
    <Tabs screenOptions={{
      headerShown: false,
      tabBarActiveTintColor: palette.white,
      tabBarInactiveTintColor: palette.sage,
      tabBarStyle: { backgroundColor: palette.primary, borderTopWidth: 0, elevation: 0, shadowOpacity: 0, paddingTop: 4, height: TAB_BAR_HEIGHT + bottom },
      tabBarLabelStyle: { fontFamily: Fonts.body, fontSize: 12, lineHeight: 16 },
      tabBarItemStyle: { minHeight: 48 },
    }}>
      <Tabs.Screen name="index" options={{ title: '냉장고', tabBarIcon: ({ focused }) => <BrandIcon name="fridgeLight" size={30} color={focused ? palette.white : palette.sage} /> }} />
      <Tabs.Screen name="recipes" options={{ title: '레시피북', tabBarIcon: ({ focused }) => <BrandIcon name="recipesLight" size={30} color={focused ? palette.white : palette.sage} /> }} />
      <Tabs.Screen name="cook" options={{ title: '요리하기', tabBarIcon: ({ focused }) => <BrandIcon name="cookLight" size={30} color={focused ? palette.white : palette.sage} /> }} />
    </Tabs>
  );
}
