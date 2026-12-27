import logging
import sys
import threading
from pathlib import Path

# 저장소 루트의 recipe_rag 패키지를 불러오기 위해
sys.path.append(str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from db import Base, engine
import models  # noqa: F401  (테이블 등록)
from routers import analyses, ingredients, recipes, search, analyze, schedules

Base.metadata.create_all(engine)
from db import SessionLocal
from foods import seed_foods
from load_recipes import load_recipes
with SessionLocal() as _db:
    seed_foods(_db)
    load_recipes(_db)
    analyses.fail_interrupted(_db)


def _warm_up():
    """첫 검색이 20초쯤 걸리지 않도록 서버 시작 때 검색기를 미리 만든다."""
    try:
        from recipe_rag.search import get_searcher
        get_searcher()
        logging.getLogger("uvicorn.error").info("recipe search ready")
    except Exception as e:
        logging.getLogger("uvicorn.error").warning("recipe search unavailable: %r", e)


threading.Thread(target=_warm_up, daemon=True).start()

app = FastAPI(title="냉털 + 레시피북 + 화구")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"ok": True}


# /recipes/search, /recipes/analyze 를 /recipes/{id} 보다 먼저 등록
app.include_router(ingredients.router)
app.include_router(search.router)
app.include_router(analyze.router)
app.include_router(analyses.router)
app.include_router(recipes.router)
app.include_router(schedules.router)
