import { DefaultTheme, ThemeProvider } from 'expo-router';
import { useFonts } from 'expo-font';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';

import AppTabs from '@/components/app-tabs';
import { FontFamily, palette } from '@/constants/theme';

void SplashScreen.preventAutoHideAsync().catch(() => {});

const navigationTheme = {
  ...DefaultTheme,
  colors: {
    ...DefaultTheme.colors,
    primary: palette.primary,
    background: palette.background,
    card: palette.surface,
    text: palette.ink,
    border: palette.line,
    notification: palette.error,
  },
};

export default function TabLayout() {
  const [loaded, error] = useFonts({
    [FontFamily.display]: require('../../assets/fonts/NanumBarunpenR.ttf'),
    [FontFamily.body]: require('../../assets/fonts/NanumSquareR.ttf'),
  });
  useEffect(() => {
    if (error) console.warn('Unable to load app fonts:', error);
    if (loaded || error) void SplashScreen.hideAsync().catch(() => {});
  }, [loaded, error]);

  if (!loaded && !error) return null;

  return (
    <ThemeProvider value={navigationTheme}>
      <StatusBar style="dark" />
      <AppTabs />
    </ThemeProvider>
  );
}
