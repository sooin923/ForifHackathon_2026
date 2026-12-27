"""앱을 꺼도 이어지는 AI 분석. 작업을 DB에 남기고 뒤에서 돌린다.

running -> ready(확인·수정 대기) 또는 failed(다시 시도 가능). 레시피로 저장하면 지운다.
"""
import json
import logging
import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from db import SessionLocal, get_db
from models import Analysis
from routers.analyze import AnalyzeIn, analyze_recipe, check_input
from routers.recipes import RecipeIn

router = APIRouter()
log = logging.getLogger("uvicorn.error")
_slots = threading.Semaphore(2)  # 한꺼번에 돌리는 분석 수. 나머지는 차례를 기다린다


def fail_interrupted(db: Session):
    """서버가 꺼지면서 멈춘 분석을 다시 시도할 수 있게 한다. 서버를 켤 때 부른다."""
    db.query(Analysis).filter_by(status="running").update(
        {"status": "failed", "error": "서버가 꺼져서 분석이 중단됐습니다. 다시 시도해 주세요"})
    db.commit()


def _run(id_, text, url):
    with _slots:
        try:
            draft = analyze_recipe(AnalyzeIn(text=text, url=url))
            result = {"status": "ready", "draft": json.dumps(draft, ensure_ascii=False)}
        except HTTPException as e:
            result = {"status": "failed", "error": e.detail}
        except Exception as e:
            log.warning("analysis %s failed: %r", id_, e)
            result = {"status": "failed", "error": "AI 분석에 실패했습니다. 잠시 후 다시 시도해 주세요"}
    with SessionLocal() as db:  # 그사이 지운 작업이면 아무 행도 바뀌지 않는다
        db.query(Analysis).filter_by(id=id_, status="running").update(result)
        db.commit()


def _start(a: Analysis):
    # 서버를 끌 때 분석이 끝나기를 기다리지 않도록 daemon으로 돌린다
    threading.Thread(target=_run, args=(a.id, a.text, a.url), daemon=True).start()


def _out(a: Analysis, full=False):
    draft = json.loads(a.draft) if a.draft else None
    out = {"id": a.id, "status": a.status, "title": (draft or {}).get("title") or None,
           "preview": a.url or " ".join(a.text[:200].split())[:60], "error": a.error, "created_at": a.created_at}
    return {**out, "draft": draft} if full else out


def _get(db: Session, id_: int) -> Analysis:
    a = db.get(Analysis, id_)
    if not a:
        raise HTTPException(404, "분석을 찾을 수 없습니다")
    return a


@router.post("/analyses", status_code=202)
def start_analysis(body: AnalyzeIn, db: Session = Depends(get_db)):
    text, url = check_input(body)
    a = Analysis(text=text or None, url=url or None, status="running")
    db.add(a)
    db.commit()
    _start(a)
    return _out(a)


@router.get("/analyses")
def list_analyses(db: Session = Depends(get_db)):
    return [_out(a) for a in db.query(Analysis).order_by(Analysis.id.desc())]


@router.get("/analyses/{id_}")
def get_analysis(id_: int, db: Session = Depends(get_db)):
    return _out(_get(db, id_), full=True)


@router.put("/analyses/{id_}/draft", status_code=204)
def save_draft(id_: int, body: RecipeIn, db: Session = Depends(get_db)):
    """고치던 내용을 임시 저장한다. 덜 채운 내용도 받는다."""
    if _get(db, id_).status != "ready":
        raise HTTPException(409, "분석이 끝난 뒤에 수정할 수 있습니다")
    draft = json.dumps(body.model_dump(exclude={"analysis_id"}), ensure_ascii=False)
    db.query(Analysis).filter_by(id=id_, status="ready").update({"draft": draft})
    db.commit()


@router.post("/analyses/{id_}/retry", status_code=202)
def retry_analysis(id_: int, db: Session = Depends(get_db)):
    a = _get(db, id_)
    # 두 번 눌러도 한 번만 시작하도록 failed였던 행을 바꾼 요청만 분석을 돌린다
    changed = db.query(Analysis).filter_by(id=id_, status="failed").update({"status": "running", "error": None})
    db.commit()
    if not changed:
        raise HTTPException(409, "실패한 분석만 다시 시도할 수 있습니다")
    db.refresh(a)
    _start(a)
    return _out(a)


@router.delete("/analyses/{id_}", status_code=204)
def delete_analysis(id_: int, db: Session = Depends(get_db)):
    db.delete(_get(db, id_))
    db.commit()
