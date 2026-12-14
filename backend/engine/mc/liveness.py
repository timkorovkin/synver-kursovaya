"""Поиск принимающего цикла: вложенный DFS и SCC (Тарьян) со справедливостью."""
from collections import deque


# Внешний обход ищет принимающие узлы; в порядке возврата из каждого запускается
# внутренний обход, ищущий путь обратно к этому узлу (цикл через принимающий узел).
def nested_dfs(prod, limits):
    """Вложенный поиск в глубину (Курку–Варди–Вольпер–Яннакакис).
    Возвращает (prefix, loop) или None. prefix — [(процесс, узел)] от начала
    до заселённого принимающего узла включительно, loop — путь по циклу,
    замыкающийся на этом узле."""
    visited1, visited2 = set(), set()

    # Внутренний обход общий для всех запусков: множество visited2 не очищается,
    # что сохраняет линейное время (свойство обхода в порядке возврата).
    def inner(seed):
        visited2.add(seed)
        stack = [(seed, iter(prod.succ(seed)), None)]
        while stack:
            node, it, _ = stack[-1]
            advanced = False
            for p, nxt in it:
                limits.tick()
                if nxt == seed:
                    loop = [(pp, nn) for (nn, _i, pp) in stack[1:]]
                    loop.append((p, seed))
                    return loop
                if nxt not in visited2:
                    visited2.add(nxt)
                    limits.check_states(len(visited1) + len(visited2))
                    stack.append((nxt, iter(prod.succ(nxt)), p))
                    advanced = True
                    break
            if not advanced:
                stack.pop()
        return None

    for init in prod.initial():
        if init in visited1:
            continue
        visited1.add(init)
        stack = [(init, iter(prod.succ(init)), None)]
        while stack:
            node, it, _ = stack[-1]
            advanced = False
            for p, nxt in it:
                limits.tick()
                if nxt not in visited1:
                    visited1.add(nxt)
                    limits.check_states(len(visited1) + len(visited2))
                    stack.append((nxt, iter(prod.succ(nxt)), p))
                    advanced = True
                    break
            if advanced:
                continue
            if prod.is_accepting(node):
                loop = inner(node)
                if loop:
                    prefix = [(pp, nn) for (nn, _i, pp) in stack]
                    return prefix, loop, len(visited1) + len(visited2)
            stack.pop()
    return None, None, len(visited1) + len(visited2)


