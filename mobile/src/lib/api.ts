import { API_URL } from '@/constants/api';

export type Food = { id: number; name: string };
export type Ingredient = { id: number; food_id: number | null; name: string; amount: string | null };
export type RecipeIngredient = { name: string; food_id: number | null; amount: string | null; in_fridge?: boolean };
export type RecipeStep = { order_no: number; description: string };
export type ScheduleStep = {
  step_no: number; description: string; minutes: number | null; minutes_estimated?: boolean | null;
  uses_burner: boolean | null; cookware: string | null; needs_hands: boolean | null;
  is_prep: boolean | null; wait_level: 1 | 2 | 3 | null; depends_on: number[]; continuous_from: number | null;
};
export type RecipeSummary = {
  id: string; title: string; image_url?: string | null; cooking_time?: number | null;
  has_schedule?: boolean; source?: string; category?: string | null; score?: number; ingredients?: RecipeIngredient[];
};
export type RecipeDraft = {
  title: string; source?: string; category?: string | null; servings?: number | null;
  servings_raw?: string | null; cooking_time?: number | null; cooking_time_raw?: string | null;
  difficulty?: string | null; ingredients_raw?: string | null; embed_text?: string | null;
  image_url?: string | null; source_url?: string | null; ingredients: RecipeIngredient[];
  steps: RecipeStep[]; schedule_steps: ScheduleStep[];
};
export type Recipe = RecipeDraft & { id: string };
export type Analysis = {
  id: number; status: 'running' | 'ready' | 'failed'; title: string | null; preview: string;
  error: string | null; created_at: string;
};
export type PrepItem = { recipe_id: string; step_no: number; description: string; minutes: number; needs_hands: boolean };
export type ScheduleItem = { recipe_id: string; step_no: number; description: string; start: number; end: number; burner: number | null; needs_hands: boolean };
export type PrepMode = 'before' | 'during'; // 손질을 먼저 끝낼지, 조리 중에 끼울지
export type Schedule = { total_minutes: number; prep: PrepItem[]; items: ScheduleItem[] };

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

function explain(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d) => d?.msg ?? String(d)).join('\n');
  if (detail && typeof detail === 'object') {
    const d = detail as { message?: string; problems?: { recipe_id: string; step_no: number | null; reason: string }[] };
    return [d.message, ...((d.problems ?? []).map((p) => `${p.recipe_id}${p.step_no == null ? '' : ` / 단계 ${p.step_no}`}: ${p.reason}`))].filter(Boolean).join('\n');
  }
  return '';
}

async function request<T>(path: string, method = 'GET', body?: unknown, timeout = 30000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const res = await fetch(`${API_URL.replace(/\/$/, '')}${path}`, {
      method, headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body), signal: controller.signal,
    });
    if (!res.ok) {
      let detail = '';
      try { detail = explain((await res.json()).detail); } catch { /* non-JSON error */ }
      if (res.status === 501) throw new ApiError('이 기능은 아직 서버에서 구현 중입니다.', 501);
      throw new ApiError(detail || `서버 요청 실패 (${res.status})`, res.status);
    }
    return res.status === 204 ? undefined as T : await res.json() as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (controller.signal.aborted) throw new ApiError('응답 시간이 초과되었습니다. 다시 시도해 주세요.', 0);
    throw new ApiError('서버에 연결할 수 없습니다. 서버 주소와 실행 상태를 확인해 주세요.', 0);
  } finally { clearTimeout(timer); }
}

export const api = {
  ingredients: () => request<Ingredient[]>('/ingredients'),
  addIngredient: (name: string, amount?: string) => request<Ingredient>('/ingredients', 'POST', { name, amount: amount?.trim() || null }),
  deleteIngredient: (id: number) => request<void>(`/ingredients/${id}`, 'DELETE'),
  recipes: (q = '') => request<RecipeSummary[]>(`/recipes${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ''}`),
  recipe: (id: string) => request<Recipe>(`/recipes/${encodeURIComponent(id)}`),
  search: (query: string, maxMinutes?: number) => request<RecipeSummary[]>('/recipes/search', 'POST', { query, max_minutes: maxMinutes ?? null, top_k: 20 }, 120000),
  analyses: () => request<Analysis[]>('/analyses'),
  analysis: (id: number) => request<Analysis & { draft: RecipeDraft | null }>(`/analyses/${id}`),
  startAnalysis: (mode: 'text' | 'url', input: string) => request<Analysis>('/analyses', 'POST', { [mode]: input }),
  retryAnalysis: (id: number) => request<Analysis>(`/analyses/${id}/retry`, 'POST'),
  saveDraft: (id: number, draft: RecipeDraft) => request<void>(`/analyses/${id}/draft`, 'PUT', draft),
  deleteAnalysis: (id: number) => request<void>(`/analyses/${id}`, 'DELETE'),
  saveRecipe: (recipe: RecipeDraft, analysisId: number | null) => request<Recipe>('/recipes', 'POST', { ...recipe, source: 'user', analysis_id: analysisId }),
  schedule: (ids: string[], burners: number, prepMode: PrepMode) => request<Schedule>('/schedules', 'POST', { recipe_ids: ids, burners, prep_mode: prepMode }, 120000),
};

export const errorMessage = (error: unknown) => error instanceof Error ? error.message : '요청 중 오류가 발생했습니다.';
export const recipeSource = (r: { id: string; source?: string }) => r.source ?? (r.id.startsWith('user_') ? 'user' : r.id.split('_')[0]);
export function canSchedule(r: Recipe) {
  return r.schedule_steps.length > 0 && r.schedule_steps.every(s => s.minutes != null && s.minutes > 0 && s.uses_burner != null && s.needs_hands != null && s.is_prep != null);
}
