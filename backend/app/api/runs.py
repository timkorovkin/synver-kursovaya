from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from engine.codegen import generate
from engine.errors import ModelError

from ..core.config import settings
from ..core.db import get_db
from ..models import Run, User
from ..schemas import RunIn, RunOut
from ..services import run_service
from ..services.jobs import jobs
from .deps import current_user
from .projects import own_model

router = APIRouter(prefix="/api", tags=["runs"])


def own_run(db: Session, user: User, run_id: int) -> Run:
    r = db.get(Run, run_id)
    if r is None or r.user_id != user.id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Запуск не найден"})
    return r


@router.post("/runs", response_model=RunOut, status_code=202)
# Проверки перед запуском: права на модель, соответствие вида задачи и модели, квота задач.
def create_run(data: RunIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    model = own_model(db, user, data.model_id)
    if data.kind == "synthesize" and not model.is_template:
        raise HTTPException(422, detail={"code": "not_template", "message": "Для синтеза нужен шаблон с дырками"})
    if data.kind == "verify" and model.is_template:
        raise HTTPException(422, detail={"code": "is_template", "message": "Шаблон нельзя проверять; запустите синтез"})
    active = db.scalar(select(func.count()).select_from(Run).where(
        Run.user_id == user.id, Run.status.in_(("queued", "running")))) or 0
    if active >= user.max_running:
        raise HTTPException(429, detail={"code": "quota", "message": "Исчерпан лимит одновременных задач"})
    params = run_service.clamp_params(data.params)
    run = Run(model_id=model.id, user_id=user.id, kind=data.kind, status="queued", params=params)
    db.add(run)
    db.commit()
    db.refresh(run)
    run_service.start(run.id, data.kind, model.source_text, params)
    return run


@router.get("/runs", response_model=list[RunOut])
def list_runs(model_id: int = Query(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_model(db, user, model_id)
    return db.scalars(select(Run).where(Run.model_id == model_id, Run.user_id == user.id)
                      .order_by(Run.started_at.desc()).limit(50)).all()


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return own_run(db, user, run_id)


@router.delete("/runs/{run_id}", status_code=202)
def cancel_run(run_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = own_run(db, user, run_id)
    if run.status in ("queued", "running"):
        jobs.cancel(run.id)
    return {"status": "cancelling"}


@router.get("/runs/{run_id}/code")
def run_code(run_id: int, lang: str = Query("python", pattern="^(python|go|promela)$"),
             solution: int = Query(0, ge=0), user: User = Depends(current_user), db: Session = Depends(get_db)):
    run = own_run(db, user, run_id)
    if run.kind == "synthesize":
        sols = (run.synthesis.solutions if run.synthesis else None) or []
        if solution >= len(sols):
            raise HTTPException(404, detail={"code": "no_solution", "message": "Решение не найдено"})
        source = sols[solution]["source"]
    else:
        source = run.model.source_text
    try:
        return {"lang": lang, "code": generate(source, lang)}
    except (ModelError, ValueError) as e:
        raise HTTPException(422, detail={"code": "codegen_failed", "message": str(e)})
