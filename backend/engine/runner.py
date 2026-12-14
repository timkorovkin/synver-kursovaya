"""Единая точка входа для вычислительных задач (JSON -> JSON)."""
from .codegen import generate
from .errors import ModelError
from .mc.system import build_system
from .synth.cegis import synthesize
from .synth.template import Template
from .verify import verify_source


# Краткое описание модели для интерфейса: процессы, переменные, спецификации.
def describe_model(source):
    sy = build_system(source)
    return {
        "processes": sy.proc_names,
        "variables": [{"name": d.name, "type": d.kind, "lo": d.lo, "hi": d.hi, "init": d.init}
                      for d in sy.var_decl],
        "specs": [{"name": s.name, "kind": s.kind,
                   "formula": "deadlock_free" if s.kind == "deadlock" else s.text}
                  for s in sy.model.specs],
    }


# Единая точка входа: вид задачи, текст модели и параметры -> словарь результата.
def run_job(payload):
    kind = payload.get("kind")
    source = payload.get("source", "")
    params = payload.get("params") or {}
    try:
        if kind == "validate" and params.get("template"):
            t = Template(source)
            return {"status": "done", "ok": True,
                    "template": {"holes": {n: len(a) for n, a in t.holes.items()}, "candidates": t.size()}}
        if kind == "validate":
            return {"status": "done", "ok": True, "model": describe_model(source)}
        if kind == "verify":
            return verify_source(source, params)
        if kind == "synthesize":
            return synthesize(source, params)
        if kind == "codegen":
            return {"status": "done", "code": generate(source, params.get("lang", "python"))}
        return {"status": "error", "errors": [{"line": 0, "col": 0, "message": f"неизвестный вид задачи {kind!r}"}]}
    except ModelError as e:
        return {"status": "error", "errors": [e.to_dict()]}
    except RecursionError:
        return {"status": "failed", "error": "слишком глубокая вложенность"}
