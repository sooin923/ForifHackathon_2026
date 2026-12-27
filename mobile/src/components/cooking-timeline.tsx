import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Action, palette, ui } from './primitives';
import { Fonts } from '@/constants/theme';
import { packLanes, recipeName, stepKey, stepMeta } from '@/lib/cooking';
import type { Recipe, Schedule, ScheduleItem } from '@/lib/api';

// 시연 메뉴는 칸에 짧은 이름을 보여준다. 전체 문장은 칸을 누르면 나온다.
const SHORT: Record<string, string> = {
  'mfds_373:1': '토마토 다지기', 'mfds_373:2': '토마토소스 섞기', 'mfds_373:3': '소스 초벌',
  'mfds_373:4': '물 끓이기', 'mfds_373:5': '면 삶기', 'mfds_373:6': '면 오일 버무리기',
  'mfds_373:7': '푸실리 볶기', 'mfds_373:8': '파스타 채소 썰기', 'mfds_373:9': '파스타 채소 볶기',
  'mfds_373:10': '함께 볶기', 'mfds_373:11': '소스·치즈 뿌리기',
  'mfds_372:1': '망고 썰기', 'mfds_372:2': '망고소스 만들기', 'mfds_372:3': '호두 다지기',
  'mfds_372:4': '안심에 소스 바르기', 'mfds_372:5': '곁들임 채소 썰기', 'mfds_372:6': '곁들임 채소 볶기',
  'mfds_372:7': '안심 굽기', 'mfds_372:8': '망고소스 졸이기', 'mfds_372:9': '망고소스 뿌리기',
  'mfds_372:10': '레스팅',
};
const MIN_BLOCK = 68; // 1분짜리 단계도 세 줄이 보이는 높이

// 시각(분) → 세로 위치. 짧은 단계가 있는 구간만 늘려서 열끼리 시간이 어긋나지 않게 한다.
function timeScale(items: ScheduleItem[], total: number, pxPerMinute: number) {
  const times = [...new Set([0, total, ...items.flatMap(i => [i.start, i.end])])].sort((a, b) => a - b);
  const sizes = times.slice(1).map((t, i) => (t - times[i]) * pxPerMinute);
  for (const item of [...items].sort((a, b) => a.end - b.end)) {
    const from = times.indexOf(item.start), to = times.indexOf(item.end);
    const size = sizes.slice(from, to).reduce((a, b) => a + b, 0);
    if (to > from && size < MIN_BLOCK) sizes[to - 1] += MIN_BLOCK - size;
  }
  const offsets = sizes.reduce((acc, size) => [...acc, acc[acc.length - 1] + size], [0]);
  return (minute: number) => {
    const next = times.findIndex(t => t >= minute);
    if (next <= 0) return next === 0 ? 0 : offsets[offsets.length - 1];
    return offsets[next - 1] + (offsets[next] - offsets[next - 1]) * (minute - times[next - 1]) / (times[next] - times[next - 1]);
  };
}

