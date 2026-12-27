import { useFocusEffect } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Action, Field, Heading, palette, Screen, Status, ui } from '@/components/primitives';
import { IngredientIcon } from '@/components/ingredient-icon';
import { BrandIcon } from '@/components/brand-icon';
import { api, errorMessage, type Ingredient } from '@/lib/api';
import { findFoods, foods } from '@/lib/catalog';

const PAGE_SIZE = 48;

export default function FridgeScreen() {
  const { width } = useWindowDimensions();
  const [ingredients, setIngredients] = useState<Ingredient[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [selected, setSelected] = useState<number[]>([]);
  const [amounts, setAmounts] = useState<Record<number, string>>({});
  const [manual, setManual] = useState('');
  const [manualAmount, setManualAmount] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setIngredients(await api.ingredients()); } catch (e) { setError(errorMessage(e)); }
    finally { setLoading(false); }
  }, []);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  const matches = useMemo(() => findFoods(query), [query]);
  const have = useMemo(() => new Set(ingredients.map(i => i.food_id)), [ingredients]);

  async function addSelected() {
    if (!selected.length || busy) return;
    setBusy(true); setActionError('');
    const failed: string[] = [];
    for (const id of selected) {
      const food = foods.find(f => f.id === id);
      if (!food) continue;
      try {
        await api.addIngredient(food.name, amounts[id]);
        setSelected(prev => prev.filter(x => x !== id));
        setAmounts(prev => { const copy = { ...prev }; delete copy[id]; return copy; });
      } catch (e) { failed.push(`${food.name}: ${errorMessage(e)}`); }
    }
    await load();
    if (failed.length) setActionError(failed.join('\n'));
    else setAdding(false);
    setBusy(false);
  }

  async function addManual() {
    if (!manual.trim() || busy) return;
    setBusy(true); setActionError('');
    try { await api.addIngredient(manual.trim(), manualAmount); setManual(''); setManualAmount(''); await load(); }
    catch (e) { setActionError(errorMessage(e)); }
    finally { setBusy(false); }
  }

  async function remove(id: number) {
    if (busy) return;
    setBusy(true); setActionError('');
    try { await api.deleteIngredient(id); setIngredients(prev => prev.filter(i => i.id !== id)); }
    catch (e) { setActionError(errorMessage(e)); }
    finally { setBusy(false); }
  }

  if (adding) return <Screen title="식재료 추가" photo="add" footer={<Action primary label={`${selected.length}개 등록`} disabled={!selected.length || busy} onPress={() => void addSelected()} />}>
    <Action quiet compact style={{ alignSelf: 'flex-start' }} label="‹  냉장고로 돌아가기" disabled={busy} onPress={() => setAdding(false)} />
    <Field placeholder="식재료 검색" accessibilityLabel="식재료 검색" value={query} onChangeText={v => { setQuery(v); setLimit(PAGE_SIZE); }} />
    <Status error={actionError} />
    {selected.length > 0 ? <View style={ui.panel}>
      <Heading>선택한 재료 ({selected.length})</Heading>
      {selected.map(id => <View key={id} style={ui.row}>
        <IngredientIcon foodId={id} size={36} />
        <Text style={[ui.text, { flex: 1 }]}>{foods.find(f => f.id === id)?.name}</Text>
        <Field style={{ flex: 1, minWidth: 84 }} placeholder="수량 (선택)" value={amounts[id] ?? ''} onChangeText={amount => setAmounts(prev => ({ ...prev, [id]: amount }))} editable={!busy} />
        <Action quiet compact label="취소" disabled={busy} onPress={() => setSelected(prev => prev.filter(x => x !== id))} />
      </View>)}
    </View> : null}
    <View style={styles.catalogGrid}>
      {matches.slice(0, limit).map(f => {
        const registered = have.has(f.id);
        const checked = selected.includes(f.id);
        return <Pressable key={f.id}
          accessibilityRole="button"
          accessibilityLabel={`${f.name}, ${registered ? '등록됨' : checked ? '선택 해제' : '선택'}`}
          accessibilityState={{ selected: checked, disabled: busy || registered }}
          disabled={busy || registered}
          onPress={() => setSelected(prev => prev.includes(f.id) ? prev.filter(id => id !== f.id) : [...prev, f.id])}
          style={({ pressed }) => [styles.catalogTile, width >= 540 ? styles.catalogTileWide : styles.catalogTileNarrow, checked && styles.catalogTileSelected, registered && styles.catalogTileRegistered, pressed && { opacity: 0.72 }]}>
          <IngredientIcon foodId={f.id} name={f.name} size={58} />
          <Text numberOfLines={2} style={[ui.text, styles.catalogName]}>{f.name}</Text>
          <Text style={[ui.muted, checked && styles.catalogSelection]}>{registered ? '등록됨' : checked ? '✓ 선택됨' : '+'}</Text>
        </Pressable>;
      })}
    </View>
    {matches.length === 0 ? <Text style={ui.muted}>검색 결과가 없습니다.</Text> : null}
    {matches.length > limit ? <Action label="더 보기" onPress={() => setLimit(v => v + PAGE_SIZE)} /> : null}
    <View style={ui.panel}>
      <Heading>직접 등록</Heading>
      <Field placeholder="재료 이름" value={manual} onChangeText={setManual} editable={!busy} />
      <Field placeholder="수량 (선택)" value={manualAmount} onChangeText={setManualAmount} editable={!busy} />
      <Action label="등록" disabled={!manual.trim() || busy} onPress={() => void addManual()} />
    </View>
  </Screen>;

  return <Screen title="냉장고" photo="fridge" subtitle={loading || error ? undefined : `식재료 ${ingredients.length}종 보관 중`}>
    <Action primary label="식재료 추가" icon={<BrandIcon name="addFood" size={30} />} disabled={loading || !!error || busy} onPress={() => { setActionError(''); setAdding(true); }} />
    <Status loading={loading} error={error} retry={() => void load()} empty={!ingredients.length ? '등록된 식재료가 없습니다.' : undefined} />
    <Status error={actionError} />
    {!error && ingredients.length > 0 ? <View style={ui.list}>{ingredients.map(i => <View key={i.id} style={[ui.row, ui.line, styles.ingredientRow]}>
      <IngredientIcon foodId={i.food_id} name={i.name} size={52} />
      <View style={{ flex: 1 }}><Text style={ui.text}>{i.name}</Text>{i.amount ? <Text style={ui.muted}>{i.amount}</Text> : null}</View>
      <Action compact quiet label="삭제" disabled={busy || loading} onPress={() => void remove(i.id)} />
    </View>)}</View> : null}
  </Screen>;
}

const styles = StyleSheet.create({
  ingredientRow: { minHeight: 74, gap: 12 },
  catalogGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  catalogTile: { minHeight: 132, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 5, paddingVertical: 10, gap: 3, backgroundColor: palette.white, borderWidth: 1, borderRadius: 18, borderColor: palette.line },
  catalogTileNarrow: { flexBasis: '31%' },
  catalogTileWide: { flexBasis: '23.5%' },
  catalogTileSelected: { borderColor: palette.primary, backgroundColor: palette.surface },
  catalogTileRegistered: { opacity: 0.58 },
  catalogName: { textAlign: 'center', lineHeight: 20 },
  catalogSelection: { color: palette.primary },
});
