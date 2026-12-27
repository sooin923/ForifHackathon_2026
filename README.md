# 요리 앱

화구 수에 맞춰 메뉴 2개를 가장 효율적으로 만드는 순서를 알려주는 앱.

- **1부. 스키마와 API**: 앱, 서버, 데이터 담당 모두
- **2부. 조리단계 변환 기준**: 원문 조리단계를 순서표용 단계로 바꾸는 담당

형식을 바꿀 때는 이 파일을 먼저 고치고 팀 채팅방에 알린다. API 키는 GitHub에 올리지 않는다.

## 서버 실행 (Windows PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r server\requirements.txt
copy server\.env.example server\.env   # 키는 직접 입력, commit 금지
cd server
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
- 확인: http://localhost:8000/health , http://localhost:8000/docs

## 앱 (mobile/)
`EXPO_PUBLIC_API_URL=http://<노트북IP>:8000` 로 서버 주소 지정 (6단계에서 추가).

## 레시피 데이터 / RAG 모듈

앱, FastAPI 및 SQLite 서비스 테이블은 다른 담당자의 범위입니다. 여기서는 공공 레시피 수집, 공통 JSONL 가공, 식재료 사전, 시연용 조리단계 변환, 임베딩과 하이브리드 검색을 제공합니다. 공공 레시피의 `schedule_steps`는 수집 시 `[]`로 두고 변환 결과만 별도로 추가합니다.

### 1. 준비 및 API 연결 확인

Python 3.11 권장. 프로젝트 루트 또는 상위 폴더의 `.env`에 값을 입력합니다. 실제 키는 Git에 올리지 않습니다. `.env.example` 참고.

```powershell
python -m recipe_rag.collect --source all --check
```

인증키로 API별 5개 샘플 및 OpenAI 1개 임베딩을 요청합니다. 실제 수집에는 API 호출이 가능한 네트워크 환경과 농정원에 등록한 신청 IP가 필요합니다. MFDS는 HTTPS를 우선 사용합니다. 공식 명세의 HTTP 주소만 작동한다면 API 키가 평문 전달될 수 있음을 인지한 뒤 `MFDS_BASE_URL=http://openapi.foodsafetykorea.go.kr/api`로 개별 설정하세요. 농정원 공식 명세의 기본 주소는 HTTP이며 동일한 주의가 필요합니다.

### 2. MFDS 먼저 수집 및 가공

```powershell
python -m recipe_rag.collect --source mfds
python -m recipe_rag.prepare
```

실제 다운로드가 끝나기 전에 시연용 단계 5개만 먼저 발췌하려면, 첫 API 페이지 또는 실제 5건 샘플이 저장된 상태에서 다음을 실행합니다.

```powershell
python -m recipe_rag.prepare --demo-only
```

### 3. 이후 MAFRA 통합

```powershell
python -m recipe_rag.collect --source mafra
python -m recipe_rag.prepare --include-mafra
```

`COOKRCP01` 및 농정원 기본/재료/과정정보의 응답은 `data/raw/`에 **원본 바이트 그대로** 보존합니다. 1,000건씩 페이지 호출, 실패 재시도, 성공 페이지 재사용 및 완료 manifest를 지원합니다. 새 원본을 강제로 가져오려면 `--refresh`를 사용합니다. MAFRA 3종은 `RECIPE_ID`로 연결하고, MFDS 조리 단계는 `MANUAL01`~`MANUAL20`을 원문 그대로 사용합니다. MFDS의 `INFO_WGT`는 인분 수가 아닌 중량이므로 인분으로 변환하지 않습니다. 원문에서 확인되지 않은 조리시간, 난이도, URL 등은 null입니다.

### 4. 전달물

| 파일 | 용도 |
| --- | --- |
| `data/foods.json` | `[{"id": integer, "name": string}]` 마스터 재료 사전. 기존 ID를 변경/재사용하지 않고 새 항목만 추가 |
| `data/synonyms.json` | `[{"synonym": string, "food_id": integer}]`, `food_synonyms` 테이블과 호환 |
| `data/recipes.jsonl` | 확정된 공통 레시피 JSON 스키마, 실제 수집 이후 생성 (recipe당 1행) |
| `data/demo_recipes.json` | 시연용 MFDS 레시피 5개 ID·제목·원문 조리 단계·변환된 순서표 단계 |
| `data/schedule_steps_demo.jsonl` | 시연용 5개 변환 결과, 원문 단계 해시, 각 단계의 원문 순번, 사람 검수 메모 |
| `data/review/demo_schedule_validation.json` | 자동 검증 결과와 필수 필드가 null인 단계 목록 (로컬 생성) |
| `data/review/parsing_review_30.json` | 30개 재현 가능한 무작위 원문/파싱 비교, 사람이 확인하기 전 `pending` |
| `data/review/unmapped_foods.json` | 매핑되지 않은 재료 및 등장 빈도. 오분류를 막기 위해 모르는 ID는 null |
| `data/review/summary.json` | 개수 및 매핑 통계 |

