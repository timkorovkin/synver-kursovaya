from fastapi import APIRouter

from engine.examples import list_examples

router = APIRouter(prefix="/api", tags=["examples"])


@router.get("/examples")
def examples():
    return list_examples()
