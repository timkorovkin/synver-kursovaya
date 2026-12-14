from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from engine.runner import run_job

from ..core.config import settings
from ..core.db import get_db
from ..models import ModelVersion, Project, Specification, User
from ..schemas import ModelIn, ModelOut, ProjectIn, ProjectOut, ValidateIn
from .deps import current_user

router = APIRouter(prefix="/api", tags=["projects"])


# Доступ только к своим проектам: чужой проект неотличим от несуществующего.
def own_project(db: Session, user: User, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if p is None or p.owner_id != user.id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Проект не найден"})
    return p


def own_model(db: Session, user: User, model_id: int) -> ModelVersion:
    m = db.get(ModelVersion, model_id)
    if m is None or m.project.owner_id != user.id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Модель не найдена"})
    return m


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Project).where(Project.owner_id == user.id).order_by(Project.updated_at.desc())).all()


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(data: ProjectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = Project(owner_id=user.id, name=data.name, description=data.description)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return own_project(db, user, project_id)


@router.put("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: int, data: ProjectIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = own_project(db, user, project_id)
    p.name, p.description = data.name, data.description
    db.commit()
    db.refresh(p)
    return p


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(own_project(db, user, project_id))
    db.commit()


# Разбор текста до сохранения: ошибки возвращаются списком позиций (код 422).
def _validate(source: str, is_template: bool):
    if len(source.encode()) > settings.MAX_SOURCE_BYTES:
        raise HTTPException(413, detail={"code": "too_large", "message": "Текст модели слишком велик"})
    if is_template:
        res = run_job({"kind": "validate", "source": source, "params": {"template": True}})
        if res.get("status") == "error":
            raise HTTPException(422, detail={"code": "model_error", "message": "Ошибка в шаблоне",
                                             "details": res["errors"]})
        return None
    res = run_job({"kind": "validate", "source": source})
    if res.get("status") == "error":
        raise HTTPException(422, detail={"code": "model_error", "message": "Ошибка в модели",
                                         "details": res["errors"]})
    return res["model"]


@router.post("/models/validate")
def validate(data: ValidateIn, user: User = Depends(current_user)):
    model = _validate(data.source_text, data.is_template)
    return {"ok": True, "model": model}


@router.post("/projects/{project_id}/models", response_model=ModelOut, status_code=201)
# Каждое сохранение создаёт новую версию модели; спецификации берутся из разбора текста.
def save_model(project_id: int, data: ModelIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = own_project(db, user, project_id)
    info = _validate(data.source_text, data.is_template)
    last = db.scalar(select(func.max(ModelVersion.version)).where(ModelVersion.project_id == p.id)) or 0
    m = ModelVersion(project_id=p.id, version=last + 1, is_template=data.is_template, source_text=data.source_text)
    if info:
        for s in info["specs"]:
            m.specifications.append(Specification(name=s["name"], kind=s["kind"], formula=s["formula"]))
    p.updated_at = datetime.now(timezone.utc)
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


@router.get("/models/{model_id}", response_model=ModelOut)
def get_model(model_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return own_model(db, user, model_id)
