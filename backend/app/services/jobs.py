"""Диспетчер вычислительных задач: очередь, лимит параллелизма, отмена."""
import threading

from engine.sandbox import IsolatedJob


# Диспетчер: семафор ограничивает число одновременно выполняемых задач,
# каждая задача получает отдельный процесс и может быть отменена.
class JobManager:
    def __init__(self, workers):
        self._sem = threading.BoundedSemaphore(max(1, workers))
        self._jobs = {}
        self._lock = threading.Lock()

    def submit(self, job_id, payload, timeout_s, memory_mb, on_start, on_done):
        job = IsolatedJob(payload, timeout_s=timeout_s, memory_mb=memory_mb)
        with self._lock:
            self._jobs[job_id] = job

        # Ожидание свободного места, запуск, обратные вызовы о начале и завершении.
        def target():
            try:
                with self._sem:
                    if job.cancelled:
                        result = {"status": "cancelled"}
                    else:
                        on_start()
                        result = job.run()
            except Exception as e:   # noqa: BLE001
                result = {"status": "failed", "error": f"{type(e).__name__}: {e}"}
            finally:
                with self._lock:
                    self._jobs.pop(job_id, None)
            on_done(result)

        t = threading.Thread(target=target, daemon=True)
        t.start()
        return t

    def cancel(self, job_id):
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            return False
        job.cancel()
        return True

    def active(self):
        with self._lock:
            return len(self._jobs)


from ..core.config import settings  # noqa: E402

jobs = JobManager(settings.WORKERS)
