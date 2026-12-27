# ForifHackathon_2026

냉털 + 레시피북 + 화구 (FORIF 2026-2 해커톤)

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

앱, FastAPI 및 SQLite 서비스 테이블은 다른 담당자의 범위입니다. 여기서는 공공 레시피 수집, 공통 JSONL 가공, 식재료 사전, 임베딩과 하이브리드 검색만 제공합니다. 공공 레시피의 `schedule_steps`는 항상 `[]`입니다.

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
| `data/demo_recipes.json` | 실제 MFDS 레시피 5개 ID·제목·원문 조리 단계, 수집 이후 생성 |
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