export function CookingTimeline({ plan, recipes, burners, elapsed, done }: { plan: Schedule; recipes: Recipe[]; burners: number; elapsed: number; done: string[] }) {
  const { width } = useWindowDimensions();
  const [focused, setFocused] = useState<ScheduleItem | null>(null);
  const pxPerMinute = 14;
  const axisWidth = 38;
  const columns = [...Array.from({ length: burners }, (_, i) => i + 1), null];
  const lanes = columns.map(b => packLanes(plan.items.filter(s => s.burner === b)));
  const baseWidth = Math.max(74, Math.floor((Math.min(width, 720) - 32 - axisWidth) / lanes.reduce((sum, l) => sum + l.count, 0)));
  const widths = lanes.map(l => l.count * baseWidth);
  const totalWidth = axisWidth + widths.reduce((a, b) => a + b, 0);
  const interval = plan.total_minutes > 90 ? 15 : 10;
  const ticks = Array.from({ length: Math.floor(plan.total_minutes / interval) + 1 }, (_, i) => i * interval);
  const y = timeScale(plan.items, plan.total_minutes, pxPerMinute);
  const height = Math.max(MIN_BLOCK, y(plan.total_minutes));
  return <View style={ui.section}>
    <Text style={ui.muted}>{recipes.map(r => r.title).join(' · ')} / 본 조리 예상 {plan.total_minutes}분</Text>
    <Text style={ui.muted}>계획 기준 시간표 · 단계를 누르면 상세 정보를 확인할 수 있습니다.</Text>
    <ScrollView horizontal showsHorizontalScrollIndicator>
      <View style={{ width: totalWidth }}>
        <View style={[ui.row, { gap: 0, borderBottomWidth: 1, borderColor: palette.line }]}>
          <View style={{ width: axisWidth }} />
          {columns.map((col, i) => <Text key={col ?? 'none'} style={[ui.muted, { width: widths[i], textAlign: 'center', paddingVertical: 8 }]}>{col == null ? '불 없이' : `화구 ${col}`}</Text>)}
        </View>
        <View style={{ height, position: 'relative', flexDirection: 'row' }}>
          {ticks.map(tick => <View pointerEvents="none" key={tick} style={{ position: 'absolute', top: y(tick), left: 0, right: 0, borderTopWidth: StyleSheet.hairlineWidth, borderColor: palette.line }}><Text style={[ui.muted, { width: axisWidth }]}>{tick}분</Text></View>)}
          <View style={{ width: axisWidth }} />
          {lanes.map((packed, col) => <View key={col} style={{ width: widths[col], height, borderLeftWidth: StyleSheet.hairlineWidth, borderColor: palette.line }}>
            {packed.lanes.map(({ item, lane }) => <Pressable key={stepKey(item)} accessibilityRole="button" accessibilityLabel={`${recipeName(recipes, item.recipe_id)} ${item.description} ${item.start}분부터 ${item.end}분까지`} onPress={() => setFocused(item)} style={{ position: 'absolute', top: y(item.start) + 1, left: lane * baseWidth + 2, width: baseWidth - 4, height: Math.max(1, y(item.end) - y(item.start) - 2), padding: 4, backgroundColor: done.includes(stepKey(item)) ? palette.timelineDone : recipes[0]?.id === item.recipe_id ? palette.timelineFirst : palette.timelineSecond, overflow: 'hidden', borderWidth: 1, borderColor: palette.line }}>
              <Text numberOfLines={Math.max(1, Math.floor((y(item.end) - y(item.start) - 10) / 19))} style={{ fontFamily: Fonts.body, fontSize: 15, lineHeight: 19, color: palette.ink }}>{SHORT[stepKey(item)] ?? item.description}</Text>
            </Pressable>)}
          </View>)}
          {elapsed >= 0 && <View pointerEvents="none" style={{ position: 'absolute', top: Math.min(height - 1, y(elapsed / 60)), left: axisWidth, right: 0, height: 2, backgroundColor: palette.primary }} />}
        </View>
      </View>
    </ScrollView>
    {focused ? <View style={[ui.section, { borderTopWidth: 1, borderColor: palette.line, paddingTop: 12 }]}>
      <Text style={ui.heading}>{focused.description}</Text>
      <Text style={ui.text}>{recipeName(recipes, focused.recipe_id)} · {focused.burner == null ? '불 없이' : `화구 ${focused.burner}`} · {focused.start}~{focused.end}분</Text>
      {stepMeta(recipes, focused)?.cookware ? <Text style={ui.muted}>{stepMeta(recipes, focused)?.cookware}</Text> : null}
      <Text style={ui.muted}>{focused.needs_hands ? '직접 작업' : '대기 가능'} · {stepMeta(recipes, focused)?.minutes_estimated === false ? '원문 시간' : '예상 시간'}</Text>
      <Action label="상세 닫기" onPress={() => setFocused(null)} />
    </View> : null}
  </View>;
}
