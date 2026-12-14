# SynVer — система синтеза и верификации параллельных программ

Веб-приложение: проверка моделей параллельных программ с общими переменными (инварианты, тупики, формулы LTL),
визуализация контрпримеров и синтез протоколов синхронизации по схеме CEGIS с экспортом кода (Python, Go, Promela).

## Состав

| Каталог | Содержимое |
|---|---|
| `backend/engine` | вычислительное ядро (только стандартная библиотека Python): язык SynVer-PL, система переходов, проверка, LTL → автомат Бюхи, синтез, генераторы кода, запуск задач в изолированном процессе |
| `backend/app` | REST API на FastAPI, ORM SQLAlchemy, JWT-аутентификация, диспетчер задач |
| `backend/tests` | 35 автоматических тестов (unittest, запускаются и через pytest) |
| `backend/examples` | демонстрационные модели `.svp` и шаблон синтеза |
| `frontend` | клиент: React 18 + TypeScript + Vite, редактор Monaco, граф Cytoscape.js |

## Запуск

### Docker Compose

```
cp .env.example .env            # задайте SECRET_KEY
docker compose up --build -d
docker compose exec backend python -m app.cli create-admin   # необязательно
```

Клиент: http://localhost:8080, документация API: http://localhost:8000/docs.

### Без Docker

```
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload            # SQLite по умолчанию (файл synver.db)

cd ../frontend
npm install
npm run dev                              # http://localhost:5173, запросы /api проксируются на :8000
```

### Командная строка (без веб-части)

```
cd backend
python -m engine.cli verify examples/peterson.svp
python -m engine.cli verify examples/peterson.svp --fairness none
python -m engine.cli synth examples/peterson_template.svp --all
python -m engine.cli codegen examples/philosophers_ordered.svp --lang promela
```

### Тесты

```
cd backend
python -m unittest discover -s tests -t .      # либо: pytest
```

## Язык SynVer-PL (кратко)

```
shared bool flag0 = false;                 // общие переменные: bool или int[a..b]
shared int[0..1] turn = 0;

process P[2] {                             // два экземпляра P0, P1; $i — свой номер, $j — следующий по кругу
  loop {
    noncritical: skip;                     // метка перед оператором
    try:         flag$i = true;
                 turn = $j;
                 await (!flag$j || turn == $i);        // блокировка до истинности условия
    critical:    skip;
    exit:        flag$i = false;
  }
}
// await (g) { x = ...; }  — охранное условие и тело выполняются как одно атомарное действие

spec mutex: G !(P0@critical && P1@critical);   // LTL: ! && || -> <-> X F G U R, P@метка
spec nodead: deadlock_free;
```

Шаблон синтеза добавляет дырки: `hole имя in { "вариант 1", "вариант 2" };` и использует `??имя` в тексте.

## Что проверено

Ядро, генераторы кода (Python — запуском сгенерированной программы), изоляция и отмена задач, хэширование паролей и JWT
проверены автоматическими тестами. REST-слой (FastAPI/SQLAlchemy) и клиент собраны без доступа к сети, поэтому
их запуск не выполнялся: код клиента прошёл только проверку синтаксиса TypeScript. При первом запуске выполните
`docker compose up --build` и пройдите сценарий из раздела 5 пояснительной записки. Сгенерированные программы на Go и
модели Promela не компилировались (Go и SPIN в среде отсутствовали).
