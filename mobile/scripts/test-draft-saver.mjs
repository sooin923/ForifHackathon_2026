import assert from 'node:assert/strict';
import test from 'node:test';
import { setTimeout as wait } from 'node:timers/promises';
import { createDraftSaver } from '../src/lib/draft-saver.ts';

test('quick edits are sent once with the newest draft', async () => {
  const sent = [];
  const saver = createDraftSaver(async (id, draft) => { sent.push([id, draft]); }, 10);
  saver.change(1, 'a'); saver.change(1, 'b');
  await wait(40);
  assert.deepEqual(sent, [[1, 'b']]);
  await saver.flush();
  assert.equal(sent.length, 1);
});

test('requests never overlap, and flush waits for the one in flight', async () => {
  const log = [];
  const saver = createDraftSaver(async (_, draft) => { log.push(`start ${draft}`); await wait(20); log.push(`end ${draft}`); }, 1000);
  saver.change(1, 'a'); const first = saver.flush();
  await wait(5);
  saver.change(1, 'b'); await saver.flush(); await first;
  assert.deepEqual(log, ['start a', 'end a', 'start b', 'end b']);
});

test('a failed draft is kept for the next flush unless discarded', async () => {
  let offline = true;
  const sent = [];
  const saver = createDraftSaver(async (_, draft) => { if (offline) throw new Error('offline'); sent.push(draft); }, 1000);
  saver.change(1, 'a');
  await assert.rejects(saver.flush(), /offline/);
  offline = false;
  await saver.flush();
  assert.deepEqual(sent, ['a']);
  saver.change(1, 'b'); saver.discard(); await saver.flush();
  assert.deepEqual(sent, ['a']);
});
