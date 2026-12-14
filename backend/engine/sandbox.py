"""Запуск задач в отдельном процессе с ограничением времени и памяти."""
import multiprocessing as mp
import resource

from .runner import run_job


# Дочерний процесс: ограничиваем память и выполняем задачу; результат уходит по каналу.
def _child(conn, payload, memory_mb):
    try:
        if memory_mb:
            limit = int(memory_mb) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        conn.send(run_job(payload))
    except MemoryError:
        conn.send({"status": "failed", "error": "превышен лимит памяти"})
    except Exception as e:   # noqa: BLE001 — задача не должна ронять сервис
        conn.send({"status": "failed", "error": f"{type(e).__name__}: {e}"})
    finally:
        conn.close()


# Задача в отдельном процессе: сбой, нехватка памяти или тайм-аут не влияют на сервис.
class IsolatedJob:
    def __init__(self, payload, timeout_s=60, memory_mb=512):
        self.payload = payload
        self.timeout_s = timeout_s
        self.memory_mb = memory_mb
        self.cancelled = False
        self._proc = None

    def run(self):
        """Блокирующий запуск; возвращает словарь результата."""
        ctx = mp.get_context("fork")
        parent, child = ctx.Pipe(duplex=False)
        self._proc = ctx.Process(target=_child, args=(child, self.payload, self.memory_mb), daemon=True)
        self._proc.start()
        child.close()
        # время с запасом на разбор модели и передачу результата
        # Ждём результат с запасом времени на разбор модели и передачу данных.
        if parent.poll(self.timeout_s + 5):
            try:
                result = parent.recv()
            except EOFError:
                result = {"status": "failed", "error": "процесс задачи завершился аварийно"}
        else:
            result = {"status": "failed", "error": "превышено время выполнения"}
        if self._proc.is_alive():
            self._proc.terminate()
        self._proc.join(2)
        if self.cancelled:
            return {"status": "cancelled"}
        return result

    def cancel(self):
        self.cancelled = True
        if self._proc is not None and self._proc.is_alive():
            self._proc.terminate()
