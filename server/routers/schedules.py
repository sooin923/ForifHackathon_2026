from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.post("/schedules")
def make_schedule():
    raise HTTPException(501, "not implemented")
