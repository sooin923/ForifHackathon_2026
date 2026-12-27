import type { Food } from './api';

// Snapshots copied verbatim from the repo's data/foods.json and data/synonyms.json.
// Run npm run sync-catalog after the canonical files are updated.
export const foods: Food[] = require('../../assets/foods.json');
const synonyms: { synonym: string; food_id: number }[] = require('../../assets/food-synonyms.json');
export function findFoods(query: string) {
  const q = query.trim().toLowerCase();
  if (!q) return foods;
  const matches = new Set(synonyms.filter(s => s.synonym.toLowerCase().includes(q)).map(s => s.food_id));
  return foods.filter(f => f.name.toLowerCase().includes(q) || matches.has(f.id));
}
