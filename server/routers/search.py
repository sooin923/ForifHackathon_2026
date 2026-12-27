from fastapi import APIRouter, HTTPException

router = APIRouter()


def add_recipe(recipe: dict):
    """RAG 색인 담당이 구현. 지금은 stub."""
    raise NotImplementedError


@router.post("/recipes/search")
def search_recipes():
    raise HTTPException(501, "not implemented")