초기 사전 392개 식재료·52개 별칭을 실제 MFDS/MAFRA 원문과 대조하면서 630개 식재료·188개 명시적 별칭으로 확장했습니다(기존 ID 유지). 실제 원문에서 발견된 미등록 재료는 검수한 뒤 사전에 추가해야 합니다. 식재료 이름/분량은 파싱 가능한 원문 부분을 보존하고, 애매한 분량은 null 처리합니다. 농정원은 행 단위 원문을 저장하며 단일 `ingredients_raw` 필드가 없으므로 null을 유지합니다.

### 실제 수집 결과 및 무결성 검증

```powershell
python -m recipe_rag.validate
```

수집된 데이터: MFDS 1,156개, 농정원 기본정보 537개, 재료정보 6,104행, 과정정보 3,022행. 통합 레시피 1,693개, 재료 18,982행 중 17,218행 매핑(90.7%). 원문 조리 단계 및 `food_id` 참조를 전수 검증했습니다. MFDS 3건은 재료 원문 미제공, 1건은 단계 미제공으로 빈 배열을 유지했습니다. 조리시간은 MFDS 1,156건 모두 미제공, 농정원 537건에서 확보했습니다.

농정원의 기본정보가 없는 38개 ID(재료 171행, 과정 152행)는 새 레시피를 생성하지 않고 `data/review/mafra_orphan_ids.json`에 기록합니다. 동일 조리 단계 번호가 부여된 실제 레시피 2개(`mafra_176`, `mafra_316`)는 원문 조리 설명을 그대로 유지하고 `COOKING_NO` → `ROW_NUM` 순서로 정렬 후 해당 레시피만 순번을 다시 부여합니다. 원래 번호 및 설명은 `data/review/mafra_step_order_conflicts.json`에 기록합니다. 통합 무작위 30건 및 MFDS 별도 30건의 AI 기반 원문 대조 결과를 기록했으며, 직접 확인하는 사람의 승인과는 구분합니다.

### 시연용 조리단계 변환

2부와 동일한 기준을 `STEP_RULES.md`에 별도로 제공합니다. 기존에 변환한 시연용 5개만 JSONL에 병합하며, 원문 `steps`, 레시피 ID, `cooking_time` 등 다른 필드는 수정하지 않습니다. `prepare`를 다시 실행한 경우에도 원문 해시와 선택된 5개 ID가 같으면 아래 명령으로 변환 결과를 재적용할 수 있습니다.

```powershell
python -m recipe_rag.schedule
python -m recipe_rag.validate
```

검증 결과에서 `has_schedule: false`인 경우 null인 필수 값을 사람에게 확인해야 합니다. `data/schedule_steps_demo.jsonl`의 해당 단계와 검수 메모를 수정한 후 위 명령을 다시 실행합니다. 이 작업은 OpenAI API 호출이나 임베딩·색인 생성을 하지 않습니다.

### 전체 공공 레시피 조리단계 변환

시연용 5개 검수가 끝난 뒤 나머지 레시피를 동일한 규칙으로 AI 변환합니다. OpenAI API 연결 및 사용 가능한 모델이 필요하며, 유료 텍스트 생성 요청입니다. 기본 모델은 `gpt-6-luna`이며 `.env`의 `OPENAI_SCHEDULE_MODEL` 또는 `--model`로 변경할 수 있습니다. 먼저 소량만 실행할 때는 `--limit 5`를 추가합니다.

```powershell
python -m recipe_rag.schedule_convert --workers 6
python -m recipe_rag.validate
```

- 기존 검수 완료한 5개는 재요청하지 않습니다. `steps`, ID, 원문 `cooking_time`, 재료 등 다른 필드는 그대로 유지하고 `schedule_steps`만 병합합니다.
- 각 성공 결과는 `data/review/schedule_checkpoint/`에 즉시 저장합니다. 중단 후 같은 명령을 실행하면 성공 건은 건너뛰며, 원문·규칙 해시가 달라지면 재사용하지 않고 중단합니다.
- `data/schedule_steps_all.jsonl`: 나머지 레시피의 검증된 변환 결과, 원문 참조, 검수 메모. `data/review/schedule_conversion_report.json`: 미완료, 실패, null 필드, 순서표 생성 가능 여부를 집계합니다. `data/review/schedule_review_30.json`: 무작위 최대 30개 원문 및 변환 결과의 사람 검수용 표본입니다.
- 원문 없는 레시피는 빈 배열 유지, 시간표에 없는 동작은 null 유지. 자동 검증 통과가 의미적 정확성이나 조리 안전에 대한 사람 검수를 대신하지 않습니다.
- `prepare` 이후 기존 변환 결과를 API 호출 없이 다시 병합하려면 `python -m recipe_rag.schedule_convert --merge-only`를 실행합니다. 임베딩과 검색 색인은 이 명령으로 생성되지 않습니다.

