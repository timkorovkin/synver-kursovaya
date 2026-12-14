"""Точка входа: uvicorn app.main:app"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import admin, auth, examples, projects, runs
from .core.config import settings
from .core.db import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="SynVer", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, projects.router, runs.router, examples.router, admin.router):
    app.include_router(r)


@app.exception_handler(HTTPException)
# Единый формат ошибок: code, message и необязательные details.
async def http_error(_: Request, exc: HTTPException):
    """Единый формат ошибок: {"code": ..., "message": ..., "details": ...}."""
    d = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=d)


@app.get("/api/health")
def health():
    return {"status": "ok"}
