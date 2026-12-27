const { copyFileSync, readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const mobile = resolve(__dirname, '..');
copyFileSync(resolve(mobile, '../data/foods.json'), resolve(mobile, 'assets/foods.json'));
copyFileSync(resolve(mobile, '../data/synonyms.json'), resolve(mobile, 'assets/food-synonyms.json'));
console.log('Food catalog synchronized.');
const foods = JSON.parse(readFileSync(resolve(mobile, 'assets/foods.json'), 'utf8'));
const mappings = JSON.parse(readFileSync(resolve(mobile, 'assets/ingredient-icon-map.json'), 'utf8'));
const byId = new Map(mappings.map(row => [row.food_id, row]));
const needsMapping = foods.filter(food => byId.get(food.id)?.name !== food.name);
if (needsMapping.length) {
  console.warn(`${needsMapping.length} foods need ingredient-icon mapping review: ${needsMapping.map(f => `${f.id}:${f.name}`).join(', ')}`);
  console.warn('Until reviewed, those food IDs use the generic icon. Run npm run test:ingredient-icons.');
}
