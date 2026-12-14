"""Ограничения на ресурсы одной проверки."""
import time

from .errors import LimitExceeded


class Limits:
    def __init__(self, max_states=1_000_000, timeout_s=60.0):
        self.max_states = max_states
        self.deadline = time.monotonic() + timeout_s if timeout_s else None
        self._ticks = 0

    # Время проверяется раз в 256 вызовов, чтобы не замедлять горячие циклы.
    def tick(self):
        """Дешёвая проверка времени: вызывается из горячих циклов."""
        self._ticks += 1
        if self.deadline is not None and (self._ticks & 255) == 0:
            if time.monotonic() > self.deadline:
                raise LimitExceeded("timeout")

    def check_states(self, n):
        if n > self.max_states:
            raise LimitExceeded("states")
