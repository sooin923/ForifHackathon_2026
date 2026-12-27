import { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import { Action, Heading, palette, ui } from './primitives';
import { BrandIcon } from './brand-icon';
import { IngredientIcon } from './ingredient-icon';
import { canSchedule, type Recipe, type RecipeSummary } from '@/lib/api';

export function RecipeImage({ uri, size }: { uri?: string | null; size?: number }) {
  const [failed, setFailed] = useState(false);
  if (!uri || failed) {
    return size ? <View style={[styles.imageFallback, { width: size, height: size }]}><BrandIcon name="recipes" size={Math.round(size * 0.48)} color={palette.secondary}/></View> : null;
  }
  return <Image source={{ uri }} onError={() => setFailed(true)} contentFit="cover" cachePolicy="memory-disk" accessible={false}
    style={size ? { width: size, height: size, borderRadius: 16, flexShrink: 0 } : styles.detailImage} />;
}

export function RecipeListEntry({ recipe, onPress }: { recipe: RecipeSummary; onPress: () => void }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={`${recipe.title} 레시피 보기`} onPress={onPress}
    style={({ pressed }) => [styles.entry, pressed && { opacity: 0.7 }]}>
    <RecipeImage key={recipe.image_url ?? ''} uri={recipe.image_url} size={104}/>
    <View style={{ flex: 1, gap: 7, minWidth: 0 }}>
      <Text style={styles.entryTitle}>{recipe.title}</Text>
      {recipe.cooking_time != null ? <View style={styles.metaRow}><BrandIcon name="time" size={19}/><Text style={ui.muted}>{recipe.cooking_time}분</Text></View> : null}
      {recipe.ingredients ? <Text style={ui.muted}>보유 {recipe.ingredients.filter(i => i.in_fridge).length}/{recipe.ingredients.length}종</Text> : null}
    </View>
    <Text style={styles.chevron}>›</Text>
  </Pressable>;
}

export function RecipeContent({ recipe }: { recipe: Recipe }) {
  const [linkError, setLinkError] = useState('');
  const missing = recipe.ingredients.filter(i => !i.in_fridge);
  const servings = recipe.servings != null ? `${recipe.servings}인분` : recipe.servings_raw;
  const time = recipe.cooking_time != null ? `${recipe.cooking_time}분` : recipe.cooking_time_raw;
  return <>
    <RecipeImage key={recipe.image_url ?? ''} uri={recipe.image_url} />
    <View style={{ gap: 12 }}>
      <Text accessibilityRole="header" style={ui.title}>{recipe.title}</Text>
      {servings || time || recipe.difficulty ? <View style={styles.metadata}>
        {time ? <View style={styles.metaRow}><BrandIcon name="time" size={25}/><Text style={ui.text}>{time}</Text></View> : null}
        {servings ? <View style={styles.metaRow}><BrandIcon name="servings" size={28}/><Text style={ui.text}>{servings}</Text></View> : null}
        {recipe.difficulty ? <Text style={ui.muted}>{recipe.difficulty}</Text> : null}
      </View> : <Text style={ui.muted}>인분 및 조리시간 미확인</Text>}
    </View>
    <View style={ui.section}>
      <Heading>필요 재료</Heading>
      <Text style={ui.muted}>보유 {recipe.ingredients.length - missing.length}종 / 미보유·미확인 {missing.length}종 (수량 제외)</Text>
      {recipe.ingredients.length ? <View style={ui.list}>{recipe.ingredients.map((i, idx) => <View key={idx} style={[ui.row, ui.line]}>
        <IngredientIcon foodId={i.food_id} name={i.name} size={42} />
        <View style={{ flex: 1, gap: 3 }}><Text style={ui.text}>{i.name}</Text><Text style={ui.muted}>{i.amount || '분량 미확인'}</Text></View>
        <Text style={[ui.muted, { color: i.in_fridge ? palette.primary : palette.error }]}>{i.in_fridge ? '보유' : i.food_id == null ? '미확인' : '부족'}</Text>
      </View>)}</View> : <Text style={ui.muted}>재료 정보가 없습니다.</Text>}
    </View>
    <View style={ui.section}>
      <Heading>조리 방법</Heading>
      {recipe.steps.length ? recipe.steps.map(step => <View key={step.order_no} style={styles.instruction}>
        <View style={styles.stepNumber}><Text style={[ui.text, { color: palette.primary }]}>{step.order_no}</Text></View>
        <Text style={[ui.text, { flex: 1, paddingTop: 4 }]}>{step.description}</Text>
      </View>) : <Text style={ui.muted}>조리 방법이 제공되지 않았습니다.</Text>}
      {recipe.schedule_steps.length > 0 ? <Text style={ui.muted}>{canSchedule(recipe) ? '조리 순서표 생성 가능' : '조리 순서표에 필요한 정보가 부족합니다.'}</Text> : null}
    </View>
    <View style={ui.section}>
      <Text style={ui.muted}>출처: {recipe.source === 'user' ? '내 레시피' : recipe.source === 'mfds' ? '식품의약품안전처' : recipe.source === 'mafra' ? '농림수산식품교육문화정보원' : recipe.source ?? '미확인'}</Text>
      {recipe.source_url && /^https?:\/\//i.test(recipe.source_url) ? <Action label="원본 보기" onPress={() => void Linking.openURL(recipe.source_url!).catch(() => setLinkError('원본 링크를 열지 못했습니다.'))} /> : null}
      {linkError ? <Text style={ui.muted}>{linkError}</Text> : null}
    </View>
  </>;
}
const styles = StyleSheet.create({
  detailImage: { width: '100%', aspectRatio: 1.4, borderRadius: 24, backgroundColor: palette.surface },
  imageFallback: { borderRadius: 16, flexShrink: 0, alignItems: 'center', justifyContent: 'center', backgroundColor: palette.surface },
  entry: { flexDirection: 'row', alignItems: 'center', gap: 13, paddingVertical: 13, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: palette.line },
  entryTitle: { ...ui.text, fontSize: 17, lineHeight: 25, color: palette.primary },
  metaRow: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  chevron: { fontSize: 26, color: palette.muted, lineHeight: 32 },
  metadata: { flexDirection: 'row', flexWrap: 'wrap', gap: 16, alignItems: 'center', backgroundColor: palette.surface, borderRadius: 20, paddingVertical: 10, paddingHorizontal: 14 },
  instruction: { flexDirection: 'row', alignItems: 'flex-start', gap: 12 },
  stepNumber: { width: 32, height: 32, borderRadius: 16, backgroundColor: palette.sage, alignItems: 'center', justifyContent: 'center' },
});