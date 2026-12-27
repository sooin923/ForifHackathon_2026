import { Image } from 'expo-image';
import { useState } from 'react';
import { View } from 'react-native';
import { GENERIC_ICON } from '@/lib/ingredient-icon-resolver';
import { ingredientIconUrl, resolveIngredientIcon } from '@/lib/ingredient-icons';
import { localIngredientIcons } from '@/lib/ingredient-icon-assets';

type Props = { foodId?: number | null; name?: string | null; size?: number };

// Closest visual alternatives for the few official images not yet bundled.
// Used only while loading or after a network failure, never to change the food ID.
const offlineAlternative: Readonly<Record<string, string>> = {
  'pork-shoulder': 'pork', 'pork-tenderloin': 'pork-loin',
  'whole-chicken': 'chicken', sausage: 'charcuterie',
  'sweetened-condensed-milk': 'milk', 'oyster-sauce': 'sauces',
  'sweet-chilli-sauce': 'chili-paste', 'powdered-gelatin': 'gelatin-sheets',
  'sour-cream': 'cream', matcha: 'drinks', 'whole-wheat-flour': 'flour',
  'smoked-salmon': 'salmon', 'wholegrain-mustard': 'mustard',
};

export function IngredientIcon({ foodId, name, size = 44 }: Props) {
  const id = resolveIngredientIcon(foodId, name);
  return <IconImage key={id} id={id} size={size} />;
}

function IconImage({ id, size }: { id: string; size: number }) {
  const [attempt, setAttempt] = useState(0);
  const alternateId = offlineAlternative[id];
  const exactLocal = localIngredientIcons[id];
  const alternate = !exactLocal && alternateId ? localIngredientIcons[alternateId] : undefined;
  const generic = localIngredientIcons[GENERIC_ICON] ?? { uri: ingredientIconUrl(GENERIC_ICON) };
  const sources = [exactLocal ?? { uri: ingredientIconUrl(id) }, ...(alternate ? [alternate] : []), ...(id !== GENERIC_ICON ? [generic] : [])];
  const style = { width: size, height: size, flexShrink: 0 };
  if (attempt >= sources.length) return <View style={style} />;

  return <Image
    key={`${id}-${attempt}`}
    source={sources[attempt]}
    placeholder={attempt === 0 ? alternate : undefined}
    placeholderContentFit="contain"
    style={style}
    contentFit="contain"
    cachePolicy="memory-disk"
    accessible={false}
    onError={() => setAttempt(current => current + 1)}
  />;
}
