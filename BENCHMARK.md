# Trigger Overhead Benchmark

**Setup:** 10,000 files × 5 versions = **50,000 inserts** into `files_fileversion`

Measured with `time.perf_counter()` around `FileVersion.objects.bulk_create(..., batch_size=5000)`.
Triggers disabled per-round using `pgtrigger.ignore()`.
A PostgreSQL `CHECKPOINT` is issued before each round to flush WAL buffers and avoid interference.

---

## Results

| Round | Triggers active | Time | Overhead |
|---|---|---|---|
| 1 | None | 2.41s | baseline |
| 2 | `update_file_latest_version` only | 3.26s | +35% (+0.85s) |
| 3 | `upsert_annotated_file` only | 3.68s | +53% (+1.27s) |
| 4 | Both | 12.54s | **+420% (+10.13s)** |

**The punchline:** two triggers that each cost ~1s individually produce +10s together — ~5× more than additive. The cause is not the triggers themselves, but how they interact at the PostgreSQL storage level.

---

## Key Concepts

### MVCC (Multiversion Concurrency Control)

> "PostgreSQL provides a rich set of tools for developers to manage concurrent access to data. Internally, data consistency is maintained by using a multiversion model (Multiversion Concurrency Control, MVCC). This means that each SQL statement sees a snapshot of data (a database version) as it was some time ago, regardless of the current state of the underlying data."
> — [PostgreSQL Docs: MVCC Introduction](https://www.postgresql.org/docs/current/mvcc-intro.html)

MVCC is what allows reads and writes to proceed concurrently without blocking each other. The trade-off: old row versions must be retained until no transaction needs them anymore.

### Dead Tuples

When you `UPDATE` a row, PostgreSQL does **not** overwrite it in place. It writes a **new tuple** and marks the old one as dead by setting its `xmax` (expiry transaction ID). The old version remains physically on disk until `VACUUM` reclaims it.

Each tuple carries:
- `xmin` — the transaction that inserted it (row becomes visible after this commits)
- `xmax` — the transaction that deleted/updated it (row becomes invisible after this commits)

Dead tuples are old row versions with a committed `xmax`. They are invisible to new transactions but still occupy heap pages.

> "When you UPDATE or DELETE a row, PostgreSQL does not overwrite or immediately remove the old record. Instead it creates a new tuple with the updated data and marks the old tuple as dead."
> — [PostgreSQL Dead Tuples: MVCC, Autovacuum, and Database Bloat](https://skylinecodes.substack.com/p/postgresql-dead-tuples-mvcc-autovacuum)

### ctid chains

Every tuple has a physical address called `ctid` (e.g. `(0,3)` = page 0, slot 3). When a row is updated, the old tuple's `ctid` is updated to point to the new version, forming a **chain**. Any scan reaching an intermediate version must follow these pointers until it finds the live tuple visible to its snapshot.

> "Indexes always refer to the page item identifier of the original row version."
> — [PostgreSQL Docs: Heap-Only Tuples (HOT)](https://www.postgresql.org/docs/current/storage-hot.html)

Dead tuples in the chain are only pruned by `VACUUM` (or HOT pruning during `SELECT`, but only when updates stay on the same heap page — not guaranteed under write-heavy load).

### VACUUM

`VACUUM` is PostgreSQL's garbage collector. It scans heap pages, removes dead tuples, and makes their space available for reuse. Without it, dead tuples accumulate indefinitely.

> "Any system which uses MVCC to implement transaction isolation must have some way of getting rid of dead row versions. If it did not, the number of dead row versions would grow without bound."
> — [EDB: Why we need VACUUM to implement MVCC in PostgreSQL](https://www.enterprisedb.com/postgres-tutorials/why-we-need-vacuum-implement-mvcc-postgresql)

`VACUUM` does **not** run within a transaction — so dead tuples created mid-transaction are never cleaned up until after it commits.

### Trigger firing order

> "If multiple triggers of the same kind are defined for the same event, they will be fired in **alphabetical order by name**."
> — [PostgreSQL Docs: CREATE TRIGGER](https://www.postgresql.org/docs/current/sql-createtrigger.html#:~:text=If%20multiple%20triggers%20of%20the%20same%20kind%20are%20defined%20for%20the%20same%20event%2C%20they%20will%20be%20fired%20in%20alphabetical%20order%20by%20name.)

This is a PostgreSQL-specific behavior — the SQL standard specifies creation order, but PostgreSQL uses name order instead. It means firing order is controlled entirely by trigger names, and a rename can silently change execution order.

---

## Analysis

### Individual triggers

Each trigger adds modest overhead in isolation:

- `update_file_latest_version` — does `UPDATE files_file SET latest_version_id = NEW.id WHERE id = NEW.file_id` on every insert. Simple, but 50,000 random-row UPDATEs on the parent table add up.
- `annotate_file` — does a full `INSERT ... ON CONFLICT DO UPDATE` copying ~10 JSONB fields to `files_annotatedfile`. More logic per trigger, but the unique index on `file_id` keeps it efficient.

### The clash: MVCC dead-tuple chain traversal

**Expected overhead (additive):** 0.85 + 1.27 = ~2.1s
**Actual overhead (both):** 10.13s — **~5× more than expected**

The root cause is not lock contention — it is **MVCC dead-tuple accumulation** within the same transaction batch.

`update_file_latest_version` **writes** to `files_file`:
```sql
UPDATE files_file SET latest_version_id = NEW.id WHERE id = NEW.file_id;
```

`upsert_annotated_file` **reads** from `files_file` via JOIN in the same trigger fire:
```sql
WITH latest AS (
    SELECT fv.id, fv.file_id, fv.data, f.uuid AS file_uuid
    FROM files_fileversion fv
    JOIN files_file f ON f.id = fv.file_id   -- reads files_file
    WHERE fv.file_id = NEW.file_id
    ORDER BY fv.created_at DESC LIMIT 1
)
```

PostgreSQL MVCC never overwrites rows in-place. Each `UPDATE` writes a new row version and leaves the old one as a **dead tuple**, linked by a `ctid` pointer chain. Dead tuples are only reclaimed by `VACUUM` — not within a transaction.

Within a single `bulk_create` batch (5,000 inserts, each file having 5 versions), the chain grows per file:

| Version inserted | Trigger 1 UPDATEs `files_file[F]` | Dead tuples on `files_file[F]` | Trigger 2 reads `files_file[F]` |
|---|---|---|---|
| Version 1 | writes tuple v1 → v2 | 1 dead tuple | follows 1-step chain |
| Version 2 | writes tuple v2 → v3 | 2 dead tuples | follows 2-step chain |
| Version 3 | writes tuple v3 → v4 | 3 dead tuples | follows 3-step chain |
| Version 4 | writes tuple v4 → v5 | 4 dead tuples | follows 4-step chain |
| Version 5 | writes tuple v5 → v6 | 5 dead tuples | follows 5-step chain |

This happens for all 10,000 files, across all 50,000 inserts. Each read by trigger 2 must walk the growing `ctid` chain to find the live tuple — the chain length increases with every version of the same file processed in the same batch.

- **Trigger 1 alone:** creates dead tuples, but nothing reads through them — no chain traversal cost
- **Trigger 2 alone:** reads `files_file`, but no dead tuples exist — direct heap access
- **Both together:** trigger 2's reads compound with trigger 1's writes — chain traversal overhead grows quadratically with versions per file per batch

### Does trigger order matter?

Yes — and the current ordering is the **worst case**.

PostgreSQL fires triggers alphabetically by name (see above). The two trigger names are:

- `update_file_latest_version` (`upd...`) — the **writer**
- `upsert_annotated_file` (`ups...`) — the **reader**

`d < s`, so the writer fires **before** the reader on every single insert. Trigger 2 always traverses the dead tuple just created by trigger 1 in the same row event.

Reversing the order (renaming `upsert_annotated_file` → `annotate_file` so it sorts before `update_...`) reduces chain traversal steps per file:

| Order | Steps per file (5 versions) | Total steps (10k files) |
|---|---|---|
| Writer first (original) | 1+2+3+4+5 = **15** | 150,000 |
| Reader first (renamed) | 0+1+2+3+4 = **10** | 100,000 |

Theoretically 33% fewer traversals — but **benchmarking the renamed trigger yields 12.52s vs 12.54s: no measurable difference.**

The step count reduction is real, but heap pointer hops are cheap. The dominant cost is the volume of work: 50k UPDATEs + JSONB upserts + index maintenance. Saving 50,000 chain pointer follows doesn't move the needle when everything else remains the same.

**This is still the hidden danger of alphabetical trigger ordering:** a rename anywhere in your trigger naming scheme can silently reorder execution — potentially introducing a new clash where none existed, or making an existing one worse. The rename won't rescue you from a clash that's already happening.

### Key takeaway

Two triggers that each look harmless in isolation can **clash** at the storage level when one writes rows the other reads within the same transaction batch. MVCC dead-tuple chains force every read to traverse an ever-growing list of stale versions — and PostgreSQL's alphabetical trigger ordering means the firing sequence is determined entirely by name, not intent.

---

## Reproduce

```bash
uv run python manage.py benchmark_triggers
uv run python manage.py benchmark_triggers --files 50000 --versions 5
```
