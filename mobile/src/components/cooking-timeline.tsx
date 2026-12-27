import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Action, palette, ui } from './primitives';
import { Fonts } from '@/constants/theme';
import { packLanes, recipeName, stepKey, stepMeta } from '@/lib/cooking';
import type { PrepMode, Recipe, Schedule, ScheduleItem } from '@/lib/api';

export function CookingTimeline({ plan, recipes, burners, prepMode, elapsed, done }: { plan: Schedule; recipes: Recipe[]; burners: number; prepMode: PrepMode; elapsed: number; done: string[] }) {
  const { width } = useWindowDimensions();
  const [focused, setFocused] = useState<ScheduleItem | null>(null);
  const pxPerMinute = 24;
  const axisWidth = 38;
  const columns = [...Array.from({ length: burners }, (_, i) => i + 1), null];
  const lanes = columns.map(b => packLanes(plan.items.filter(s => s.burner === b)));
  const baseWidth = Math.max(108, Math.floor((Math.min(width, 720) - 36 - axisWidth) / columns.length));
  const widths = lanes.map(l => l.count * baseWidth);
  const totalWidth = axisWidth + widths.reduce((a, b) => a + b, 0);
  const interval = plan.total_minutes > 90 ? 15 : 10;
  const ticks = Array.from({ length: Math.floor(plan.total_minutes / interval) + 1 }, (_, i) => i * interval);
  const height = Math.max(1, plan.total_minutes) * pxPerMinute;
  return <View style={ui.section}>
    <View style={ui.wrap}>{recipes.map((r, index) => <View key={r.id} style={[ui.row, { gap: 6 }]}>
      <View style={{ width: 16, height: 16, borderRadius: 5, backgroundColor: index === 0 ? palette.timelineFirst : palette.timelineSecond }} />
      <Text style={ui.text}>{r.title}</Text>
    </View>)}</View>
    <Text style={ui.muted}>{prepMode === 'during' ? '손질 포함' : '본 조리'} 예상 {plan.total_minutes}분</Text>
    <Text style={ui.muted}>계획 기준 시간표 · 단계를 누르면 상세 정보를 확인할 수 있습니다.</Text>
    <ScrollView horizontal showsHorizontalScrollIndicator>
      <View style={{ width: totalWidth }}>
        <View style={[ui.row, { gap: 0, borderBottomWidth: 1, borderColor: palette.line }]}>
          <View style={{ width: axisWidth }} />
          {columns.map((col, i) => <Text key={col ?? 'none'} style={[ui.muted, { width: widths[i], textAlign: 'center', paddingVertical: 8 }]}>{col == null ? '불 없이' : `화구 ${col}`}</Text>)}
        </View>
        <View style={{ height, position: 'relative', flexDirection: 'row' }}>
          {ticks.map(tick => <View pointerEvents="none" key={tick} style={{ position: 'absolute', top: tick * pxPerMinute, left: 0, right: 0, borderTopWidth: StyleSheet.hairlineWidth, borderColor: palette.line }}><Text style={[ui.muted, { width: axisWidth }]}>{tick}분</Text></View>)}
          <View style={{ width: axisWidth }} />
          {lanes.map((packed, col) => <View key={col} style={{ width: widths[col], height, borderLeftWidth: StyleSheet.hairlineWidth, borderColor: palette.line }}>
            {packed.lanes.map(({ item, lane }) => <Pressable key={stepKey(item)} accessibilityRole="button" accessibilityLabel={`${recipeName(recipes, item.recipe_id)} ${item.description} ${item.start}분부터 ${item.end}분까지`} onPress={() => setFocused(item)} style={{ position: 'absolute', top: item.start * pxPerMinute + 1, left: lane * baseWidth + 2, width: baseWidth - 4, height: Math.max(1, (item.end - item.start) * pxPerMinute - 2), padding: 3, backgroundColor: done.includes(stepKey(item)) ? palette.timelineDone : recipes[0]?.id === item.recipe_id ? palette.timelineFirst : palette.timelineSecond, overflow: 'hidden', borderRadius: 7, borderWidth: StyleSheet.hairlineWidth, borderColor: focused && stepKey(focused) === stepKey(item) ? palette.primary : palette.line }}>
              <Text numberOfLines={Math.max(1, Math.floor((item.end - item.start) * pxPerMinute / 17))} style={{ fontFamily: Fonts.body, fontSize: 12, lineHeight: 16, color: palette.ink }}>{item.description}</Text>
            </Pressable>)}
          </View>)}
          {elapsed >= 0 && <View pointerEvents="none" style={{ position: 'absolute', top: Math.min(height - 1, elapsed / 60 * pxPerMinute), left: axisWidth, right: 0, height: 2, backgroundColor: palette.accent }} />}
        </View>
      </View>
    </ScrollView>
    {focused ? <View style={ui.panel}>
      <Text style={ui.heading}>{focused.description}</Text>
      <Text style={ui.text}>{recipeName(recipes, focused.recipe_id)} · {focused.burner == null ? '불 없이' : `화구 ${focused.burner}`} · {focused.start}~{focused.end}분</Text>
      {stepMeta(recipes, focused)?.cookware ? <Text style={ui.muted}>{stepMeta(recipes, focused)?.cookware}</Text> : null}
      <Text style={ui.muted}>{focused.needs_hands ? '직접 작업' : '대기 가능'} · {stepMeta(recipes, focused)?.minutes_estimated === false ? '원문 시간' : '예상 시간'}</Text>
      <Action label="상세 닫기" onPress={() => setFocused(null)} />
    </View> : null}
  </View>;
}
