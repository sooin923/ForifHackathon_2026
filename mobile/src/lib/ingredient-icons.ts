import { foods } from './catalog';
import { createIngredientIconResolver, type IconMapping } from './ingredient-icon-resolver';

const synonyms: { synonym: string; food_id: number }[] = require('../../assets/food-synonyms.json');
const mappings: IconMapping[] = require('../../assets/ingredient-icon-map.json');
const manifest: { version: string; icons: string[] } = require('../../assets/ingredient-icon-manifest.json');

export const resolveIngredientIcon = createIngredientIconResolver(foods, synonyms, mappings, manifest.icons);

// Pin the catalog's release, rather than using a changing latest URL.
const baseUrl = `https://cdn.jsdelivr.net/npm/@ingredient-icons/core@${manifest.version}/icons/webp/128/`;
export const ingredientIconUrl = (iconId: string) => `${baseUrl}${encodeURIComponent(iconId)}.webp`;
