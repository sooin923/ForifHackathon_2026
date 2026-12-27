import { useState } from 'react';
import { Image, Linking, Text, View } from 'react-native';
import { Action, Heading, palette, ui } from './primitives';
import { IngredientIcon } from './ingredient-icon';
import { canSchedule, type Recipe, type RecipeSummary } from '@/lib/api';

export function RecipeImage({ uri, size }: { uri?: string | null; size?: number }) {
  const [failed, setFailed] = useState(false);
  if (!uri || failed) return null;
  return <Image source={{ uri }} onError={() => setFailed(true)} resizeMode="cover" style={size ? { width: size, height: size, borderRadius: 4 } : { width: '100%', aspectRatio: 1.65, borderRadius: 4 }} />;
}

export function RecipeListEntry({ recipe, onPress }: { recipe: RecipeSummary; onPress: () => void }) {
  return <View style={[ui.row, ui.line]}>
    <RecipeImage key={recipe.image_url ?? ''} uri={recipe.image_url} size={68}/>
    <View style={{ flex: 1, gap: 4 }}>
      <Text style={ui.text}>{recipe.title}</Text>
      {recipe.cooking_time != null ? <Text style={ui.muted}>{recipe.cooking_time}분</Text> : null}
      {recipe.ingredients ? <Text style={ui.muted}>보유 {recipe.ingredients.filter(i => i.in_fridge).length}/{recipe.ingredients.length}종</Text> : null}
    </View>
    <Action label="보기" onPress={onPress} />
  </View>;
}

export function RecipeContent({ recipe }: { recipe: Recipe }) {
  const [linkError, setLinkError] = useState('');
  const missing = recipe.ingredients.filter(i => !i.in_fridge);
  return <>
    <RecipeImage key={recipe.image_url ?? ''} uri={recipe.image_url} />
    <Text style={ui.title}>{recipe.title}</Text>
    <Text style={ui.muted}>{[recipe.servings != null ? `${recipe.servings}인분` : recipe.servings_raw, recipe.cooking_time != null ? `${recipe.cooking_time}분` : recipe.cooking_time_raw, recipe.difficulty].filter(Boolean).join(' · ') || '인분 및 조리시간 미확인'}</Text>
    <View style={ui.section}>
      <Heading>필요 재료</Heading>
      <Text style={ui.muted}>보유 {recipe.ingredients.length - missing.length}종 / 미보유·미확인 {missing.length}종 (수량 제외)</Text>
      {recipe.ingredients.length ? recipe.ingredients.map((i, idx) => <View key={idx} style={[ui.row, ui.line]}>
        <IngredientIcon foodId={i.food_id} name={i.name} size={36} />
        <Text style={[ui.text, { flex: 1 }]}>{i.name}{i.amount ? `  ${i.amount}` : '  분량 미확인'}</Text>
        <Text style={[ui.muted, !i.in_fridge && { color: palette.error }]}>{i.in_fridge ? '보유' : i.food_id == null ? '미확인' : '부족'}</Text>
      </View>) : <Text style={ui.muted}>재료 정보가 없습니다.</Text>}
    </View>
    <View style={ui.section}>
      <Heading>조리 방법</Heading>
      {recipe.steps.length ? recipe.steps.map(step => <Text key={step.order_no} style={ui.text}>{step.order_no}. {step.description}</Text>) : <Text style={ui.muted}>조리 방법이 제공되지 않았습니다.</Text>}
      {recipe.schedule_steps.length > 0 ? <Text style={ui.muted}>{canSchedule(recipe) ? '조리 순서표 생성 가능' : '조리 순서표에 필요한 정보가 부족합니다.'}</Text> : null}
    </View>
    <View style={ui.section}>
      <Text style={ui.muted}>출처: {recipe.source === 'user' ? '내 레시피' : recipe.source === 'mfds' ? '식품의약품안전처' : recipe.source === 'mafra' ? '농림수산식품교육문화정보원' : recipe.source ?? '미확인'}</Text>
      {recipe.source_url && /^https?:\/\//i.test(recipe.source_url) ? <Action label="원본 보기" onPress={() => void Linking.openURL(recipe.source_url!).catch(() => setLinkError('원본 링크를 열지 못했습니다.'))} /> : null}
      {linkError ? <Text style={ui.muted}>{linkError}</Text> : null}
    </View>
  </>;
}
