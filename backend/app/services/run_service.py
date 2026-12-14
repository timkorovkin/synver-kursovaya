"""Постановка задач и сохранение результатов в базе данных."""
from datetime import datetime, timezone

from ..core.config import settings
from ..core.db import SessionLocal
from ..models import Result, Run, SynthesisResult
from .jobs import jobs


# Пользователь может только ужесточить серверные ограничения.
def clamp_params(params: dict) -> dict:
    """Пользователь может только ужесточать серверные ограничения."""
    p = dict(params or {})
    p["max_states"] = min(int(p.get("max_states", settings.MAX_STATES)), settings.MAX_STATES)
    p["timeout_s"] = min(float(p.get("timeout_s", settings.TASK_TIMEOUT_S)), settings.TASK_TIMEOUT_S)
    if p.get("fairness") not in ("weak", "none"):
        p["fairness"] = "weak"
    p["find_all"] = bool(p.get("find_all", False))
    return p


def start(run_id: int, kind: str, source: str, params: dict):
    payload = {"kind": kind, "source": source, "params": params}
    jobs.submit(run_id, payload, params["timeout_s"], settings.TASK_MEMORY_MB,
                on_start=lambda: _set_status(run_id, "running"),
                on_done=lambda result: _finish(run_id, kind, result))


def _set_status(run_id: int, status: str):
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is not None:
            run.status = status
            db.commit()


# Сохранение результата: статус, статистика, вердикты и контрпримеры либо решения синтеза.
def _finish(run_id: int, kind: str, result: dict):
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        if run is None:
            return
        status = result.get("status")
        run.finished_at = datetime.now(timezone.utc)
        if status == "cancelled":
            run.status = "cancelled"
        elif status == "error":
            run.status = "failed"
            run.error = "; ".join(f"{e['line']}:{e['col']} {e['message']}" for e in result.get("errors", []))
        elif status == "failed":
            run.status = "failed"
            run.error = result.get("error", "")
        else:
            run.status = "done"
            if kind == "verify":
                run.stats = result.get("stats", {})
                for r in result.get("results", []):
                    db.add(Result(run_id=run.id, spec_name=r["spec"], formula=r.get("formula", ""),
                                  verdict=r["verdict"], reason=r.get("reason", "")[:250],
                                  counterexample=r.get("counterexample")))
            else:
                run.stats = result.get("report", {})
                db.add(SynthesisResult(run_id=run.id, outcome=result["status"],
                                       solutions=result.get("solutions", []), report=result.get("report", {})))
        db.commit()
