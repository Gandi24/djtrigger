# Zero-Join Django: Denormalization with pgtrigger

Demo project for the talk **"Zero-Join Django: Denormalization with pgtrigger"**.

> *Your API always needs the latest version of an object — but "latest" means sorting, joining, and hoping your ORM cooperates. We'll evolve our endpoints through four rounds of optimization, from N+1 chaos to a single-table read maintained by PostgreSQL triggers. Silk will be our judge.*

**Presentation:** [Zero-Join Django: Denormalization with pgtrigger](https://gamma.app/docs/Zero-Join-Django-Denormalization-with-pgtrigger-9vcb15lw9ngy4ht)

---

## What this project demonstrates

A versioned file API evolved through four rounds of optimization, each profiled with [django-silk](https://github.com/jazzband/django-silk):

| Round | Approach | Queries |
|---|---|---|
| v1 | Naive — loop + query per file | N+1 |
| v2 | ORM fixes — `prefetch_related`, `Subquery`, `annotate` | 2 |
| v3 | pgtrigger — AFTER INSERT trigger maintains `latest_version` FK | 1 (with join) |
| v4 | Full denormalization — trigger-maintained flat `AnnotatedFile` table | 1 (no joins) |

---

## Stack

- Python / Django + django-ninja
- PostgreSQL
- [django-pgtrigger](https://django-pgtrigger.readthedocs.io/)
- [django-silk](https://github.com/jazzband/django-silk)

## Setup

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py seed
uv run python manage.py runserver
```

## Benchmark

```bash
uv run python manage.py benchmark_triggers
```

See [BENCHMARK.md](BENCHMARK.md) for a deep-dive into trigger interaction overhead and the MVCC dead-tuple effect.
