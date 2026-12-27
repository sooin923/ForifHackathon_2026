import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Text, View } from 'react-native';
import { Action, Field, Heading, palette, Screen, Status, ui } from '@/components/primitives';
import { RecipeImage } from '@/components/recipe-content';
import { IngredientIcon } from '@/components/ingredient-icon';
import { CookingSession } from '@/components/cooking-session';
import { api, errorMessage, type Recipe, type RecipeSummary, type Schedule } from '@/lib/api';

type Session = { plan: Schedule; recipes: Recipe[]; burners: number };
const burnerLabel = (n: number) => n === 3 ? '3개 이상' : `${n}개`;

export default function CookScreen() {
  const [recipes, setRecipes] = useState<RecipeSummary[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [burners, setBurners] = useState(2);
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(24);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [details, setDetails] = useState<Recipe[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [scheduleError, setScheduleError] = useState('');
  const [session, setSession] = useState<Session | null>(null);
  const [comparison, setComparison] = useState<{ burners: number; minutes?: number; error?: string }[]>([]);
  const [comparing, setComparing] = useState(false);

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { const list = await api.recipes(); setRecipes(list); setSelected(prev => prev.filter(id => list.some(r => r.id === id && r.has_schedule))); }
    catch (e) { setError(errorMessage(e)); }
    finally { setLoading(false); setRevision(v => v + 1); }
  }, []);
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  useEffect(() => {
    let cancelled = false;
    setDetails([]); setDetailError('');
    if (!selected.length) { setDetailLoading(false); return; }
    setDetailLoading(true);
    Promise.all(selected.map(id => api.recipe(id))).then(r => { if (!cancelled) setDetails(r); }).catch(e => { if (!cancelled) setDetailError(errorMessage(e)); }).finally(() => { if (!cancelled) setDetailLoading(false); });
    return () => { cancelled = true; };
  }, [selected, revision]);
  const filtered = useMemo(() => recipes.filter(r => r.has_schedule && r.title.toLowerCase().includes(query.trim().toLowerCase())), [recipes, query]);
  const locked = busy || comparing;
  function select(id: string) {
    setScheduleError(''); setComparison([]);
    setSelected(prev => prev.includes(id) ? prev.filter(x => x !== id) : prev.length < 2 ? [...prev, id] : prev);
  }
  async function start() {
    if (!selected.length || locked || detailLoading || detailError) return;
    setBusy(true); setScheduleError('');
    try {
      const [fresh, plan] = await Promise.all([Promise.all(selected.map(id => api.recipe(id))), api.schedule(selected, burners)]);
      setSession({ plan, recipes: fresh, burners });
    } catch (e) { setScheduleError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  async function compare() {
    if (!selected.length || locked) return;
    setComparing(true); setComparison([]); setScheduleError('');
    try {
      for (const n of [1, 2, 3]) {
        try { const result = await api.schedule(selected, n); setComparison(p => [...p, { burners: n, minutes: result.total_minutes }]); }
        catch (e) { setComparison(p => [...p, { burners: n, error: errorMessage(e) }]); }
      }
    } finally { setComparing(false); }
  }

  return <>
    <Screen title="요리하기" footer={<Action primary label={busy ? '조리 순서 계산 중…' : '조리 시작'} disabled={locked || loading || !!error || !selected.length || detailLoading || !!detailError || details.length !== selected.length} onPress={() => void start()} />}>
      <View style={ui.section}>
        <Heading>화구 수</Heading>
        <View style={ui.wrap}>{[1, 2, 3].map(n => <Action key={n} label={burnerLabel(n)} selected={burners === n} disabled={locked} onPress={() => { setBurners(n); setScheduleError(''); }} />)}</View>
      </View>
      <View style={ui.section}>
        <Heading>선택한 메뉴 ({selected.length}/2)</Heading>
        {selected.length ? selected.map(id => <View key={id} style={ui.row}><Text style={[ui.text, { flex: 1 }]}>{recipes.find(r => r.id === id)?.title ?? id}</Text><Action label="선택 해제" disabled={locked} onPress={() => select(id)} /></View>) : <Text style={ui.muted}>조리할 메뉴를 최대 2개 선택해 주세요.</Text>}
        <Status loading={detailLoading} error={detailError} retry={() => setRevision(v => v + 1)} />
      </View>
      {details.length ? <View style={ui.section}>
        <Heading>필요 재료 확인</Heading>
        <Text style={ui.muted}>재료 보유 여부만 비교합니다. 충분한 수량인지 별도로 확인해 주세요.</Text>
        {details.map(r => <View key={r.id} style={ui.section}>
          <Text style={ui.heading}>{r.title}</Text>
          {r.ingredients.length ? r.ingredients.map((i, index) => <View key={index} style={ui.row}>
            <IngredientIcon foodId={i.food_id} name={i.name} size={36} />
            <Text style={[ui.text, { flex: 1 }]}>{i.name}{i.amount ? ` · ${i.amount}` : ''}</Text><Text style={[ui.muted, !i.in_fridge && { color: palette.error }]}>{i.in_fridge ? '보유' : i.food_id == null ? '미확인' : '부족'}</Text>
          </View>) : <Text style={ui.muted}>재료 정보가 없습니다.</Text>}
        </View>)}
        <Action label={comparing ? '시간 비교 중…' : '화구별 예상 조리 시간 비교'} disabled={locked || detailLoading} onPress={() => void compare()} />
        {comparison.map(c => <View key={c.burners} style={ui.line}><Text style={ui.text}>화구 {burnerLabel(c.burners)}: {c.minutes != null ? `약 ${c.minutes}분 (손질 제외)` : '계산 불가'}</Text>{c.error ? <Text style={ui.muted}>{c.error}</Text> : null}</View>)}
      </View> : null}
      <Status error={scheduleError} />
      <View style={ui.section}>
        <Heading>메뉴 선택</Heading>
        <Field placeholder="메뉴명 검색" value={query} onChangeText={v => { setQuery(v); setLimit(24); }} />
        <Status loading={loading} error={error} retry={() => void load()} empty={!filtered.length ? '순서표를 만들 수 있는 레시피가 없습니다.' : undefined} />
        {!error && filtered.slice(0, limit).map(r => <View key={r.id} style={[ui.row, ui.line]}>
          <RecipeImage key={r.image_url ?? ''} uri={r.image_url} size={60} />
          <View style={{ flex: 1 }}><Text style={ui.text}>{r.title}</Text>{r.cooking_time != null ? <Text style={ui.muted}>{r.cooking_time}분</Text> : null}</View>
          <Action label={selected.includes(r.id) ? '선택 해제' : '선택'} selected={selected.includes(r.id)} disabled={locked || (!selected.includes(r.id) && selected.length >= 2)} onPress={() => select(r.id)} />
        </View>)}
        {!error && filtered.length > limit ? <Action label="더 보기" onPress={() => setLimit(v => v + 24)} /> : null}
      </View>
    </Screen>
    {session ? <CookingSession {...session} onClose={() => setSession(null)} /> : null}
  </>;
}
