const { copyFileSync } = require('node:fs');
const { resolve } = require('node:path');
const mobile = resolve(__dirname, '..');
copyFileSync(resolve(mobile, '../data/foods.json'), resolve(mobile, 'assets/foods.json'));
copyFileSync(resolve(mobile, '../data/synonyms.json'), resolve(mobile, 'assets/food-synonyms.json'));
console.log('Food catalog synchronized.');
