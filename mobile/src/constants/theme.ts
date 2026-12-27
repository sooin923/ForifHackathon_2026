import '@/global.css';

import { Platform } from 'react-native';

// The three brand colors are taken from the design reference.
// Olive's incomplete HEX is reconstructed from RGB (115, 140, 76).
export const brandColors = {
  primary: '#3C5936',
  secondary: '#738C4C',
  sage: '#BDC9AB',
} as const;

export const palette = {
  ...brandColors,
  background: '#FCFBF6',
  surface: '#F0F3E8',
  white: '#FFFFFF',
  ink: '#263B25',
  muted: '#59654E',
  line: '#D5DDCD',
  selected: brandColors.sage,
  error: '#9A2424',
  accent: '#A66A2B',
  warmSurface: '#F8ECD8',
  timelineFirst: '#DCE6D3',
  timelineSecond: '#F4DFC0',
  timelineDone: '#E9EBE6',
} as const;

const light = {
  text: palette.ink,
  background: palette.background,
  backgroundElement: palette.surface,
  backgroundSelected: palette.selected,
  textSecondary: palette.muted,
} as const;

// Only a light theme has been designed so far.
export const Colors = { light, dark: light } as const;

export type ThemeColor = keyof typeof Colors.light & keyof typeof Colors.dark;

export const FontFamily = {
  display: 'NanumBarunpen',
  body: 'NanumSquare',
} as const;

export const Fonts = {
  ...Platform.select({
    ios: { serif: 'ui-serif', mono: 'ui-monospace' },
    default: { serif: 'serif', mono: 'monospace' },
    web: { serif: 'var(--font-serif)', mono: 'var(--font-mono)' },
  }),
  sans: FontFamily.body,
  rounded: FontFamily.display,
  ...FontFamily,
};

export const Spacing = {
  half: 2,
  one: 4,
  two: 8,
  three: 16,
  four: 24,
  five: 32,
  six: 64,
} as const;

export const BottomTabInset = Platform.select({ ios: 50, android: 80 }) ?? 0;
export const MaxContentWidth = 800;