### 5. 색인 생성, 검색 및 추가

```powershell
python -m pip install -r requirements.txt
python -m recipe_rag.index
python -m recipe_rag.evaluate
```

- OpenAI `text-embedding-3-large`(3072차원)를 문서와 질의 동일하게 사용합니다. 64건 단위 배치, 텍스트 및 모델 해시 기반 SQLite 임베딩 캐시. Chroma는 cosine 거리로 영속화합니다.
- BM25는 Kiwi 한국어 형태소 분석을 사용합니다. 벡터/BM25 후보 각각 50개(큰 top_k는 자동 확대), RRF(k=60), 재료 일치율·부족한 재료·시간으로 재정렬합니다. 기본 양념도 일치 여부를 판단하되 부족 패널티는 낮게 설정했습니다.
- `max_minutes`보다 긴 확정 시간은 제외하고 시간 미확인 레시피는 제외하지 않고 뒤에 배치합니다. 점수는 순위용이며 확률이 아닙니다. 빈 질의는 보유 재료 기반 검색을 지원합니다. 색인 빌드로 사용자 레시피를 삭제하지 않습니다.
- 평가 코드는 12개 질의의 실제 상위 5개 결과를 출력하고 `data/review/search_review.json`에 비교 표를 저장합니다. 적합성은 사람이 채점해야 합니다. 각 모드에는 같은 재정렬을 적용합니다.

```python
from recipe_rag.search import search, add_recipe

hits = search(query="두부로 만들 수 있는 국물 요리", have=[12, 31, 45], max_minutes=20, top_k=5)
# [{"id": "mfds_...", "score": ...}, ...]

# 서버에서 먼저 사용자 레시피를 영속 저장하고 그 데이터를 전달합니다.
# add_recipe(saved_recipe)
# add_recipe 실패는 서버가 별도로 처리하며 DB 저장은 롤백하지 않습니다.
```

ID 숫자는 실제 `foods.json`에 따릅니다(위 호출의 숫자는 인터페이스 예시). 검색 결과의 상세정보, 보유·부족 식재료는 서버가 DB 조회로 붙입니다. `add_recipe`는 같은 ID를 upsert하고 Chroma 및 BM25를 갱신합니다. 현재 단일 사용자/단일 서버 프로세스 MVP 계약이며 별도 다중 사용자 접근 제어는 제공하지 않습니다.

### 6. 오프라인 단위 테스트

```powershell
python -m unittest discover -s tests -v
```

실제 데이터와 API를 대신하지 않는 합성 테스트입니다. 실제 API 응답·전체 파싱 검수·Chroma 의존성 및 유료 임베딩 실행은 별도로 확인해야 합니다.

## 1부. 스키마와 API

### 만드는 것

1. **냉장고**: 재료 직접 등록·삭제
2. **레시피**: 공공 API로 받은 레시피 보기 + 글이나 영상 링크를 AI로 변환해 내 레시피로 저장. 필요한 재료가 내 냉장고에 있는지 표시
3. **조리 순서**: 레시피와 화구 수(1 / 2 / 3개 이상)를 고르면 효율적인 순서 제시

- 외부 API 레시피는 앱에서 매번 부르지 않고, 가공한 결과를 DB에 미리 넣는다.
- 메뉴는 한 번에 최대 2개까지 고른다.

### DB 스키마 (SQLite)