# Сначала строится достижимая часть произведения с рёбрами, помеченными процессами,
# затем компоненты сильной связности ищутся алгоритмом Тарьяна.
def fair_scc_search(prod, limits, fair=True):
    """Поиск достижимой нетривиальной SCC с принимающим узлом.
    При fair=True компонента должна быть слабо справедливой: для каждого
    процесса p либо p не разрешён в каком-то узле компоненты, либо внутри
    компоненты есть переход p. Возвращает (prefix, loop, число узлов)."""
    nproc = prod.sys.nproc
    index_of, nodes, adj, bfs_parent = {}, [], [], []
    queue = deque()
    for n0 in prod.initial():
        if n0 not in index_of:
            index_of[n0] = len(nodes)
            nodes.append(n0)
            adj.append(None)
            bfs_parent.append(None)
            queue.append(n0)
    while queue:
        n = queue.popleft()
        i = index_of[n]
        edges = []
        for p, m in prod.succ(n):
            limits.tick()
            if m not in index_of:
                limits.check_states(len(nodes) + 1)
                index_of[m] = len(nodes)
                nodes.append(m)
                adj.append(None)
                bfs_parent.append((i, p))
                queue.append(m)
            edges.append((p, index_of[m]))
        adj[i] = edges
    # Узлы пронумерованы в порядке обнаружения; adj хранит рёбра с метками процессов.
    N = len(nodes)
    enabled = [prod.enabled_procs(nodes[i][0]) for i in range(N)]

    # --- итеративный алгоритм Тарьяна ---
    # Массивы алгоритма Тарьяна: номер обхода, нижняя оценка, признак нахождения на стеке.
    idx = [-1] * N
    low = [0] * N
    onstack = [False] * N
    comp_stack, counter = [], 0
    sccs = []
    for root in range(N):
        if idx[root] != -1:
            continue
        work = [(root, 0)]
        idx[root] = low[root] = counter
        counter += 1
        comp_stack.append(root)
        onstack[root] = True
        while work:
            v, ei = work[-1]
            if ei < len(adj[v]):
                work[-1] = (v, ei + 1)
                w = adj[v][ei][1]
                if idx[w] == -1:
                    idx[w] = low[w] = counter
                    counter += 1
                    comp_stack.append(w)
                    onstack[w] = True
                    work.append((w, 0))
                elif onstack[w]:
                    low[v] = min(low[v], idx[w])
            else:
                work.pop()
                if work:
                    u = work[-1][0]
                    low[u] = min(low[u], low[v])
                if low[v] == idx[v]:
                    comp = []
                    while True:
                        w = comp_stack.pop()
                        onstack[w] = False
                        comp.append(w)
                        if w == v:
                            break
                    sccs.append(comp)

    # Для каждой нетривиальной компоненты проверяем наличие принимающего узла и,
    # при включённой справедливости, условие справедливости для каждого процесса.
    for comp in sccs:
        cs = set(comp)
        if len(comp) == 1 and not any(m == comp[0] for _, m in adj[comp[0]]):
            continue
        acc = [i for i in comp if prod.is_accepting(nodes[i])]
        if not acc:
            continue
        waypoints = []
        ok = True
        if fair:
            for p in range(nproc):
                dis = next((i for i in comp if p not in enabled[i]), None)
                if dis is not None:
                    waypoints.append(("node", dis))
                    continue
                edge = next(((i, p, m) for i in comp for q, m in adj[i] if q == p and m in cs), None)
                if edge is None:
                    ok = False
                    break
                waypoints.append(("edge", edge))
        if not ok:
            continue
        a = acc[0]
        prefix = _prefix(nodes, bfs_parent, a)
        loop = _loop(nodes, adj, cs, a, waypoints)
        return prefix, loop, N
    return None, None, N


# Префикс контрпримера — кратчайший путь от начального узла до принимающего.
def _prefix(nodes, bfs_parent, a):
    path = []
    i = a
    while bfs_parent[i] is not None:
        j, p = bfs_parent[i]
        path.append((p, nodes[i]))
        i = j
    path.append((None, nodes[i]))
    path.reverse()
    return path


# Кратчайший путь внутри компоненты; nonempty требует хотя бы одного шага.
def _bfs_in(adj, cs, src, dst, nonempty=False):
    """Кратчайший путь src -> dst внутри компоненты; список (процесс, индекс)."""
    if src == dst and not nonempty:
        return []
    prev = {}
    queue = deque()
    for p, m in adj[src]:
        if m in cs and m not in prev:
            prev[m] = (src, p)
            queue.append(m)
    while queue:
        u = queue.popleft()
        if u == dst:
            break
        for p, m in adj[u]:
            if m in cs and m not in prev:
                prev[m] = (u, p)
                queue.append(m)
    if dst not in prev:
        return None
    path = []
    cur = dst
    while True:
        u, p = prev[cur]
        path.append((p, cur))
        if u == src:
            break
        cur = u
    path.reverse()
    return path


# Цикл строится как замкнутый обход через принимающий узел и «свидетелей»
# справедливости: состояние, где процесс не разрешён, либо переход этого процесса.
def _loop(nodes, adj, cs, a, waypoints):
    steps, cur = [], a
    for kind, w in waypoints:
        if kind == "node":
            seg = _bfs_in(adj, cs, cur, w)
            steps += seg
            cur = w
        else:
            u, p, m = w
            steps += _bfs_in(adj, cs, cur, u)
            steps.append((p, m))
            cur = m
    seg = _bfs_in(adj, cs, cur, a, nonempty=not steps)
    steps += seg
    return [(p, nodes[i]) for p, i in steps]
