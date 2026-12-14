"""Схемы запросов и ответов (Pydantic v2)."""
from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Credentials(BaseModel):
    email: str = Field(pattern=EMAIL_RE, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    role: str
    is_active: bool
    max_running: int


class UserPatch(BaseModel):
    role: Optional[str] = Field(default=None, pattern="^(user|admin)$")
    is_active: Optional[bool] = None
    max_running: Optional[int] = Field(default=None, ge=0, le=50)


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class ModelIn(BaseModel):
    source_text: str = Field(max_length=64 * 1024)
    is_template: bool = False


class SpecOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    kind: str
    formula: str


class ModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    version: int
    is_template: bool
    source_text: str
    created_at: datetime
    specifications: List[SpecOut] = []


class ModelBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    is_template: bool
    created_at: datetime


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str
    created_at: datetime
    updated_at: datetime
    models: List[ModelBrief] = []


class ValidateIn(BaseModel):
    source_text: str = Field(max_length=64 * 1024)
    is_template: bool = False


class RunIn(BaseModel):
    model_id: int
    kind: str = Field(pattern="^(verify|synthesize)$")
    params: dict = Field(default_factory=dict)


class ResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    spec_name: str
    formula: str
    verdict: str
    reason: str = ""
    counterexample: Optional[Any] = None


class SynthesisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    outcome: str
    solutions: Any = []
    report: Any = {}


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    model_id: int
    kind: str
    status: str
    params: Any = {}
    stats: Any = {}
    error: str = ""
    started_at: datetime
    finished_at: Optional[datetime] = None
    results: List[ResultOut] = []
    synthesis: Optional[SynthesisOut] = None