```sql
PRAGMA foreign_keys = ON;       -- 연결할 때마다 실행

-- 재료 사전
CREATE TABLE foods (
  id INTEGER PRIMARY KEY,       -- 한번 부여하면 바꾸지 않음
  name TEXT NOT NULL UNIQUE
);
CREATE TABLE food_synonyms (    -- 달걀 -> 계란의 id
  synonym TEXT PRIMARY KEY,
  food_id INTEGER NOT NULL REFERENCES foods(id)
);

-- 내 냉장고
CREATE TABLE ingredients (
  id INTEGER PRIMARY KEY,
  food_id INTEGER REFERENCES foods(id),   -- 사전에 없으면 null
  name TEXT NOT NULL,
  amount TEXT
);

-- 레시피
CREATE TABLE recipes (
  id TEXT PRIMARY KEY,          -- mfds_123, mafra_45, user_1
  source TEXT NOT NULL,         -- mfds, mafra, user
  title TEXT NOT NULL,
  category TEXT,
  servings INTEGER,             -- 숫자로 확정할 수 없으면 null
  servings_raw TEXT,            -- 원문
  cooking_time INTEGER,         -- 분, 확정할 수 없으면 null
  cooking_time_raw TEXT,        -- 원문
  difficulty TEXT,
  ingredients_raw TEXT,
  embed_text TEXT,
  source_url TEXT,
  image_url TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE recipe_ingredients (
  id INTEGER PRIMARY KEY,
  recipe_id TEXT NOT NULL REFERENCES recipes(id),
  food_id INTEGER REFERENCES foods(id),
  name TEXT NOT NULL,           -- 원문 재료명
  amount TEXT
);
CREATE TABLE recipe_steps (     -- 원문 조리단계 그대로
  recipe_id TEXT NOT NULL REFERENCES recipes(id),
  order_no INTEGER NOT NULL,
  description TEXT NOT NULL,
  PRIMARY KEY (recipe_id, order_no)
);

-- 순서표용으로 쪼갠 단계
CREATE TABLE schedule_steps (
  recipe_id TEXT NOT NULL REFERENCES recipes(id),
  step_no INTEGER NOT NULL,
  description TEXT NOT NULL,
  minutes INTEGER,                         -- 모르면 null
  minutes_estimated INTEGER,               -- 원문에 없어 예상한 시간이면 1
  uses_burner INTEGER,                     -- 불을 쓰는가 (1/0, 모르면 null)
  cookware TEXT,                           -- 냄비, 팬 (둘이면 냄비1, 냄비2)
  needs_hands INTEGER,                     -- 옆에 붙어 있어야 하는가 (1/0, 모르면 null)
  is_prep INTEGER,                         -- 불 켜기 전에 할 일인가 (1/0, 모르면 null)
  wait_level INTEGER CHECK (wait_level IN (1, 2, 3)),  -- 방치 등급, 3이 가장 나빠짐
  continuous_from INTEGER,                 -- 같은 화구·도구에서 끊지 않고 이어야 하는 앞 단계
  PRIMARY KEY (recipe_id, step_no),
  FOREIGN KEY (recipe_id, continuous_from) REFERENCES schedule_steps(recipe_id, step_no)
);
CREATE TABLE step_dependencies (           -- 먼저 끝나야 하는 단계
  recipe_id TEXT NOT NULL,
  step_no INTEGER NOT NULL,
  depends_on INTEGER NOT NULL,
  PRIMARY KEY (recipe_id, step_no, depends_on),
  FOREIGN KEY (recipe_id, step_no) REFERENCES schedule_steps(recipe_id, step_no),
  FOREIGN KEY (recipe_id, depends_on) REFERENCES schedule_steps(recipe_id, step_no)
);
```

### 레시피 JSON

없는 값은 null로 두고 추측하지 않는다. 아래 분량과 시간은 예시값이다.

```json
{
  "id": "mfds_123",
  "source": "mfds",
  "title": "파스타",
  "category": null,
  "servings": 1,
  "servings_raw": "1인분",
  "cooking_time": 20,
  "cooking_time_raw": "20분",
  "difficulty": null,
  "ingredients_raw": "스파게티면 100g, 마늘 3쪽",
  "ingredients": [
    {"name": "스파게티면", "food_id": 12, "amount": "100g"},
    {"name": "마늘", "food_id": 45, "amount": "3쪽"}
  ],
  "steps": [
    {"order_no": 1, "description": "원문 조리단계 그대로"}
  ],
  "embed_text": null,
  "source_url": null,
  "image_url": null,
  "schedule_steps": [
    {"step_no": 1, "description": "마늘 썰기", "minutes": 3, "minutes_estimated": true, "uses_burner": false, "cookware": null, "needs_hands": true, "is_prep": true, "wait_level": 1, "depends_on": [], "continuous_from": null},
    {"step_no": 2, "description": "물 끓이기", "minutes": 10, "minutes_estimated": true, "uses_burner": true, "cookware": "냄비", "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [], "continuous_from": null},
    {"step_no": 3, "description": "면 삶기", "minutes": 8, "minutes_estimated": false, "uses_burner": true, "cookware": "냄비", "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [2], "continuous_from": 2},
    {"step_no": 4, "description": "소스 볶기", "minutes": 5, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 2, "depends_on": [1], "continuous_from": null},
    {"step_no": 5, "description": "면과 소스 섞기", "minutes": 2, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 3, "depends_on": [3, 4], "continuous_from": null}
  ]
}
```

#### 레시피 데이터 작성 규칙

