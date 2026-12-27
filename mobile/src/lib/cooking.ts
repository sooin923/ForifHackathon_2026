import type { PrepItem, Recipe, ScheduleItem, ScheduleStep } from './api';

export const stepKey = (s: Pick<ScheduleItem, 'recipe_id' | 'step_no'>) => `${s.recipe_id}:${s.step_no}`;
export const stepMeta = (recipes: Recipe[], item: Pick<ScheduleItem, 'recipe_id' | 'step_no'>): ScheduleStep | undefined => recipes.find(r => r.id === item.recipe_id)?.schedule_steps.find(s => s.step_no === item.step_no);
export const recipeName = (recipes: Recipe[], id: string) => recipes.find(r => r.id === id)?.title ?? id;
export const duration = (s: ScheduleItem) => s.end - s.start;
export const timeLabel = (seconds: number) => `${Math.floor(Math.max(0, seconds) / 60)}:${String(Math.max(0, seconds) % 60).padStart(2, '0')}`;
export type ActiveSteps = Record<string, number>; // actual start timestamp in ms

export function prepTotal(prep: PrepItem[]) { return prep.reduce((sum, item) => sum + item.minutes, 0); }

// Keep the server's planned order and allocated resources. Completion always needs user confirmation.
export function readySteps(items: ScheduleItem[], recipes: Recipe[], active: ActiveSteps, done: string[], elapsed: number): ScheduleItem[] {
  const complete = new Set(done);
  const running = items.filter(s => active[stepKey(s)] !== undefined && !complete.has(stepKey(s)));
  const ordered = [...items].sort((a, b) => a.start - b.start || a.end - b.end);
  const ready = ordered.filter((s, index) => {
    const key = stepKey(s);
    if (complete.has(key) || active[key] !== undefined) return false;
    const meta = stepMeta(recipes, s);
    const deps = meta?.depends_on ?? [];
    if (!deps.every(d => complete.has(`${s.recipe_id}:${d}`))) return false;
    const continuous = meta?.continuous_from;
    if (s.start * 60 > elapsed && (continuous == null || !complete.has(`${s.recipe_id}:${continuous}`))) return false;
    const sameResource = (other: ScheduleItem) => (
      (s.burner != null && s.burner === other.burner) ||
      (s.needs_hands && other.needs_hands) ||
      (s.recipe_id === other.recipe_id && !!meta?.cookware && meta.cookware === stepMeta(recipes, other)?.cookware)
    );
    if (running.some(sameResource)) return false;
    if (ordered.slice(0, index).some(other => !complete.has(stepKey(other)) && sameResource(other))) return false;
    return true;
  });
  // A completed predecessor requiring immediate continuation takes priority.
  return ready.sort((a, b) => Number(stepMeta(recipes, b)?.continuous_from != null) - Number(stepMeta(recipes, a)?.continuous_from != null) || a.start - b.start);
}

// The no-burner column can contain concurrent steps. Assign non-overlapping sublanes.
export function packLanes(items: ScheduleItem[]) {
  const ends: number[] = [];
  const lanes = [...items].sort((a, b) => a.start - b.start || a.end - b.end).map(item => {
    let lane = ends.findIndex(end => end <= item.start);
    if (lane === -1) lane = ends.length;
    ends[lane] = item.end;
    return { item, lane };
  });
  return { lanes, count: Math.max(ends.length, 1) };
}
