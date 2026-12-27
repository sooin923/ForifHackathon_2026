# 스키마와 API

앱, 서버, 데이터 담당 모두 이 형식을 따른다. 순서표 점수 계산은 [조리 순서 계산 기준](SCHEDULING.md#조리-순서-계산-기준)에 있다.

## DB 스키마 (SQLite)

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
CREATE TABLE analyses (         -- 뒤에서 돌리는 AI 분석. 레시피로 저장하면 지운다
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  text TEXT,                    -- text와 url 중 하나만 있다
  url TEXT,
  status TEXT NOT NULL CHECK (status IN ('running', 'ready', 'failed')),
  error TEXT,                   -- failed일 때 이유
  draft TEXT,                   -- ready일 때 레시피 JSON. 앱에서 고친 내용으로 덮어쓴다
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
  minutes INTEGER,                         -- 공공 레시피 변환은 1 이상의 정수, 기타 미확인은 null 허용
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

## 레시피 JSON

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

### 레시피 데이터 작성 규칙

- `id`: `mfds_{번호}`, `mafra_{번호}`. 사용자가 저장한 레시피는 `user_{번호}`.
- 없는 값은 null. 추측 금지.
- 재료는 `food_id`로 통일한다(`name_norm`은 쓰지 않음). 한번 부여한 `food_id`는 바꾸지 않고, 사전에 없는 재료는 null로 둔다.
- 재료명과 분량은 원문을 보존한다.
- `servings`는 숫자, `cooking_time`은 분 단위 숫자. 확정할 수 없으면 null로 두고 원문은 `_raw`에 넣는다.
- 대파/쪽파, 고기 부위, 두부 종류는 합치지 않고 서로 다른 재료로 둔다. 파스타면과 스파게티면처럼 범주와 종류의 관계도 동의어로 합치지 않는다.
- `embed_text`에는 메뉴명, 음식 유형, 조리법, 주요 재료를 넣는다.
- 무작위 30개를 원문과 비교해 파싱을 검수한다. `steps`는 원문 그대로 두고, 쪼갠 단계는 `schedule_steps`에만 넣는다.
- 공공 레시피를 수집할 때 `schedule_steps`는 `[]`로 두고, 나중에 AI가 [조리단계 변환 기준](SCHEDULING.md#조리단계-변환-기준-steps---schedule_steps)으로 `steps`를 변환해 채운다.
- 추측 금지의 예외는 `minutes`뿐이다. 공공 레시피의 변환 단계는 원문 시간, [소요 시간 표](SCHEDULING.md#2-소요-시간-minutes), 문맥 기반 예상값 순서로 모든 시간을 1 이상의 정수로 채운다. 예상값은 `minutes_estimated: true`로 둔다. 원문 단계가 없으면 `schedule_steps: []`를 유지한다.
- `uses_burner`, `needs_hands`, `is_prep`은 확인하지 못했으면 null. false와 구분한다.
- 단계별 예상 시간의 합으로 `cooking_time`을 덮어쓰지 않는다.
- `has_schedule`은 저장하지 않고 서버가 계산한다. `schedule_steps`가 있고 `minutes`, `uses_burner`, `needs_hands`, `is_prep`에 null이 없으면 true. 앱은 false인 레시피를 순서표 메뉴로 고를 수 없게 한다.

## API

| API | 하는 일 |
| --- | --- |
| `GET /ingredients` | 내 재료 목록 |
| `POST /ingredients` | 재료 추가. 서버가 이름으로 food_id를 찾는다 |
| `PATCH /ingredients/{id}` | 재료 수량 수정. 바뀐 재료를 돌려준다 |
| `DELETE /ingredients/{id}` | 재료 삭제 |
| `GET /recipes?q=파스타` | 레시피 목록, 제목 검색. 레시피마다 `has_schedule`(순서표를 만들 수 있는지) 포함 |
| `POST /recipes/search` | RAG 검색. 자연어 + 보유 재료로 추천 |
| `GET /recipes/{id}` | 위 레시피 JSON + 재료마다 `in_fridge` |
| `POST /recipes/analyze` | 글이나 영상 링크를 AI로 변환. 저장하지 않고 id 없는 레시피 JSON을 반환 |
| `POST /analyses` | 위 분석을 서버 뒤에서 시작. 바로 응답하고 앱을 꺼도 계속한다 |
| `GET /analyses`, `GET /analyses/{id}` | 분석 목록, 상세(`draft` 포함) |
| `PUT /analyses/{id}/draft` | 고치던 내용 임시 저장 |
| `POST /analyses/{id}/retry` | 실패한 분석 다시 시도 |
| `DELETE /analyses/{id}` | 분석 삭제(진행 중이면 결과를 버린다) |
| `POST /recipes` | 확인·수정한 레시피 저장. 저장 후 `add_recipe(recipe)`로 검색 색인에 추가 |
| `POST /schedules` | 레시피들 + 화구 수 -> 순서표 (서버에서 계산하는 안) |

`POST /ingredients` 요청

```json
{"name": "달걀", "amount": "10개"}
```

`PATCH /ingredients/{id}` 요청. `amount`가 null이거나 비어 있으면 수량을 지운다.

```json
{"amount": "3개"}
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
    "id": "mfds_123", "title": "두부 된장국", "image_url": null, "cooking_time": 20, "score": 0.92, "has_schedule": false,
    "ingredients": [
      {"name": "두부", "food_id": 60, "amount": "1/2모", "in_fridge": true},
      {"name": "된장", "food_id": 50, "amount": "1큰술", "in_fridge": false}
    ]
  }
]
```

 `add_recipe`가 실패해도 레시피 저장은 유지한다.

`POST /recipes`는 저장할 수 없는 레시피면 422 오류와 이유를 돌려주고 아무것도 저장하지 않는다. 제목·재료 이름이 비었을 때, `order_no`나 `step_no`가 겹칠 때, `depends_on`이 없는 단계를 가리키거나 앞뒤 관계가 맞물릴 때 등이다. `schedule_steps`의 null은 허용하며 `has_schedule`만 false가 된다.

```json
{"detail": "레시피를 저장할 수 없습니다\nschedule_steps 1단계: depends_on이 없는 단계를 가리킵니다"}
```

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

응답은 `id`만 없는 위 레시피 JSON이고 `schedule_steps`까지 채워져 있다. 확인·수정한 뒤 그대로 `POST /recipes`로 보내면 된다. AI를 두 번 부르므로 오래 걸릴 수 있다. 실패하면 `detail`에 이유를 담아 돌려준다.

| 상태 | 뜻 |
| --- | --- |
| 422 | 요청이 잘못됐거나 글에서 레시피를 찾지 못함 |
| 502 | AI 호출이나 변환 실패. 다시 시도할 수 있다 |
| 503 | 서버에서 영상 분석을 쓸 수 없음(패키지나 설정 문제) |

앱은 응답을 기다리는 `/recipes/analyze` 대신 `/analyses`를 쓴다. `POST /analyses` 요청은 `/recipes/analyze`와 같고, 202와 함께 작업을 돌려준다.

```json
{"id": 1, "status": "running", "title": null, "preview": "면을 8분 삶고...", "error": null, "created_at": "2026-12-27 10:31:26"}
```

- `status`: `running`(분석 중) → `ready`(확인·수정 대기) 또는 `failed`(`error`에 이유). 앱은 `running`이 있는 동안 4초마다 목록을 다시 받는다.
- `ready`가 되면 `GET /analyses/{id}`의 `draft`에 `/recipes/analyze` 응답과 같은 레시피 JSON이 들어 있다. `PUT /analyses/{id}/draft`에는 고친 레시피 JSON 전체를 보낸다. 제목이 비어 있는 등 덜 채운 내용도 받는다.
- 저장할 때 `POST /recipes`에 `analysis_id`를 함께 보내면 저장과 동시에 그 분석을 지운다. 이미 저장했거나 지운 분석이면 409이고 저장하지 않는다.
- 분석은 한꺼번에 2개까지 돌리고 나머지는 `running` 상태로 차례를 기다린다. 서버가 꺼지면 멈추며, 다시 켤 때 `failed`로 바뀐다.

`POST /recipes`에 `steps`는 있고 `schedule_steps`가 비어 있으면(직접 입력했거나 조리 단계를 고친 경우) 서버가 저장을 먼저 끝내고, 응답을 보낸 뒤 순서표 단계를 만들어 넣는다. 끝나면 `GET /recipes`의 `has_schedule`이 true가 된다. 변환에 실패하거나 확인하지 못한 값이 있으면 false로 남는다.

`POST /schedules` 요청. 화구 3개 이상은 3으로 보낸다.

```json
{"recipe_ids": ["user_1", "mfds_123"], "burners": 2, "prep_mode": "before"}
```

`prep_mode`는 손질(`is_prep`) 단계를 언제 할지다. 보내지 않으면 `before`다.

| 값 | 뜻 | 응답 |
| --- | --- | --- |
| `before` | 손질을 모두 끝내고 조리 시작 | 손질은 `prep`에 들어간다. `total_minutes`에 손질 시간은 빠져 있다 |
| `during` | 조리 중 손이 비는 시간에 손질 | `prep`은 빈 배열이고 손질도 `items`에 시각과 함께 들어간다. `total_minutes`에 손질 시간도 들어 있다 |

`POST /schedules` 응답. start와 end는 시작 후 몇 분인지, burner는 화구 번호(불을 안 쓰면 null)이다. `before`일 때 `is_prep` 단계는 시각 없이 `prep`에 할 순서대로 담고, `items`에는 넣지 않는다. `items`의 `is_prep`은 손질 단계인지를 나타낸다(`before`면 항상 false). `title`은 요리 이름, `cookware`는 조리도구(없으면 null)이다. `minutes_estimated`가 true면 앱에서 "예상 시간"으로 표시한다.

```json
{
  "total_minutes": 18,
  "prep": [
    {"recipe_id": "user_1", "title": "파스타", "step_no": 1, "description": "마늘 썰기", "minutes": 3, "minutes_estimated": true, "cookware": null, "needs_hands": true}
  ],
  "items": [
    {"recipe_id": "user_1", "title": "파스타", "step_no": 2, "description": "물 끓이기", "start": 0, "end": 10, "minutes_estimated": true, "burner": 1, "cookware": "냄비", "needs_hands": false, "is_prep": false}
  ]
}
```

`schedule_steps`가 비어 있거나 `minutes`, `uses_burner`, `needs_hands`, `is_prep` 중 null이 있으면 422 오류와 함께 해당 레시피나 단계 목록을 돌려준다. 단계의 앞뒤 관계가 잘못됐을 때도 같다. `step_no`가 null이면 레시피 전체의 문제다.

```json
{"detail": {"message": "순서표를 만들 수 없습니다", "problems": [{"recipe_id": "mfds_123", "step_no": null, "reason": "schedule_steps가 비어 있습니다"}]}}
```