- `id`: `mfds_{번호}`, `mafra_{번호}`. 사용자가 저장한 레시피는 `user_{번호}`.
- 없는 값은 null. 추측 금지.
- 재료는 `food_id`로 통일한다(`name_norm`은 쓰지 않음). 한번 부여한 `food_id`는 바꾸지 않고, 사전에 없는 재료는 null로 둔다.
- 재료명과 분량은 원문을 보존한다.
- `servings`는 숫자, `cooking_time`은 분 단위 숫자. 확정할 수 없으면 null로 두고 원문은 `_raw`에 넣는다.
- 대파/쪽파, 고기 부위, 두부 종류는 합치지 않고 서로 다른 재료로 둔다. 파스타면과 스파게티면처럼 범주와 종류의 관계도 동의어로 합치지 않는다.
- `embed_text`에는 메뉴명, 음식 유형, 조리법, 주요 재료를 넣는다.
- 무작위 30개를 원문과 비교해 파싱을 검수한다. `steps`는 원문 그대로 두고, 쪼갠 단계는 `schedule_steps`에만 넣는다.
- 공공 레시피를 수집할 때 `schedule_steps`는 `[]`로 두고, 나중에 AI가 2부 기준으로 `steps`를 변환해 채운다.
- 추측 금지의 예외는 `minutes`뿐이다. 원문에 없고 2부의 표에 있으면 그 값으로 예상하고 `minutes_estimated`를 true로 둔다.
- `uses_burner`, `needs_hands`, `is_prep`은 확인하지 못했으면 null. false와 구분한다.
- 단계별 예상 시간의 합으로 `cooking_time`을 덮어쓰지 않는다.
- `has_schedule`은 저장하지 않고 서버가 계산한다. `schedule_steps`가 있고 `minutes`, `uses_burner`, `needs_hands`, `is_prep`에 null이 없으면 true. 앱은 false인 레시피를 순서표 메뉴로 고를 수 없게 한다.

### API

| API | 하는 일 |
| --- | --- |
| `GET /ingredients` | 내 재료 목록 |
| `POST /ingredients` | 재료 추가. 서버가 이름으로 food_id를 찾는다 |
| `DELETE /ingredients/{id}` | 재료 삭제 |
| `GET /recipes?q=파스타` | 레시피 목록, 제목 검색. 레시피마다 `has_schedule`(순서표를 만들 수 있는지) 포함 |
| `POST /recipes/search` | RAG 검색. 자연어 + 보유 재료로 추천 |
| `GET /recipes/{id}` | 위 레시피 JSON + 재료마다 `in_fridge` |
| `POST /recipes/analyze` | 글이나 영상 링크를 AI로 변환. 저장하지 않고 id 없는 레시피 JSON을 반환 |
| `POST /recipes` | 확인·수정한 레시피 저장. 저장 후 `add_recipe(recipe)`로 검색 색인에 추가 |
| `POST /schedules` | 레시피들 + 화구 수 -> 순서표 (서버에서 계산하는 안) |

`POST /ingredients` 요청

```json
{"name": "달걀", "amount": "10개"}
```

`POST /recipes/search` 요청

```json
{"query": "두부로 만들 수 있는 국물 요리", "max_minutes": 20, "top_k": 5}
```

서버가 냉장고 DB에서 보유 재료의 `food_id`를 조회해(null 제외) 검색 함수를 호출한다.

```python
search(query="간단한 국물 요리", have=[12, 31, 45], max_minutes=20, top_k=5)
# 검색 순위대로 정렬된 id와 점수만 반환
# [{"id": "mfds_123", "score": 0.92}, {"id": "mafra_45", "score": 0.85}]
```

서버가 상세정보와 보유·부족 재료를 붙여 같은 순서로 앱에 응답한다.

```json
[
  {
    "id": "mfds_123", "title": "두부 된장국", "image_url": null, "cooking_time": 20, "score": 0.92,
    "ingredients": [
      {"name": "두부", "food_id": 60, "amount": "1/2모", "in_fridge": true},
      {"name": "된장", "food_id": 50, "amount": "1큰술", "in_fridge": false}
    ]
  }
]
```

 `add_recipe`가 실패해도 레시피 저장은 유지한다.

`GET /recipes/{id}`의 재료 부분

```json
{"name": "스파게티면", "food_id": 12, "amount": "100g", "in_fridge": true}
```

`POST /recipes/analyze` 요청은 둘 중 하나만 보낸다.

```json
{"text": "면을 8분 삶고..."}
```

```json
{"url": "https://www.youtube.com/watch?v=..."}
```

`POST /schedules` 요청. 화구 3개 이상은 3으로 보낸다.

```json
{"recipe_ids": ["user_1", "mfds_123"], "burners": 2}
```

`POST /schedules` 응답. start와 end는 시작 후 몇 분인지, burner는 화구 번호(불을 안 쓰면 null)이다. `is_prep` 단계는 시각 없이 `prep`에 할 순서대로 담고, `items`에는 넣지 않는다.

```json
{
  "total_minutes": 18,
  "prep": [
    {"recipe_id": "user_1", "step_no": 1, "description": "마늘 썰기", "minutes": 3, "needs_hands": true}
  ],
  "items": [
    {"recipe_id": "user_1", "step_no": 2, "description": "물 끓이기", "start": 0, "end": 10, "burner": 1, "needs_hands": false}
  ]
}
```

