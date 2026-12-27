import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AppState, Modal, ScrollView, Text, View } from 'react-native';
import { Action, Field, Heading, Screen, Status, ui } from '@/components/primitives';
import { RecipeContent, RecipeListEntry } from '@/components/recipe-content';
import { IngredientIcon } from '@/components/ingredient-icon';
import { BrandIcon } from '@/components/brand-icon';
import { AnalysisList } from '@/components/analysis-list';
import { api, errorMessage, recipeSource, type Analysis, type Recipe, type RecipeDraft, type RecipeSummary } from '@/lib/api';
import { createDraftSaver } from '@/lib/draft-saver';

import { CATEGORIES, categoryOf, type Category } from '@/lib/recipe-category';

const POLL_MS = 4000;
type Filter = 'all' | 'public' | 'user';
const emptyDraft: RecipeDraft = { title: '', ingredients: [{ name: '', amount: null, food_id: null }], steps: [{ order_no: 1, description: '' }], schedule_steps: [] };

export default function RecipesScreen() {
  const [recipes, setRecipes] = useState<RecipeSummary[]>([]);
  const [filter, setFilter] = useState<Filter>('all');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<Category | null>(null);
  const [limit, setLimit] = useState(30);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [ragMode, setRagMode] = useState(false);
  const [ragQuery, setRagQuery] = useState('');
  const [maxMinutes, setMaxMinutes] = useState('');
  const [ragResults, setRagResults] = useState<RecipeSummary[] | null>(null);
  const [ragBusy, setRagBusy] = useState(false);
  const [ragError, setRagError] = useState('');
  const [detailId, setDetailId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Recipe | null>(null);
  const [detailError, setDetailError] = useState('');
  const [detailLoading, setDetailLoading] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [mode, setMode] = useState<'text' | 'url'>('text');
  const [input, setInput] = useState('');
  const [draft, setDraft] = useState<RecipeDraft | null>(null);
  const [invalidated, setInvalidated] = useState(false);
  const [busy, setBusy] = useState(false);
  const [writeError, setWriteError] = useState('');
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [analysisError, setAnalysisError] = useState('');
  const [analysisId, setAnalysisId] = useState<number | null>(null); // 지금 고치고 있는 분석. 직접 작성이면 null
  const [unsaved, setUnsaved] = useState(false); // 닫을 때 임시 저장에 실패함
  const [saver] = useState(() => createDraftSaver<RecipeDraft>(api.saveDraft));
  const analysesRequest = useRef(0);

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { setRecipes(await api.recipes()); } catch (e) { setError(errorMessage(e)); }
    finally { setLoading(false); }
  }, []);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  const loadAnalyses = useCallback(async () => {
    const request = ++analysesRequest.current; // 늦게 온 옛 응답은 버린다
    try { const list = await api.analyses(); if (request === analysesRequest.current) { setAnalyses(list); setAnalysisError(''); } }
    catch (e) { if (request === analysesRequest.current) setAnalysisError(errorMessage(e)); }
  }, []);
  const analyzing = analyses.some(a => a.status === 'running');
  useFocusEffect(useCallback(() => { void loadAnalyses(); }, [loadAnalyses]));
  useFocusEffect(useCallback(() => {
    if (!analyzing) return;
    const timer = setInterval(() => void loadAnalyses(), POLL_MS);
    return () => clearInterval(timer);
  }, [analyzing, loadAnalyses]));
  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => {
      if (state === 'active') void loadAnalyses();
      else saver.flush().catch(() => {}); // 앱을 벗어나기 전에 고치던 내용을 저장한다
    });
    return () => subscription.remove();
  }, [loadAnalyses, saver]);
  const filtered = useMemo(() => recipes.filter(r => (filter === 'all' || (filter === 'user' ? recipeSource(r) === 'user' : recipeSource(r) !== 'user')) && (category === null || categoryOf(r.category) === category) && r.title.toLowerCase().includes(query.trim().toLowerCase())), [recipes, filter, category, query]);

  async function openDetail(id: string) {
    setDetailId(id); setDetail(null); setDetailError(''); setDetailLoading(true);
    try { setDetail(await api.recipe(id)); } catch (e) { setDetailError(errorMessage(e)); }
    finally { setDetailLoading(false); }
  }
  async function recommend() {
    if (ragBusy) return;
    setRagError(''); setRagResults(null);
    const n = maxMinutes.trim() ? Number(maxMinutes) : undefined;
    if (n !== undefined && (!Number.isInteger(n) || n < 1)) { setRagError('조리시간은 양의 정수로 입력해 주세요.'); return; }
    setRagBusy(true);
    try { setRagResults(await api.search(ragQuery.trim(), n)); }
    catch (e) { setRagError(errorMessage(e)); }
    finally { setRagBusy(false); }
  }
  function beginRegister() { setRegistering(true); setDraft(null); setAnalysisId(null); setUnsaved(false); setInvalidated(false); setWriteError(''); setInput(''); setMode('text'); }
  async function analyze() {
    if (!input.trim() || busy) return;
    if (mode === 'url' && !/^https?:\/\/(?:www\.|m\.)?(?:youtube\.com\/|youtu\.be\/)/i.test(input.trim())) { setWriteError('YouTube 영상 URL을 입력해 주세요.'); return; }
    setBusy(true); setWriteError('');
    try {
      await api.startAnalysis(mode, input.trim());
      setRegistering(false);
      await loadAnalyses();
    } catch (e) { setWriteError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  async function openAnalysis(id: number) {
    if (busy) return;
    setBusy(true); setAnalysisError('');
    try {
      const { draft: found } = await api.analysis(id);
      if (!found) throw new Error('분석 결과가 없습니다.');
      beginRegister(); setAnalysisId(id); setDraft(found);
    } catch (e) { setAnalysisError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  async function changeAnalysis(change: (id: number) => Promise<unknown>, id: number) {
    if (busy) return;
    setBusy(true); setAnalysisError('');
    try { await change(id); await loadAnalyses(); }
    catch (e) { setAnalysisError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  async function closeRegister() {
    if (busy) return;
    if (analysisId !== null && !unsaved) {
      setBusy(true); setWriteError('');
      try { await saver.flush(); }
      catch (e) { setUnsaved(true); setWriteError(`고친 내용을 임시 저장하지 못했습니다.\n${errorMessage(e)}`); return; }
      finally { setBusy(false); }
      void loadAnalyses();
    }
    saver.discard();
    setRegistering(false);
  }
  function edit(next: RecipeDraft, structural = false) {
    if (structural && next.schedule_steps.length) { setInvalidated(true); next = { ...next, schedule_steps: [] }; }
    setDraft(next);
    if (analysisId !== null) { setUnsaved(false); saver.change(analysisId, next); }
  }
  async function save() {
    if (!draft || busy) return;
    const payload = { ...draft, title: draft.title.trim(), ingredients: draft.ingredients.map(i => ({ ...i, name: i.name.trim(), amount: i.amount?.trim() || null })).filter(i => i.name), steps: draft.steps.filter(s => s.description.trim()).map((s, i) => ({ ...s, order_no: i + 1, description: s.description.trim() })) };
    if (!payload.title || !payload.ingredients.length || !payload.steps.length) { setWriteError('메뉴명, 재료, 조리 방법을 하나 이상 입력해 주세요.'); return; }
    setBusy(true); setWriteError('');
    try {
      await saver.flush().catch(() => {}); // 보내는 중인 임시 저장이 있으면 끝난 뒤에 저장한다
      const saved = await api.saveRecipe(payload, analysisId);
      saver.discard(); void loadAnalyses();
      setRegistering(false); setDraft(null); setFilter('user'); setCategory(null); setQuery(''); setRagMode(false); setLimit(30);
      await load(); await openDetail(saved.id);
    } catch (e) { setWriteError(errorMessage(e)); }
    finally { setBusy(false); }
  }

  return <>
    <Screen title="레시피북" photo="recipes">
      <Action primary icon={<BrandIcon name="cookLight" size={25} />} label="레시피 등록" onPress={beginRegister} />
      <AnalysisList analyses={analyses} error={analysisError} busy={busy} onOpen={id => void openAnalysis(id)}
        onRetry={id => void changeAnalysis(api.retryAnalysis, id)} onDelete={id => void changeAnalysis(api.deleteAnalysis, id)} />
      <View style={ui.row}>
        <Action style={{ flex: 1 }} label="레시피 검색" selected={!ragMode} onPress={() => setRagMode(false)} />
        <Action style={{ flex: 1 }} label="보유 재료로 추천" selected={ragMode} onPress={() => setRagMode(true)} />
      </View>
      {ragMode ? <View style={ui.section}>
        <View style={ui.panel}>
          <Field placeholder="예: 두부로 만들 수 있는 국물 요리" value={ragQuery} onChangeText={v => { setRagQuery(v); setRagResults(null); }} editable={!ragBusy}/>
          <Field placeholder="최대 조리시간(분, 선택)" keyboardType="number-pad" value={maxMinutes} onChangeText={v => { setMaxMinutes(v); setRagResults(null); }} editable={!ragBusy}/>
          <Action primary label="추천 받기" disabled={ragBusy} onPress={() => void recommend()}/>
        </View>
        <Status loading={ragBusy} error={ragError} retry={() => void recommend()} empty={ragResults?.length === 0 ? '조건에 맞는 레시피가 없습니다.' : undefined}/>
        {ragResults?.length ? <View style={ui.list}>{ragResults.map(r => <RecipeListEntry key={r.id} recipe={r} onPress={() => void openDetail(r.id)} />)}</View> : null}
      </View> : <>
        <View style={ui.section}>
          <Field placeholder="메뉴명 검색" value={query} onChangeText={v => { setQuery(v); setLimit(30); }} />
          <View style={ui.wrap}>
            {([['all', '전체'], ['public', '공공 레시피'], ['user', '내 레시피']] as const).map(([id, label]) => <Action compact key={id} label={label} selected={filter === id} onPress={() => { setFilter(id); setLimit(30); }} />)}
          </View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexDirection: 'row', gap: 8 }}>
            {[null, ...CATEGORIES].map(c => <Action compact key={c ?? 'all'} label={c ?? '모든 분류'} icon={c === '후식·간식' ? <BrandIcon name="snacks" size={22} /> : undefined} selected={category === c} onPress={() => { setCategory(c); setLimit(30); }} />)}
          </ScrollView>
        </View>
        <Status loading={loading} error={error} retry={() => void load()} empty={!filtered.length ? '레시피가 없습니다.' : undefined} />
        {!error && filtered.length ? <View style={ui.list}>{filtered.slice(0, limit).map(r => <RecipeListEntry key={r.id} recipe={r} onPress={() => void openDetail(r.id)} />)}</View> : null}
        {!error && filtered.length > limit ? <Action label="더 보기" onPress={() => setLimit(v => v + 30)} /> : null}
      </>}
    </Screen>
    <Modal visible={!!detailId} animationType="slide" onRequestClose={() => setDetailId(null)}>
      <Screen safeBottom footer={<Action label="닫기" onPress={() => setDetailId(null)} />}>
        <Status loading={detailLoading} error={detailError} retry={() => detailId && void openDetail(detailId)} />
        {detail ? <RecipeContent key={detail.id} recipe={detail} /> : null}
      </Screen>
    </Modal>
    <Modal visible={registering} animationType="slide" onRequestClose={() => void closeRegister()}>
      <Screen safeBottom title={draft ? '레시피 확인' : '레시피 등록'} photo={draft ? undefined : 'register'} footer={<View style={{ gap: 8 }}>
        {draft ? <Action primary label={busy ? '저장 중…' : '저장'} disabled={busy} onPress={() => void save()} /> : <Action primary label={busy ? '보내는 중…' : 'AI 분석'} disabled={busy || !input.trim()} onPress={() => void analyze()} />}
        <Action quiet label={unsaved ? '저장하지 않고 닫기' : analysisId !== null ? '나중에 이어서 하기' : '닫기'} disabled={busy} onPress={() => void closeRegister()} />
      </View>}>
        <Status error={writeError} />
        {!draft ? <>
          <View style={ui.row}>
            <Action style={{ flex: 1 }} label="레시피 원문" selected={mode === 'text'} disabled={busy} onPress={() => { setMode('text'); setInput(''); }} />
            <Action style={{ flex: 1 }} label="YouTube URL" selected={mode === 'url'} disabled={busy} onPress={() => { setMode('url'); setInput(''); }} />
          </View>
          <Field multiline={mode === 'text'} placeholder={mode === 'text' ? '레시피 원문을 붙여넣으세요.' : 'YouTube 영상 링크'} value={input} onChangeText={setInput} editable={!busy} autoCapitalize="none" />
          <Text style={ui.muted}>분석은 서버에서 진행됩니다. 기다리지 않고 다른 화면을 보거나 앱을 꺼도 됩니다.</Text>
          <Action icon={<BrandIcon name="cook" size={24} />} label="직접 작성" disabled={busy} onPress={() => { setDraft({ ...emptyDraft, ingredients: emptyDraft.ingredients.map(i => ({ ...i })), steps: emptyDraft.steps.map(s => ({ ...s })) }); setWriteError(''); }} />
        </> : <>
          <Heading>메뉴명</Heading>
          <Field value={draft.title} onChangeText={title => edit({ ...draft, title })} editable={!busy}/>
          <Heading>재료</Heading>
          {draft.ingredients.map((ingredient, index) => <View key={index} style={ui.row}>
            {ingredient.name.trim() ? <IngredientIcon foodId={ingredient.food_id} name={ingredient.name} size={32} /> : null}
            <Field style={{ flex: 1 }} placeholder="재료명" value={ingredient.name} editable={!busy} onChangeText={name => edit({ ...draft, ingredients: draft.ingredients.map((i, j) => j === index ? { ...i, name, food_id: null } : i) }, true)} />
            <Field style={{ flex: 1 }} placeholder="분량" value={ingredient.amount ?? ''} editable={!busy} onChangeText={amount => edit({ ...draft, ingredients: draft.ingredients.map((i, j) => j === index ? { ...i, amount } : i) }, true)} />
            <Action label="삭제" disabled={busy} onPress={() => edit({ ...draft, ingredients: draft.ingredients.filter((_, j) => j !== index) }, true)} />
          </View>)}
          <Action label="재료 추가" disabled={busy} onPress={() => edit({ ...draft, ingredients: [...draft.ingredients, { name: '', amount: null, food_id: null }] }, true)} />
          <Heading>조리 방법</Heading>
          {draft.steps.map((step, index) => <View key={index} style={ui.row}>
            <Text style={ui.text}>{index + 1}.</Text><Field multiline style={{ flex: 1, minHeight: 70 }} value={step.description} placeholder="조리 방법" editable={!busy} onChangeText={description => edit({ ...draft, steps: draft.steps.map((s, j) => j === index ? { ...s, description } : s) }, true)} />
            <Action label="삭제" disabled={busy} onPress={() => edit({ ...draft, steps: draft.steps.filter((_, j) => j !== index) }, true)} />
          </View>)}
          <Action label="단계 추가" disabled={busy} onPress={() => edit({ ...draft, steps: [...draft.steps, { order_no: draft.steps.length + 1, description: '' }] }, true)} />
          {invalidated ? <Text style={ui.muted}>재료 또는 조리 방법을 수정하여 기존 순서표용 단계는 제외됩니다.</Text> : null}
          {draft.schedule_steps.length ? <Text style={ui.muted}>조리 순서 계산용 단계 {draft.schedule_steps.length}개가 포함되어 있습니다.</Text> : <Text style={ui.muted}>저장하면 서버가 조리 순서표용 단계를 만듭니다. 만들기 전까지는 요리하기에 나오지 않습니다.</Text>}
        </>}
      </Screen>
    </Modal>
  </>;
}
