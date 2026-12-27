from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from db import Base, engine
import models  # noqa: F401  (테이블 등록)
from routers import ingredients, recipes, search, analyze, schedules

Base.metadata.create_all(engine)
from db import SessionLocal
from foods import seed_foods
with SessionLocal() as _db:
    seed_foods(_db)

app = FastAPI(title="냉털 + 레시피북 + 화구")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"ok": True}


# /recipes/search, /recipes/analyze 를 /recipes/{id} 보다 먼저 등록
app.include_router(ingredients.router)
app.include_router(search.router)
app.include_router(analyze.router)
app.include_router(recipes.router)
app.include_router(schedules.router)
