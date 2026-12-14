"""Построение автомата Бюхи по формуле LTL (алгоритм Герта–Пеледа–Варди–Вольпера).

Вход — формула в нормальной форме отрицаний. Результат — обобщённый
автомат Бюхи, состояния которого размечены литералами.
"""
import itertools


# Обобщённый автомат Бюхи: состояния размечены литералами, acc — список принимающих множеств.
class Buchi:
    def __init__(self):
        self.n = 0
        self.init = []
        self.succ = []
        self.pos = []
        self.neg = []
        self.acc = []      # список множеств принимающих состояний


def _subformulas(f, acc):
    acc.add(f)
    if f[0] in ("and", "or", "U", "R"):
        _subformulas(f[1], acc)
        _subformulas(f[2], acc)
    elif f[0] == "X":
        _subformulas(f[1], acc)


# Алгоритм GPVW: узлы раскрываются по правилам для каждой связки;
# узлы с одинаковыми old и next сливаются, объединяя множества входящих рёбер.
def build_buchi(phi):
    INIT = -1
    counter = itertools.count()
    nodes = {}            # (old, next) -> [id, incoming:set]
    work = [(frozenset([INIT]), (phi,), frozenset(), frozenset())]
    while work:
        incoming, new, old, nxt = work.pop()
        if not new:
            key = (old, nxt)
            if key in nodes:
                nodes[key][1] |= set(incoming)
            else:
                nid = next(counter)
                nodes[key] = [nid, set(incoming)]
                work.append((frozenset([nid]), tuple(sorted(nxt, key=repr)), frozenset(), frozenset()))
            continue
        eta, rest = new[0], new[1:]

        def add(lst, extra):
            out = list(lst)
            for g in extra:
                if g not in old and g not in out:
                    out.append(g)
            return tuple(out)

        op = eta[0]
        if op == "true":
            work.append((incoming, rest, old | {eta}, nxt))
        elif op == "false":
            continue
        elif op == "ap":
            if ("nap", eta[1]) in old:
                continue
            work.append((incoming, rest, old | {eta}, nxt))
        elif op == "nap":
            if ("ap", eta[1]) in old:
                continue
            work.append((incoming, rest, old | {eta}, nxt))
        elif op == "and":
            work.append((incoming, add(rest, [eta[1], eta[2]]), old | {eta}, nxt))
        elif op == "or":
            work.append((incoming, add(rest, [eta[1]]), old | {eta}, nxt))
            work.append((incoming, add(rest, [eta[2]]), old | {eta}, nxt))
        # μ U ψ: либо ψ выполнено сейчас, либо выполнено μ, а μ U ψ — в следующем состоянии.
        elif op == "U":
            mu, psi = eta[1], eta[2]
            work.append((incoming, add(rest, [mu]), old | {eta}, nxt | {eta}))
            work.append((incoming, add(rest, [psi]), old | {eta}, nxt))
        # μ R ψ: ψ выполнено сейчас и либо выполнено μ, либо μ R ψ верно в следующем состоянии.
        elif op == "R":
            mu, psi = eta[1], eta[2]
            work.append((incoming, add(rest, [psi]), old | {eta}, nxt | {eta}))
            work.append((incoming, add(rest, [mu, psi]), old | {eta}, nxt))
        elif op == "X":
            work.append((incoming, rest, old | {eta}, nxt | {eta[1]}))
        else:
            raise ValueError(op)

    b = Buchi()
    b.n = len(nodes)
    b.succ = [[] for _ in range(b.n)]
    b.pos = [frozenset()] * b.n
    b.neg = [frozenset()] * b.n
    olds = [None] * b.n
    for (old, _), (nid, inc) in nodes.items():
        olds[nid] = old
        b.pos[nid] = frozenset(f[1] for f in old if f[0] == "ap")
        b.neg[nid] = frozenset(f[1] for f in old if f[0] == "nap")
        for i in inc:
            if i == INIT:
                b.init.append(nid)
            else:
                b.succ[i].append(nid)
    b.init.sort()
    subs = set()
    _subformulas(phi, subs)
    untils = sorted((f for f in subs if f[0] == "U"), key=repr)
    # Условие принятия для каждой подформулы U: обещание ψ обязано когда-нибудь выполниться.
    for u in untils:
        b.acc.append({n for n in range(b.n) if u not in olds[n] or u[2] in olds[n]})
    if not b.acc:
        b.acc.append(set(range(b.n)))
    return b
