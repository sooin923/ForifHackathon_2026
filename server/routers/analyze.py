import logging
from typing import Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from foods import find_food_id
from recipe_parse import parse_text
from recipe_rag.schedule_service import convert_recipe

router = APIRouter()
log = logging.getLogger("uvicorn.error")

MAX_TEXT = 20_000
YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
FIELDS = ("title", "category", "servings", "servings_raw", "cooking_time", "cooking_time_raw",
          "difficulty", "ingredients_raw")


class AnalyzeIn(BaseModel):
    text: Optional[str] = None
    url: Optional[str] = None


def _from_video(url):
    try:
        from video.import_video import import_video  # 키나 패키지가 없어도 나머지 서버는 켜지게 여기서 부른다
    except Exception as e:
        log.warning("video import unavailable: %r", e)
        raise HTTPException(503, "영상 분석을 아직 쓸 수 없습니다. 레시피 글을 붙여 넣어 주세요.")
    return import_video(url, None)


def _draft(found, url):
    """AI 결과를 POST /recipes에 그대로 보낼 수 있는 모양으로 맞춘다."""
    steps = sorted(found["steps"], key=lambda s: s["order_no"])
    steps = [s["description"].strip() for s in steps if s["description"].strip()]
    names = [(i["name"].strip(), i.get("amount") or None) for i in found["ingredients"] if i["name"].strip()]
    return {"source": "user", **{k: found.get(k) for k in FIELDS}, "title": (found.get("title") or "").strip(),
            "ingredients": [{"name": n, "food_id": find_food_id(None, n), "amount": a} for n, a in names],
            "steps": [{"order_no": n, "description": s} for n, s in enumerate(steps, 1)],
            "embed_text": None, "source_url": url, "image_url": None, "schedule_steps": []}


def check_input(body: AnalyzeIn):
    """(text, url). 하나는 빈 문자열이다. 분석할 수 없는 입력이면 422."""
    text, url = (body.text or "").strip(), (body.url or "").strip()
    if bool(text) == bool(url):
        raise HTTPException(422, "text와 url 중 하나만 보내 주세요")
    if len(text) > MAX_TEXT:
        raise HTTPException(422, f"글이 너무 깁니다. {MAX_TEXT:,}자까지 분석할 수 있습니다")
    if url:
        try:
            parts = urlsplit(url)
            valid = parts.scheme in ("http", "https") and parts.hostname in YOUTUBE
        except ValueError:
            valid = False
        if not valid:
            raise HTTPException(422, "YouTube 영상 주소를 보내 주세요")
    return text, url


@router.post("/recipes/analyze")
def analyze_recipe(body: AnalyzeIn):
    text, url = check_input(body)
    try:
        recipe = _draft(_from_video(url) if url else parse_text(text), url or None)
        if not recipe["title"] or not recipe["steps"]:
            raise HTTPException(422, "레시피를 찾지 못했습니다. 재료와 조리 방법이 있는지 확인해 주세요")
        recipe["schedule_steps"] = convert_recipe(recipe)
    except HTTPException:
        raise
    except Exception as e:  # 키 없음, 연결 실패, AI 답이 규칙에 안 맞음
        log.warning("analyze failed: %r", e)
        raise HTTPException(502, "AI 분석에 실패했습니다. 잠시 후 다시 시도해 주세요")
    return recipe
