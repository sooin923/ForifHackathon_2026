import { Image } from 'expo-image';

const icons = {
  fridge: require('../../assets/icons/fridge.svg'),
  fridgeLight: require('../../assets/icons/fridge-sage.svg'),
  recipes: require('../../assets/icons/recipes.svg'),
  recipesLight: require('../../assets/icons/recipes-sage.svg'),
  cook: require('../../assets/icons/from-scratch.svg'),
  cookLight: require('../../assets/icons/from-scratch-sage.svg'),
  addFood: require('../../assets/icons/add-food-sage.svg'),
  time: require('../../assets/icons/prep-time-olive.svg'),
  servings: require('../../assets/icons/serving-size-olive.svg'),
  snacks: require('../../assets/icons/snacks.svg'),
} as const;

export type BrandIconName = keyof typeof icons;
export function BrandIcon({ name, size = 28, color }: { name: BrandIconName; size?: number; color?: string }) {
  return <Image source={icons[name]} style={{ width: size, height: size, flexShrink: 0, tintColor: color }} contentFit="contain" accessible={false} cachePolicy="memory-disk" />;
}
