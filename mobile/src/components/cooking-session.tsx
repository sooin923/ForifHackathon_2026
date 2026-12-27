import { useEffect, useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { Action, Heading, palette, Screen, ui } from './primitives';
import { Fonts } from '@/constants/theme';
import { CookingTimeline } from './cooking-timeline';
import { duration, prepTotal, readySteps, recipeName, stepKey, stepMeta, timeLabel, type ActiveSteps } from '@/lib/cooking';
import type { Recipe, Schedule, ScheduleItem } from '@/lib/api';

export function CookingSession({ plan, recipes, burners, onClose }: { plan: Schedule; recipes: Recipe[]; burners: number; onClose: () => void }) {
  const [phase, setPhase] = useState<'prep' | 'cooking' | 'done'>('prep');
  const [timeline, setTimeline] = useState(false);
  const [confirmExit, setConfirmExit] = useState(false);
  const [prepDone, setPrepDone] = useState<string[]>([]);
  const [active, setActive] = useState<ActiveSteps>({});
  const [done, setDone] = useState<string[]>([]);
  const [started, setStarted] = useState<number | null>(null);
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
    return <View key={stepKey(s)} style={[styles.task, large && { backgroundColor: palette.surface }]}>
      <Text style={ui.muted}>{recipeName(recipes, s.recipe_id)}</Text>
      <Text style={large ? ui.title : ui.heading}>{s.description}</Text>
      <Text style={ui.muted}>{s.burner == null ? '불 없이' : `화구 ${s.burner}`}{meta?.cookware ? ` · ${meta.cookware}` : ''} · {meta?.minutes_estimated === false ? '원문' : '예상'} {duration(s)}분</Text>
      <Text style={{ color: palette.primary, fontFamily: Fonts.body, fontSize: large ? 36 : 25, fontVariant: ['tabular-nums'] }}>{timeLabel(left)}</Text>
      {isRunning && !large ? <View style={styles.track}><View style={[styles.progress, { width: `${Math.min(100, Math.max(0, 100 * (1 - left / (duration(s) * 60))))}%` }]} /></View> : null}
      {isRunning && left === 0 ? <Text style={ui.muted}>예상 시간 경과 · 실제 완료 상태를 확인해 주세요.</Text> : null}
      {!isRunning && meta?.continuous_from != null ? <Text style={ui.muted}>앞 단계와 같은 화구에서 바로 이어서 진행</Text> : null}
      <Action primary={large} label={isRunning ? '다 했어요' : '시작'} onPress={() => isRunning ? finish(s) : begin(s)} />
    </View>;
  }

  return <Modal visible animationType="slide" onRequestClose={requestClose}>
    {timeline ? <Screen safeBottom title="전체 순서" footer={<Action label="돌아가기" onPress={() => setTimeline(false)} />}>
      <CookingTimeline plan={plan} recipes={recipes} burners={burners} elapsed={started == null ? -1 : elapsed} done={done} />
    </Screen> : phase === 'prep' ? <Screen safeBottom title="먼저 손질하기" footer={<>
      <Action primary label="손질 끝, 조리 시작" disabled={!allPrepDone} onPress={startCooking} />
      <Action label="돌아가기" onPress={onClose} />
    </>}>
      <Text style={ui.muted}>준비 약 {prepTotal(plan.prep)}분 · 불 켜기 전에 끝내요</Text>
      {!plan.prep.length ? <Text style={ui.text}>별도의 사전 준비 작업이 없습니다.</Text> : null}
      {recipes.map(recipe => {
        const prep = plan.prep.filter(s => s.recipe_id === recipe.id);
        if (!prep.length) return null;
        return <View key={recipe.id} style={ui.section}>
          <Heading>{recipe.title}</Heading>
          {prep.map(s => {
            const key = stepKey(s), checked = prepDone.includes(key);
            const deps = stepMeta(recipes, s)?.depends_on ?? [];
            const blocked = !checked && deps.some(d => !prepDone.includes(`${s.recipe_id}:${d}`));
            const requiredByChecked = checked && prep.some(p => prepDone.includes(stepKey(p)) && (stepMeta(recipes, p)?.depends_on ?? []).includes(s.step_no));
            return <Pressable key={key} accessibilityRole="checkbox" accessibilityState={{ checked, disabled: blocked || requiredByChecked }} disabled={blocked || requiredByChecked} onPress={() => setPrepDone(prev => checked ? prev.filter(k => k !== key) : [...prev, key])} style={[ui.row, ui.line, (blocked || requiredByChecked) && { opacity: 0.55 }]}>
              <View style={[styles.check, checked && { backgroundColor: palette.primary }]}>{checked ? <Text style={{ color: palette.white }}>✓</Text> : null}</View>
              <View style={{ flex: 1 }}><Text style={[ui.text, checked && { textDecorationLine: 'line-through' }]}>{s.description}</Text><Text style={ui.muted}>{stepMeta(recipes, s)?.minutes_estimated === false ? '' : '예상 '}{s.minutes}분</Text></View>
            </Pressable>;
          })}
        </View>;
      })}
      <Text style={ui.text}>손질 후 조리 약 {plan.total_minutes}분 · 화구 {burners}개</Text>
      <Action label="전체 순서 보기" onPress={() => setTimeline(true)} />
    </Screen> : phase === 'done' ? <Screen safeBottom title="조리 완료" footer={<Action primary label="요리하기로 돌아가기" onPress={onClose} />}>
      <Text style={ui.text}>{recipes.map(r => r.title).join(', ')}의 모든 단계를 완료했습니다.</Text>
      <Text style={ui.muted}>실제 본 조리 시간 {timeLabel(elapsed)}</Text>
      <Action label="전체 순서 보기" onPress={() => setTimeline(true)} />
    </Screen> : <Screen safeBottom title="조리 중" footer={<>
      <Action label="전체 순서 보기" onPress={() => setTimeline(true)} />
      {!confirmExit ? <Action label="조리 종료" onPress={() => setConfirmExit(true)} /> : <View style={ui.section}>
        <Text style={ui.text}>진행 기록을 종료할까요? 사용 중인 화구를 확인해 주세요.</Text>
        <View style={ui.wrap}><Action label="계속 조리" onPress={() => setConfirmExit(false)} /><Action label="종료" onPress={onClose} /></View>
      </View>}
    </>}>
      <Text style={ui.muted}>{timeLabel(elapsed)} 지남 · 계획 기준 {timeLabel(remaining)} 남음</Text>
      <Heading>지금 할 일</Heading>
      {current ? task(current, true) : <Text style={ui.muted}>{running.length ? '진행 중인 작업을 확인해 주세요.' : '다음 작업 시작 시간까지 기다려 주세요.'}</Text>}
      {passive.filter(s => s.burner != null).length ? <View style={ui.section}>
        <Heading>불 위에서 되는 중</Heading>
        {passive.filter(s => s.burner != null).map(s => task(s))}
        <Text style={ui.muted}>가열 중에는 자리를 비우지 마세요.</Text>
      </View> : null}
      {passive.filter(s => s.burner == null).length ? <View style={ui.section}><Heading>기다리는 중</Heading>{passive.filter(s => s.burner == null).map(s => task(s))}</View> : null}
      <View style={ui.section}>
        <Heading>다음</Heading>
        {next.length ? next.map(s => <View key={stepKey(s)} style={[ui.line, ui.row]}><View style={{ flex: 1 }}><Text style={ui.text}>{s.description}</Text><Text style={ui.muted}>{recipeName(recipes, s.recipe_id)} · 시작 가능</Text></View><Action label="시작" onPress={() => begin(s)} /></View>) : pending.length ? <View style={ui.line}><Text style={ui.text}>{pending[0].description}</Text><Text style={ui.muted}>{recipeName(recipes, pending[0].recipe_id)} · 계획상 {pending[0].start}분부터, 선행 작업 완료 후</Text></View> : <Text style={ui.muted}>남은 대기 작업이 없습니다.</Text>}
      </View>
    </Screen>}
  </Modal>;
}

const styles = StyleSheet.create({
  task: { padding: 12, gap: 8, borderWidth: 1, borderColor: palette.line, backgroundColor: palette.background, borderRadius: 6 },
  check: { width: 23, height: 23, borderWidth: 1, borderColor: palette.ink, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  track: { height: 5, backgroundColor: palette.line, borderRadius: 4, overflow: 'hidden' },
  progress: { height: 5, backgroundColor: palette.secondary },
});
