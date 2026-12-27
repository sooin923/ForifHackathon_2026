import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import test from 'node:test';
import { createIngredientIconResolver, GENERIC_ICON } from '../src/lib/ingredient-icon-resolver.ts';

const json = name => JSON.parse(readFileSync(new URL(`../assets/${name}`, import.meta.url), 'utf8'));
const foods = json('foods.json');
const synonyms = json('food-synonyms.json');
const rows = json('ingredient-icon-map.json');
const manifest = json('ingredient-icon-manifest.json');
const resolveIcon = createIngredientIconResolver(foods, synonyms, rows, manifest.icons);

test('every current food has one mapping with a valid, existing manifest ID', () => {
  assert.equal(rows.length, foods.length);
  const map = new Map(rows.map(row => [row.food_id, row]));
  assert.equal(map.size, foods.length);
  for (const food of foods) {
    const mapping = map.get(food.id);
    assert.equal(mapping?.name, food.name, `stale mapping for ${food.id}`);
    assert.ok(manifest.icons.includes(mapping.icon_id), `${food.name}: invalid icon`);
    assert.ok(['direct', 'related', 'family'].includes(mapping.match));
    assert.equal(resolveIcon(food.id, food.name), mapping.icon_id);
  }
});

test('canonical IDs take precedence over aliases; unknown IDs use exact names', () => {
  assert.equal(resolveIcon(85, '감자'), 'carrot');
  assert.equal(resolveIcon(null, '  달걀 '), 'eggs');
  assert.equal(resolveIcon(null, '다진 마늘'), 'garlic-paste');
  assert.equal(resolveIcon(999999, '감자'), 'potato');
  assert.equal(resolveIcon(null, '토마토'), 'tomato');
  assert.equal(resolveIcon(null, '방울토마토'), 'cherry-tomato');
  assert.equal(resolveIcon(null, '이름 모르는 식재료'), GENERIC_ICON);
  assert.equal(resolveIcon(null, '토마'), GENERIC_ICON);
});

test('stale mappings and ambiguous aliases cannot select an unrelated icon', () => {
  const resolve = createIngredientIconResolver(
    [{ id: 1, name: 'A' }, { id: 2, name: 'B' }],
    [{ food_id: 1, synonym: 'alias' }, { food_id: 2, synonym: 'alias' }],
    [{ food_id: 1, name: 'old name', icon_id: 'carrot', match: 'direct' }, { food_id: 2, name: 'B', icon_id: 'apple', match: 'direct' }],
    ['carrot', 'apple', GENERIC_ICON],
  );
  assert.equal(resolve(1, 'A'), GENERIC_ICON);
  assert.equal(resolve(undefined, 'alias'), GENERIC_ICON);
  assert.equal(resolve(2, 'A'), 'apple');
});

test('every generated static asset points to a real image file', () => {
  const registry = readFileSync(new URL('../src/lib/ingredient-icon-assets.ts', import.meta.url), 'utf8');
  const matches = [...registry.matchAll(/'([a-z0-9-]+)': require\('\.\.\/\.\.\/assets\/ingredient-icons\/([^']+)'\)/g)];
  for (const [, id, file] of matches) {
    assert.ok(manifest.icons.includes(id));
    const path = new URL(`../assets/ingredient-icons/${file}`, import.meta.url);
    assert.ok(existsSync(path), `missing image ${file}`);
    const bytes = readFileSync(path);
    if (file.endsWith('.png')) assert.equal(bytes.toString('hex', 0, 8), '89504e470d0a1a0a');
    else assert.equal(bytes.toString('ascii', 8, 12), 'WEBP');
  }
  assert.ok(matches.length > 0, 'No bundled images');
});