`schedule_steps`가 비어 있거나 `minutes`, `uses_burner`, `needs_hands`, `is_prep` 중 null이 있으면 422 오류와 함께 해당 레시피나 단계 목록을 돌려준다. 단계의 앞뒤 관계가 잘못됐을 때도 같다. `step_no`가 null이면 레시피 전체의 문제다.

```json
{"detail": {"message": "순서표를 만들 수 없습니다", "problems": [{"recipe_id": "mfds_123", "step_no": null, "reason": "schedule_steps가 비어 있습니다"}]}}
```

### 조리 순서 계산 기준

점수가 가장 낮은 순서를 고른다. 순서는 AI가 아니라 코드가 계산한다.

```
점수 = 총 조리 시간 + (각 단계가 끝난 뒤 기다린 시간 x 등급별 점수)의 합
```

| wait_level | 대기 1분당 점수 |
| --- | --- |
| 1 | 0 |
| 2 | 1 |
| 3 | 2 |
| null | 1 (2등급으로 봄) |

- 기다린 시간: 단계가 끝난 뒤 그 결과물을 쓰는 단계가 시작할 때까지. 마지막 단계는 모든 요리가 끝날 때까지. 쓰는 단계가 여럿이면 그중 가장 늦게 시작하는 단계까지. `is_prep` 단계의 대기는 세지 않는다.
- `is_prep` 단계는 불 켜기 전에 끝낸 것으로 보고 총 조리 시간에 넣지 않는다.
- 동시에 쓰는 화구는 사용자가 고른 수 이하, `needs_hands` 단계는 한 번에 하나. 한 레시피 안에서 같은 `cookware`도 한 번에 하나(다른 레시피와는 도구를 따로 쓴다고 본다).
- 점수가 같으면 총 조리 시간이 짧은 순서를 고른다.
- `continuous_from`이 있는 단계는 그 앞 단계가 끝나는 즉시 같은 화구에서 시작한다.

---

## 2부. 조리단계 변환 기준 (steps -> schedule_steps)

원문 조리단계(`steps`)를 순서표용 단계(`schedule_steps`)로 바꾸는 기준이다.
**2부 전체**를 AI 프롬프트에 그대로 넣고, 결과는 "5. 예시"의 JSON 형식으로만 받는다. `steps` 원문은 고치지 않는다.

### 1. 단계 쪼개기

**한 단계 = 한 번에 이어서 하는 일 하나.** 아래 중 하나라도 바뀌면 나눈다.

1. 불을 쓰는지 (썰기 -> 볶기)
2. 조리도구 (냄비 -> 팬)
3. 옆에 붙어 있어야 하는지 (볶기 -> 뚜껑 덮고 끓이기)
4. 다른 단계의 결과물이 새로 들어가는지 (소스 볶기 -> 삶은 면을 넣고 섞기). 같은 팬을 계속 써도 나눈다. 썰어둔 재료처럼 `is_prep` 단계의 결과물은 제외한다.

**나누지 않는 경우**

- 여러 재료를 같은 방법으로 손질: "감자와 버섯 썰기" 하나로 둔다.
- 같은 도구에서 쉬지 않고 이어지는 일: "양파를 볶다가 고기를 넣고 볶는다"는 하나로 둔다.

**그 밖의 규칙**

- 원문에 없는 단계는 만들지 않는다. 예외는 물 끓이기뿐이다. "끓는 물에 삶는다"면 `물 끓이기`를 앞에 넣는다. 원문에 물 끓이기가 이미 있으면 또 만들지 않는다.
- 설명은 "재료 + 동작하기"로 쓴다. 앞에서 만든 재료는 "썰어둔 감자"처럼 상태를 적는다.
- "맛있게 드세요", 그릇에 담기, 장식은 뺀다.

| 원문 | 변환 |
| --- | --- |
| 감자와 버섯을 썰고 팬에 볶는다 | 1. 감자와 버섯 썰기 / 2. 썰어둔 감자와 버섯 볶기 |
| 끓는 물에 면을 8분 삶는다 | 1. 물 끓이기 / 2. 면 삶기 |
| 고기를 볶다가 물을 붓고 10분 끓인다 | 1. 고기 볶기 / 2. 물 붓고 끓이기 |
| 스테이크를 굽고 5분간 둔다 | 1. 스테이크 굽기 / 2. 스테이크 쉬게 두기 |

#### depends_on (먼저 끝나야 하는 단계)

- **앞 단계의 결과물을 쓸 때만** 적는다. 원문에 먼저 나온다는 이유만으로 적지 않는다.
- 바로 앞에 필요한 단계만 적는다. 1 -> 2 -> 3이면 3에는 `[2]`만 적는다.
- 필요한 단계가 없으면 `[]`.

#### continuous_from (끊지 않고 이어야 하는 단계)

같은 화구와 같은 도구에서 **앞 단계가 끝나자마자 이어서 해야 할 때만** 그 단계 번호를 적는다. 아니면 null.

