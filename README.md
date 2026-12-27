# 요리 앱

화구 수에 맞춰 메뉴 2개를 가장 효율적으로 만드는 순서를 알려주는 앱.

| 문서 | 내용 |
| --- | --- |
| 이 문서 | 만드는 것, 서버와 앱 실행 |
| [docs/SCHEMA.md](docs/SCHEMA.md) | DB 스키마, 레시피 JSON, API |
| [docs/SCHEDULING.md](docs/SCHEDULING.md) | 레시피 데이터 수집·검색, 조리단계 변환 기준과 예상 시간표, 순서 계산 기준 |

형식을 바꿀 때는 해당 문서를 먼저 고치고 팀 채팅방에 알린다. API 키는 GitHub에 올리지 않는다.

## 만드는 것

1. **냉장고**: 재료 직접 등록·삭제
2. **레시피**: 공공 API로 받은 레시피 보기 + 글이나 영상 링크를 AI로 변환해 내 레시피로 저장. 필요한 재료가 내 냉장고에 있는지 표시
3. **조리 순서**: 레시피와 화구 수(1 / 2 / 3개 이상)를 고르면 효율적인 순서 제시

- 외부 API 레시피는 앱에서 매번 부르지 않고, 가공한 결과를 DB에 미리 넣는다.
- 메뉴는 한 번에 최대 2개까지 고른다.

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
