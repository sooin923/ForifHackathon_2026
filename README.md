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