- 적는다: 물 끓이기 -> 면 삶기, 물 끓이기 -> 데치기, 고기 볶기 -> 그 냄비에 물 붓고 끓이기
- null: 소스 볶기 -> 삶은 면과 섞기(팬을 잠시 내려둘 수 있음), 고기 굽기 -> 쉬게 두기(화구를 쓰지 않음)
- 적은 번호는 `depends_on`에도 있어야 한다.

### 2. 소요 시간 (minutes)

1 이상의 정수로 쓰고, 아래 순서로 정한다.

1. **원문에 시간이 있으면 그대로** 쓴다. `minutes_estimated: false`
   - "5~7분"은 큰 값 7, "10분 정도"는 10, "1시간"은 60
2. **없으면 아래 표의 값**을 쓴다. `minutes_estimated: true`
3. **표에도 없으면 null**로 두고 사람이 확인한다. `minutes_estimated: null`. 억지로 비슷한 동작의 시간을 쓰지 않는다.

원문의 시간 하나를 여러 단계로 나눴다면 합이 원문과 같게 나누고 `true`로 둔다.

| 동작 | 분 |
| --- | --- |
| 씻기 | 재료 1가지당 1 |
| 썰기 | 재료 1가지당 2 |
| 다지기 | 재료 1가지당 3 |
| 양념 섞기, 버무리기 | 2 |
| 물 끓이기 (500ml 이하) | 5 |
| 물 끓이기 (500ml 초과 또는 모름) | 10 |
| 파스타면 삶기 | 8 |
| 소면, 라면, 우동 삶기 | 4 |
| 채소 데치기 | 2 |
| 마늘, 파 향 내기 | 2 |
| 채소 볶기 | 4 |
| 감자, 당근처럼 단단한 채소 볶기 | 8 |
| 고기 볶기 | 6 |
| 소스 볶기 | 5 |
| 스테이크 굽기 | 6 |
| 생선 굽기 | 10 |
| 두부, 전 부치기 | 6 |
| 계란 프라이 | 3 |
| 국, 찌개 끓이기 | 10 |
| 조림, 찜 | 15 |
| 구운 고기 쉬게 두기 | 5 |
| 완성 직전 섞기 | 2 |

**원문에 시간이 없으면 항상 null인 동작:** 재료 불리기, 재우기, 식히기, 해동하기, 발효하기, 오븐·전자레인지·에어프라이어 조리. 재료와 기기에 따라 차이가 너무 크다.

표의 값은 1~2인분 기준으로 팀이 정한 **예상값**이다. 고기와 생선은 표의 시간이 아니라 실제로 속까지 익었는지 확인해야 하므로, 앱에서도 "예상 시간"으로 표시한다.

### 3. 필드 판단

판단할 수 없으면 null로 둔다. false와 구분한다.

#### uses_burner (화구를 쓰는가)

가스레인지나 인덕션 **화구 위에 올려 불을 켜 두면** true.

- true: 끓이기, 삶기, 데치기, 볶기, 굽기, 부치기, 조리기, 냄비로 찌기
- false: 썰기, 섞기, 재우기, 쉬게 두기, 불 끄고 뜸 들이기, 전자레인지, 오븐, 에어프라이어, 전기밥솥

#### needs_hands (계속 붙어 있어야 하는가)

**2분 동안 다른 일을 해도 괜찮으면** false, 아니면 true.

- true: 썰기, 섞기, 볶기, 굽기, 부치기, 데치기, 저어가며 끓이기
- false: 물 끓이기, 면 삶기, 국·찌개 끓이기, 뚜껑 덮고 조리기, 찌기, 재우기, 불리기, 식히기, 쉬게 두기, 오븐, 전자레인지

손만 비는 것이지 집을 비워도 된다는 뜻은 아니다. 불을 켠 동안에는 부엌에 있어야 한다.

#### cookware (조리도구)

- 원문에 있으면 그대로 쓴다. 없으면 볶기·굽기·부치기는 `팬`, 끓이기·삶기·데치기·찌기는 `냄비`.
- 이어서 쓰는 같은 도구는 같은 이름으로 쓴다. 서로 다른 냄비가 둘이면 `냄비1`, `냄비2`.
- 오븐, 전자레인지 등도 이름을 적는다. 도마, 칼, 그릇은 null.

#### is_prep (불 켜기 전에 할 일인가)

원문에 나온 순서가 아니라 **`depends_on`으로** 판단한다. 아래를 모두 만족하면 true, 아니면 false.

1. `uses_burner`가 false다.
2. 오븐, 전자레인지 같은 가열 조리가 아니다.
3. `depends_on`을 끝까지 거슬러 올라가도 가열 조리 단계가 없다.

- "물이 끓는 동안 마늘을 썬다"의 마늘 썰기: true (물 끓이기의 결과물을 쓰지 않음)
- 스테이크 쉬게 두기: false (굽기에 의존)
- 오븐에 굽기: false

