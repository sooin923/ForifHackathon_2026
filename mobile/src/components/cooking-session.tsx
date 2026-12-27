import { useEffect, useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { Action, Heading, palette, Screen, ui } from './primitives';
import { Fonts } from '@/constants/theme';
import { CookingTimeline } from './cooking-timeline';
import { duration, plannedGap, prepTotal, readySteps, recipeName, stepKey, stepMeta, timeLabel, type ActiveSteps } from '@/lib/cooking';
import type { PrepMode, Recipe, Schedule, ScheduleItem } from '@/lib/api';

export function CookingSession({ plan, recipes, burners, prepMode, onClose }: { plan: Schedule; recipes: Recipe[]; burners: number; prepMode: PrepMode; onClose: () => void }) {
  const [phase, setPhase] = useState<'prep' | 'cooking' | 'done'>(prepMode === 'during' ? 'cooking' : 'prep');
  const [timeline, setTimeline] = useState(false);
  const [confirmExit, setConfirmExit] = useState(false);
  const [prepDone, setPrepDone] = useState<string[]>([]);
  const [active, setActive] = useState<ActiveSteps>({});
  const [done, setDone] = useState<string[]>([]);
  const [started, setStarted] = useState<number | null>(() => prepMode === 'during' ? Date.now() : null);
  const [now, setNow] = useState(Date.now());
  const elapsed = started == null ? 0 : Math.max(0, Math.floor((now - started) / 1000));

  useEffect(() => {
    if (phase !== 'cooking') return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [phase]);

  const running = plan.items.filter(s => active[stepKey(s)] !== undefined && !done.includes(stepKey(s)));
  const ready = readySteps(plan.items, recipes, active, done, elapsed);
  const hand = running.find(s => s.needs_hands);
  const current = hand ?? ready[0];
  const passive = running.filter(s => !s.needs_hands);
  const pending = plan.items.filter(s => !done.includes(stepKey(s)) && active[stepKey(s)] === undefined && stepKey(s) !== (current ? stepKey(current) : ''));
  const next = ready.filter(s => !current || stepKey(s) !== stepKey(current));
  const allPrepDone = prepDone.length === plan.prep.length;
  const remaining = Math.max(0, plan.total_minutes * 60 - elapsed);

  function startCooking() {
    if (!allPrepDone) return;
    const time = Date.now(); setStarted(time); setNow(time); setDone(prepDone);
    setPhase(plan.items.length ? 'cooking' : 'done');
  }
  function begin(s: ScheduleItem) {
    if (!ready.some(r => stepKey(r) === stepKey(s))) return;
    const time = Date.now(); setNow(time); setActive(prev => ({ ...prev, [stepKey(s)]: time }));
  }
  function finish(s: ScheduleItem) {
    if (active[stepKey(s)] === undefined || done.includes(stepKey(s))) return;
    const completed = [...done, stepKey(s)];
    setDone(completed);
    setActive(prev => { const next = { ...prev }; delete next[stepKey(s)]; return next; });
    if (plan.items.every(item => completed.includes(stepKey(item)))) { setNow(Date.now()); setPhase('done'); }
  }
  function requestClose() { if (timeline) setTimeline(false); else if (phase === 'cooking') setConfirmExit(true); else onClose(); }
  function countdown(s: ScheduleItem) {
    const startedAt = active[stepKey(s)];
    return startedAt === undefined ? duration(s) * 60 : Math.max(0, duration(s) * 60 - Math.floor((now - startedAt) / 1000));
  }
  function task(s: ScheduleItem, large = false) {
    const isRunning = active[stepKey(s)] !== undefined;
    const left = countdown(s);
    const meta = stepMeta(recipes, s);
    const gap = !isRunning && s.start * 60 > elapsed ? plannedGap(plan.items, s) : 0;
    const taskMuted = [ui.muted, large && { color: palette.surface }];
    return <View key={stepKey(s)} style={[styles.task, large && styles.currentTask]}>
      <View style={ui.row}>
        <Text style={[taskMuted, { flex: 1 }]}>{recipeName(recipes, s.recipe_id)}</Text>
        {!large ? <Text style={styles.smallTimer}>{timeLabel(left)}</Text> : null}
      </View>
      <Text style={[large ? ui.title : ui.heading, large && { color: palette.white }]}>{s.description}</Text>
      <Text style={taskMuted}>{s.burner == null ? '불 없이' : `화구 ${s.burner}`}{meta?.cookware ? ` · ${meta.cookware}` : ''} · {meta?.minutes_estimated === false ? '원문' : '예상'} {duration(s)}분</Text>
      {large ? <Text style={styles.largeTimer}>{timeLabel(left)}</Text> : null}
      {isRunning && !large ? <View style={styles.track}><View style={[styles.progress, { width: `${Math.min(100, Math.max(0, 100 * (1 - left / (duration(s) * 60))))}%` }]} /></View> : null}
      {isRunning && left === 0 ? <Text style={taskMuted}>예상 시간 경과 · 실제 완료 상태를 확인해 주세요.</Text> : null}
      {!isRunning && meta?.continuous_from != null ? <Text style={taskMuted}>앞 단계와 같은 화구에서 바로 이어서 진행</Text> : null}
      {gap > 0 ? <Text style={taskMuted}>계획에서는 앞 단계가 끝나고 {gap}분 뒤에 시작해요. 지금 시작하면 먼저 완성돼 식을 수 있어요.</Text> : null}
      <Action inverse label={isRunning ? '다 했어요' : '시작'} onPress={() => isRunning ? finish(s) : begin(s)} />
    </View>;
  }

  return <Modal visible animationType="slide" onRequestClose={requestClose}>
    {timeline ? <Screen safeBottom greenHeader title="전체 순서" footer={<Action label="돌아가기" onPress={() => setTimeline(false)} />}>
      <CookingTimeline plan={plan} recipes={recipes} burners={burners} prepMode={prepMode} elapsed={started == null ? -1 : elapsed} done={done} />
    </Screen> : phase === 'prep' ? <Screen safeBottom greenHeader title="먼저 손질하기" subtitle={`약 ${prepTotal(plan.prep)}분, 불 켜기 전에 끝내요`} footer={<>
      <Action primary label="손질 끝, 조리 시작" disabled={!allPrepDone} onPress={startCooking} />
      <Action quiet compact label="돌아가기" onPress={onClose} />
    </>}>
      {!plan.prep.length ? <Text style={ui.text}>별도의 사전 준비 작업이 없습니다.</Text> : null}
      {recipes.map((recipe, index) => {
        const prep = plan.prep.filter(s => s.recipe_id === recipe.id);
        if (!prep.length) return null;
        return <View key={recipe.id} style={[styles.prepGroup, index > 0 && { backgroundColor: palette.warmSurface }]}>
          <Text style={ui.heading}>{recipe.title}</Text>
          {prep.map(s => {
            const key = stepKey(s), checked = prepDone.includes(key);
            const deps = stepMeta(recipes, s)?.depends_on ?? [];
            const blocked = !checked && deps.some(d => !prepDone.includes(`${s.recipe_id}:${d}`));
            const requiredByChecked = checked && prep.some(p => prepDone.includes(stepKey(p)) && (stepMeta(recipes, p)?.depends_on ?? []).includes(s.step_no));
            return <Pressable key={key} accessibilityRole="checkbox" accessibilityState={{ checked, disabled: blocked || requiredByChecked }} disabled={blocked || requiredByChecked} onPress={() => setPrepDone(prev => checked ? prev.filter(k => k !== key) : [...prev, key])} style={[ui.row, styles.prepRow, (blocked || requiredByChecked) && { opacity: 0.55 }]}>
              <View style={[styles.check, checked && { backgroundColor: palette.primary }]}>{checked ? <Text style={{ color: palette.white }}>✓</Text> : null}</View>
              <View style={{ flex: 1 }}><Text style={[ui.text, checked && { textDecorationLine: 'line-through' }]}>{s.description}</Text><Text style={ui.muted}>{stepMeta(recipes, s)?.minutes_estimated === false ? '' : '예상 '}{s.minutes}분</Text></View>
            </Pressable>;
          })}
        </View>;
      })}
      <Text style={[ui.muted, { textAlign: 'center' }]}>손질 후 조리 약 {plan.total_minutes}분 · 화구 {burners}개</Text>
      <Action label="전체 순서 보기" onPress={() => setTimeline(true)} />
    </Screen> : phase === 'done' ? <Screen safeBottom greenHeader title="조리 완료" footer={<Action primary label="요리하기로 돌아가기" onPress={onClose} />}>
      <Text style={ui.text}>{recipes.map(r => r.title).join(', ')}의 모든 단계를 완료했습니다.</Text>
      <Text style={ui.muted}>실제 {prepMode === 'during' ? '손질과 조리' : '본 조리'} 시간 {timeLabel(elapsed)}</Text>
      <Action label="전체 순서 보기" onPress={() => setTimeline(true)} />
    </Screen> : <Screen safeBottom greenHeader title="조리 중" subtitle={`${timeLabel(elapsed)} 지남 · 계획 기준 ${timeLabel(remaining)} 남음`} footer={<>
      <Action label="전체 순서 보기" onPress={() => setTimeline(true)} />
      {!confirmExit ? <Action quiet compact label="조리 종료" onPress={() => setConfirmExit(true)} /> : <View style={ui.section}>
        <Text style={ui.text}>진행 기록을 종료할까요? 사용 중인 화구를 확인해 주세요.</Text>
        <View style={ui.wrap}><Action label="계속 조리" onPress={() => setConfirmExit(false)} /><Action label="종료" onPress={onClose} /></View>
      </View>}
    </>}>
      <Heading>지금 할 일</Heading>
      {current ? task(current, true) : <Text style={ui.muted}>{running.length ? '진행 중인 단계에서 ‘다 했어요’를 누르면 다음으로 넘어갑니다.' : '남은 작업이 없습니다.'}</Text>}
      {passive.filter(s => s.burner != null).length ? <View style={ui.section}>
        <Heading>불 위에서 되는 중</Heading>
        {passive.filter(s => s.burner != null).map(s => task(s))}
        <Text style={ui.muted}>가열 중에는 자리를 비우지 마세요.</Text>
      </View> : null}
      {passive.filter(s => s.burner == null).length ? <View style={ui.section}><Heading>기다리는 중</Heading>{passive.filter(s => s.burner == null).map(s => task(s))}</View> : null}
      <View style={ui.section}>
        <Heading>다음</Heading>
        {next.length ? next.map(s => <View key={stepKey(s)} style={[ui.line, ui.row]}><View style={{ flex: 1 }}><Text style={ui.text}>{s.description}</Text><Text style={ui.muted}>{recipeName(recipes, s.recipe_id)} · 시작 가능</Text></View><Action label="시작" onPress={() => begin(s)} /></View>) : pending.length ? <View style={ui.line}><Text style={ui.text}>{pending[0].description}</Text><Text style={ui.muted}>{recipeName(recipes, pending[0].recipe_id)} · 앞 단계를 완료하면 시작</Text></View> : <Text style={ui.muted}>남은 대기 작업이 없습니다.</Text>}
      </View>
    </Screen>}
  </Modal>;
}

const styles = StyleSheet.create({
  prepGroup: { padding: 16, gap: 10, backgroundColor: palette.timelineFirst, borderRadius: 22 },
  prepRow: { minHeight: 54, paddingVertical: 6, alignItems: 'flex-start' },
  task: { padding: 16, gap: 10, backgroundColor: palette.timelineFirst, borderRadius: 20 },
  currentTask: { backgroundColor: palette.primary, padding: 20, gap: 12 },
  largeTimer: { color: palette.white, fontFamily: Fonts.body, fontSize: 44, lineHeight: 56, fontVariant: ['tabular-nums'] },
  smallTimer: { color: palette.primary, fontFamily: Fonts.body, fontSize: 26, fontVariant: ['tabular-nums'] },
  check: { width: 25, height: 25, marginTop: 3, borderWidth: 1.5, borderColor: palette.primary, borderRadius: 13, alignItems: 'center', justifyContent: 'center' },
  track: { height: 7, backgroundColor: palette.white, borderRadius: 5, overflow: 'hidden' },
  progress: { height: 7, backgroundColor: palette.secondary },
});
