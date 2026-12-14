"""ORM-модели (таблицы базы данных)."""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base

JsonType = JSON().with_variant(JSONB(), "postgresql")


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="user")   # user | admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    max_running: Mapped[int] = mapped_column(Integer, default=2)    # квота одновременных задач
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    projects = relationship("Project", back_populates="owner", cascade="all, delete-orphan")


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    owner = relationship("User", back_populates="projects")
    models = relationship("ModelVersion", back_populates="project", cascade="all, delete-orphan",
                          order_by="ModelVersion.version", lazy="selectin")


# Версия модели: каждое сохранение создаёт новую запись, старые версии остаются доступными.
class ModelVersion(Base):
    """Версия модели (текст SynVer-PL или шаблон синтеза)."""
    __tablename__ = "models"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    is_template: Mapped[bool] = mapped_column(Boolean, default=False)
    source_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    project = relationship("Project", back_populates="models")
    specifications = relationship("Specification", cascade="all, delete-orphan", lazy="selectin")
    runs = relationship("Run", back_populates="model", cascade="all, delete-orphan")


class Specification(Base):
    __tablename__ = "specifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(16))      # ltl | deadlock
    formula: Mapped[str] = mapped_column(Text)


# Запуск проверки или синтеза: статус, параметры, статистика и ссылка на результаты.
class Run(Base):
    __tablename__ = "runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))      # verify | synthesize
    status: Mapped[str] = mapped_column(String(16), default="queued")
    params: Mapped[dict] = mapped_column(JsonType, default=dict)
    stats: Mapped[dict] = mapped_column(JsonType, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    model = relationship("ModelVersion", back_populates="runs")
    results = relationship("Result", cascade="all, delete-orphan", lazy="selectin")
    synthesis = relationship("SynthesisResult", uselist=False, cascade="all, delete-orphan", lazy="selectin")
    __table_args__ = (Index("ix_runs_model_started", "model_id", "started_at"),)


class Result(Base):
    __tablename__ = "results"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    spec_name: Mapped[str] = mapped_column(String(100))
    formula: Mapped[str] = mapped_column(Text, default="")
    verdict: Mapped[str] = mapped_column(String(16))   # holds | violated | unknown
    reason: Mapped[str] = mapped_column(String(255), default="")
    counterexample = mapped_column(JsonType, nullable=True)


class SynthesisResult(Base):
    __tablename__ = "synthesis_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), unique=True)
    outcome: Mapped[str] = mapped_column(String(16))   # found | none | unknown | timeout
    solutions = mapped_column(JsonType, default=list)
    report = mapped_column(JsonType, default=dict)
