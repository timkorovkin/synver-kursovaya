"""Синхронное произведение системы переходов и автомата Бюхи."""


class Product:
    """Узел произведения: (состояние, состояние автомата, счётчик слоя).

    Счётчик слоя вырождает обобщённое условие принятия в обычное: узел
    принимающий, если слой равен k-1 и состояние автомата входит в F_{k-1}.
    В тупиковых состояниях системы добавляется переход-повтор (процесс None),
    чтобы все пути были бесконечными.
    """

    def __init__(self, system, buchi, atom_fns):
        self.sys = system
        self.b = buchi
        self.atoms = atom_fns
        self.k = len(buchi.acc)
        self._label = {}
        self._succ = {}

    def labels(self, s):
        v = self._label.get(s)
        if v is None:
            v = tuple(bool(f(s)) for f in self.atoms)
            self._label[s] = v
        return v

    # Состояние системы подходит узлу автомата, если выполнены его
    # положительные литералы и ложны отрицательные.
    def compat(self, s, q):
        v = self.labels(s)
        return all(v[i] for i in self.b.pos[q]) and not any(v[i] for i in self.b.neg[q])

    # Начальные узлы: начальное состояние системы и совместимые начальные состояния автомата.
    def initial(self):
        s0 = self.sys.initial_state
        return [(s0, q, 0) for q in self.b.init if self.compat(s0, q)]

    def is_accepting(self, node):
        _, q, c = node
        return c == self.k - 1 and q in self.b.acc[self.k - 1]

    # Переходы произведения: шаг системы и допустимый шаг автомата по метке нового состояния;
    # счётчик слоя продвигается при посещении принимающего множества текущего слоя.
    def succ(self, node):
        r = self._succ.get(node)
        if r is not None:
            return r
        s, q, c = node
        c2 = (c + 1) % self.k if q in self.b.acc[c] else c
        steps = self.sys.successors(s)
        # Тупик системы: добавляем повтор состояния, чтобы все пути были бесконечными.
        if not steps:
            steps = [(None, s)]
        r = []
        for p, t in steps:
            for q2 in self.b.succ[q]:
                if self.compat(t, q2):
                    r.append((p, (t, q2, c2)))
        self._succ[node] = r
        return r

    def enabled_procs(self, s):
        return self.sys.enabled(s)
