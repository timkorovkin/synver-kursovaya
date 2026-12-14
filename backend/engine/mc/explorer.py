"""Обход достижимых состояний в ширину и проверка безопасности."""
from collections import deque

from ..errors import LimitExceeded


# Обход в ширину даёт кратчайшие пути до каждого состояния, поэтому
# найденные контрпримеры безопасности минимальной длины.
class Explorer:
    def __init__(self, system, limits):
        self.system = system
        self.limits = limits
        self.parent = {}
        self.order = []
        self.transitions = 0
        self.truncated = None   # None | "states" | "timeout"
        self.first_deadlock = None

    # Основной цикл: извлекаем состояние, перебираем переходы, новые состояния
    # запоминаем вместе с родителем и процессом, выполнившим переход.
    def run(self):
        sy, lim = self.system, self.limits
        s0 = sy.initial_state
        self.parent[s0] = None
        self.order.append(s0)
        queue = deque([s0])
        try:
            while queue:
                s = queue.popleft()
                lim.tick()
                succ = sy.successors(s)
                if not succ and self.first_deadlock is None and not sy.terminated(s):
                    self.first_deadlock = s
                for p, t in succ:
                    self.transitions += 1
                    if t not in self.parent:
                        lim.check_states(len(self.parent) + 1)
                        self.parent[t] = (s, p)
                        self.order.append(t)
                        queue.append(t)
        except LimitExceeded as e:
            self.truncated = e.reason
        return self

    def path_to(self, s):
        """Путь [(процесс|None, состояние), ...] от начального состояния."""
        path = []
        while self.parent[s] is not None:
            prev, p = self.parent[s]
            path.append((p, s))
            s = prev
        path.append((None, s))
        path.reverse()
        return path

    # Список order хранит состояния в порядке обнаружения, поэтому первое
    # нарушающее состояние — ближайшее к начальному.
    def find_violation(self, pred):
        """Первое (т.е. ближайшее к началу) состояние, где pred ложно."""
        for s in self.order:
            if not pred(s):
                return s
        return None
