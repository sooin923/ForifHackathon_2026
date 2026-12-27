export type IconMatch = 'direct' | 'related' | 'family';
export type IconMapping = { food_id: number; name: string; icon_id: string; match: IconMatch };
type Food = { id: number; name: string };
type Synonym = { food_id: number; synonym: string };

export const GENERIC_ICON = 'generic';

const normalizeName = (name: string) => name.normalize('NFKC').toLowerCase().replace(/\s+/g, '');

// Exact canonical IDs are authoritative. Names are only a fallback for entries
// with no known ID, e.g. manually entered ingredients or unmatched recipes.
export function createIngredientIconResolver(
  foods: Food[], synonyms: Synonym[], mappings: IconMapping[], availableIcons: string[],
) {
  const available = new Set(availableIcons);
  const catalog = new Map(foods.map(food => [food.id, food]));
  const byId = new Map(mappings.filter(mapping =>
    catalog.get(mapping.food_id)?.name === mapping.name && available.has(mapping.icon_id),
  ).map(mapping => [mapping.food_id, mapping.icon_id]));

  function indexNames(entries: { name: string; id: number }[]) {
    const index = new Map<string, Set<number>>();
    for (const entry of entries) {
      const key = normalizeName(entry.name);
      if (!key || !catalog.has(entry.id)) continue;
      const set = index.get(key) ?? new Set<number>();
      set.add(entry.id);
      index.set(key, set);
    }
    return index;
  }
  const canonical = indexNames(foods);
  const aliases = indexNames(synonyms.map(s => ({ name: s.synonym, id: s.food_id })));

  return (foodId: number | null | undefined, name?: string | null): string => {
    if (foodId != null && catalog.has(foodId)) return byId.get(foodId) ?? GENERIC_ICON;
    if (!name) return GENERIC_ICON;
    const key = normalizeName(name);
    const candidates = canonical.get(key) ?? aliases.get(key);
    // Never guess from partial or ambiguous names.
    if (candidates?.size !== 1) return GENERIC_ICON;
    const [id] = candidates;
    return byId.get(id) ?? GENERIC_ICON;
  };
}
