from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.post("/recipes/analyze")
def analyze_recipe():
    raise HTTPException(501, "not implemented")