### 4. 방치 등급 (wait_level)

**이 단계가 끝난 결과물을 10분 그대로 두면 어떻게 되는가**로 판단한다.

| 등급 | 기준 | 예시 |
| --- | --- | --- |
| **1** 괜찮음 | 거의 그대로다 | 썬 채소, 양념장, 재워 둔 고기, 나중에 다시 익힐 볶은 채소 |
| **2** 조금 나빠짐 | 식지만 다시 데우면 괜찮다 | 국, 찌개, 소스, 조림, 완성된 채소볶음 |
| **3** 많이 나빠짐 | 데워도 원래대로 안 돌아온다 | 삶은 면, 구운 고기, 튀김, 전, 계란 프라이, 완성된 면 요리 |

- `물 끓이기`는 3으로 둔다. 끓으면 바로 써야 한다.
- 마지막 단계는 완성된 요리를 기준으로 매긴다.
- 모르면 null. 계산할 때 2등급으로 본다.
- 맛과 식감만 보는 등급이다. 1등급이 상온에 오래 둬도 안전하다는 뜻은 아니다. 생고기, 생선, 해산물은 쓰기 직전까지 냉장 보관한다.

### 5. 예시

#### 예시 1

원문: "감자와 버섯을 썰고 팬에 볶는다"

```json
{
  "schedule_steps": [
    {"step_no": 1, "description": "감자와 버섯 썰기", "minutes": 4, "minutes_estimated": true, "uses_burner": false, "cookware": null, "needs_hands": true, "is_prep": true, "wait_level": 1, "depends_on": [], "continuous_from": null},
    {"step_no": 2, "description": "썰어둔 감자와 버섯 볶기", "minutes": 8, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 2, "depends_on": [1], "continuous_from": null}
  ]
}
```

#### 예시 2

원문: "마늘을 썬다. 끓는 물에 파스타면을 8분간 삶는다. 팬에 마늘을 볶아 소스를 만들고 면을 넣어 섞는다."

```json
{
  "schedule_steps": [
    {"step_no": 1, "description": "마늘 썰기", "minutes": 2, "minutes_estimated": true, "uses_burner": false, "cookware": null, "needs_hands": true, "is_prep": true, "wait_level": 1, "depends_on": [], "continuous_from": null},
    {"step_no": 2, "description": "물 끓이기", "minutes": 10, "minutes_estimated": true, "uses_burner": true, "cookware": "냄비", "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [], "continuous_from": null},
    {"step_no": 3, "description": "파스타면 삶기", "minutes": 8, "minutes_estimated": false, "uses_burner": true, "cookware": "냄비", "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [2], "continuous_from": 2},
    {"step_no": 4, "description": "썰어둔 마늘로 소스 볶기", "minutes": 5, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 2, "depends_on": [1], "continuous_from": null},
    {"step_no": 5, "description": "삶은 면과 소스 섞기", "minutes": 2, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 3, "depends_on": [3, 4], "continuous_from": null}
  ]
}
```

#### 예시 3

원문: "스테이크를 굽고 5분간 둔다"

```json
{
  "schedule_steps": [
    {"step_no": 1, "description": "스테이크 굽기", "minutes": 6, "minutes_estimated": true, "uses_burner": true, "cookware": "팬", "needs_hands": true, "is_prep": false, "wait_level": 3, "depends_on": [], "continuous_from": null},
    {"step_no": 2, "description": "스테이크 쉬게 두기", "minutes": 5, "minutes_estimated": false, "uses_burner": false, "cookware": null, "needs_hands": false, "is_prep": false, "wait_level": 3, "depends_on": [1], "continuous_from": null}
  ]
}
```

### 6. 결과 확인

코드로 검사할 것 (실패한 레시피만 다시 요청):

- [ ] 필드가 모두 있고 자료형이 맞는가
- [ ] `minutes`가 1 이상의 정수 또는 null인가
- [ ] `depends_on`, `continuous_from`이 실제 있는 단계를 가리키고 순환하지 않는가
- [ ] `continuous_from`이 `depends_on`에 있고, 두 단계 모두 화구를 쓰며 `cookware`가 같은가
- [ ] `is_prep`이 위의 세 조건과 맞는가

null이 남은 레시피는 사람이 확인하기 전까지 순서표에 쓰지 않는다(`wait_level`의 null은 괜찮다).

사람이 확인할 것:

- [ ] 원문의 조리 동작이 빠지거나 새로 생기지 않았는가
- [ ] 원문에 적힌 시간이 그대로 들어갔는가
- [ ] 동시에 할 수 있는 단계를 `depends_on`으로 잘못 묶지 않았는가
- [ ] 같은 냄비를 이어 쓰는 단계의 `cookware` 이름이 같은가
- [ ] 면, 구운 고기, 튀김의 마지막 단계가 3등급인가
