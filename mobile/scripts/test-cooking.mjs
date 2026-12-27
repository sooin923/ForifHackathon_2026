import assert from 'node:assert/strict';
import test from 'node:test';
import { packLanes, plannedGap, readySteps, stepKey, timeLabel } from '../src/lib/cooking.ts';

const item = (recipe_id, step_no, start, end, burner, needs_hands = false) => ({ recipe_id, step_no, start, end, burner, needs_hands, description: `step ${step_no}` });
const a = item('a', 1, 0, 5, 1);
const b = item('a', 2, 5, 9, 1);
const c = item('b', 1, 0, 3, 2, true);
const d = item('b', 2, 3, 6, null, true);
const recipes = [
  { id: 'a', schedule_steps: [{ step_no: 1, depends_on: [], cookware: 'pot' }, { step_no: 2, depends_on: [1], cookware: 'pot', continuous_from: 1 }] },
  { id: 'b', schedule_steps: [{ step_no: 1, depends_on: [] }, { step_no: 2, depends_on: [1] }] },
];
const items = [a, c, d, b];
const keys = list => list.map(stepKey);

test('parallel work starts only when available', () => {
  assert.deepEqual(keys(readySteps(items, recipes, {}, [], 0)).sort(), ['a:1', 'b:1']);
  assert.deepEqual(keys(readySteps(items, recipes, { 'a:1': 0, 'b:1': 0 }, [], 600)), []);
});
test('elapsed time alone cannot complete dependencies; continuous steps may follow immediately', () => {
  assert.deepEqual(keys(readySteps(items, recipes, {}, ['a:1'], 180))[0], 'a:2');
  assert.ok(!keys(readySteps(items, recipes, { 'a:1': 0 }, ['b:1'], 1000)).includes('a:2'));
  assert.ok(keys(readySteps(items, recipes, { 'a:1': 0 }, ['b:1'], 180)).includes('b:2'));
});
test('finishing early opens the next step without waiting for the planned time', () => {
  assert.ok(keys(readySteps(items, recipes, { 'a:1': 0 }, ['b:1'], 10)).includes('b:2'));
  assert.deepEqual(keys(readySteps(items, recipes, { 'a:1': 0, 'b:1': 0 }, [], 10)), []);
  // 앞서 끝나기로 한 단계가 남아 있으면 기다리고, 아무것도 진행 중이 아니면 항상 할 일이 있다
  const late = item('b', 3, 6, 8, 2);
  assert.ok(!keys(readySteps([...items, late], recipes, { 'a:1': 0 }, ['b:1', 'b:2'], 10)).includes('b:3'));
  assert.ok(keys(readySteps([...items, late], recipes, {}, ['a:1', 'b:1', 'b:2'], 10)).includes('b:3'));
});
test('planned idle time before a step is reported', () => {
  assert.equal(plannedGap(items, d), 0);
  assert.equal(plannedGap([c, item('a', 9, 10, 12, 1)], item('a', 9, 10, 12, 1)), 7);
});
test('overlapping non-burner tasks have separate lanes', () => {
  const packed = packLanes([item('a', 3, 3, 7, null), item('b', 3, 4, 8, null), item('b', 4, 8, 9, null)]);
  assert.equal(packed.count, 2);
  assert.notEqual(packed.lanes[0].lane, packed.lanes[1].lane);
  assert.equal(packed.lanes[2].lane, 0);
});
test('timer format handles zero and overtime', () => {
  assert.equal(timeLabel(185), '3:05');
  assert.equal(timeLabel(-2), '0:00');
});
