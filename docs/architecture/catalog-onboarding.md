# Architecture: Catalog Onboarding & Taxonomy Normalization

| | |
|---|---|
| Status | v1 (describes the implemented system) |
| Date | 2026-11-12 |
| Spec | [`docs/specs/catalog-onboarding-taxonomy.spec.md`](../specs/catalog-onboarding-taxonomy.spec.md) |
| Dev plan | [`docs/plans/catalog-onboarding-taxonomy.dev-plan.md`](../plans/catalog-onboarding-taxonomy.dev-plan.md) |
| Package | `catalog_onboard/` (Python 3.11, Pydantic v2, FastAPI, SQLite) |

## 1. Problem

Third-party sellers submit listings as free text: noisy titles, inconsistent bullets,
supplier-specific tags, unparsed prices. The marketplace needs each listing mapped to exactly
one leaf of the canonical taxonomy, with the attributes that category requires, checked
against compliance rules, and then either published to a **draft catalog** or held in
**quarantine** with a machine-readable explanation.

The architecture is shaped by one rule: **the LLM proposes, Python decides.** The model is
used only where free text cannot be parsed by rules (picking a category from a shortlist,
filling missing attributes). Every schema, policy and routing decision is deterministic code
over typed data, so outcomes are explainable, replayable and testable without a model.

## 2. System context

![System context](diagrams/catalog-onboarding-01-system-context.png)

Two processes share one SQLite file. The CLI is the only writer. The API opens the file
read-only and cannot mutate it (AC-4.4).

## 3. Components

![Components](diagrams/catalog-onboarding-02-components.png)

| Component | Responsibility | Must not |
|---|---|---|
| `engine.py` | Runs stages per item, buffers the trail, persists outcome and trail in one transaction, isolates per-row failures | contain business rules |
| `clean.py`, `extract.py` | Pure text normalization and regex/dictionary attribute parsing | call the LLM (AC-1.6) |
| `candidates.py` | BM25 over category name + ancestor path, returns top-K leaves and a confidence | return non-leaf categories |
| `llm/` | Builds a per-call JSON schema, calls the client, validates, retries with the error appended | see prohibited keywords or decide compliance (AC-2.6) |
| `reconcile.py` | Merges deterministic and LLM attributes; deterministic wins, conflict recorded | drop a conflict silently |
| `validate.py` | Type, enum, range, length, pattern, multiplicity checks against the category spec | import an LLM client (AC-2.5) |
| `comply.py` | Word-bounded prohibited keywords (category + ancestors + global), price, title, duplicate fingerprint | stop at the first failure |
| `route.py` | `no blocking codes -> draft`, otherwise quarantine | take any other input into account |
| `store.py` | The only module that issues SQL; read and write connections | hold rule logic |
| `api/` | Typed read models over the store, cursor pagination | write |

## 4. Pipeline and concurrency

Each item goes through two phases. Phase A is slow and I/O-bound (LLM), so it runs on a
thread pool. Phase B is fast and stateful (duplicate detection, writes), so it runs on the
main thread in input order. This gives parallel throughput with outcomes identical to a
sequential run.

![Pipeline and concurrency](diagrams/catalog-onboarding-03-pipeline-concurrency.png)

Key properties:

- **Workers never touch SQLite.** Stage records are buffered in memory (`_Trail`) and flushed
  by the main thread in the same transaction as the outcome. An item is either fully
  recorded (outcome + trail + processed marker) or not at all.
- **Order is preserved** (`pool.map`), so `DUPLICATE_LISTING` resolves the same way at
  concurrency 1 and 8.
- **A bad row never aborts the batch** (AC-3.5). The failure is rolled back, then recorded as
  a quarantine row with `PIPELINE_ERROR:<stage>` and the traceback in the trail.
- **Happy path costs at most 2 LLM calls**, and 1 when deterministic extraction already
  covers the required attributes (measured 1.05 calls/item on the starter data).

### LLM call contract

![LLM call sequence](diagrams/catalog-onboarding-04-llm-call-sequence.png)

Every attempt, including raw responses that failed validation, is stored in
`pipeline_runs.llm_raw_json` and served by `/items/{id}/trace` (AC-4.5).

Classification decision after a valid LLM answer:

| Deterministic top-1 | LLM | Result |
|---|---|---|
| confident (>= `HIGH_CONF_THRESHOLD` 0.75), same category | any | source `agree` |
| not confident, same category | any | source `llm` |
| confident, different category | confidence < 0.8 | LLM pick kept, `CLASSIFICATION_DISAGREE` **blocking** |
| different category | otherwise | LLM pick kept, `CLASSIFICATION_DISAGREE` warning |
| no valid LLM answer | n/a | deterministic top-1 proposed, blocking LLM failure code |

## 5. Data model

![Data model](diagrams/catalog-onboarding-05-data-model.png)

- **Input tables** (`canonical_categories`, `incoming_supplier_feeds`) are owned by the
  caller and never written by the engine.
- **An item has exactly one current outcome**: `feed_item_id` is unique in both outcome
  tables, and `supersede` removes the old outcome before inserting the new one.
- **`pipeline_runs` is append-only history.** Superseded outcomes stay inspectable there.
- **`candidate_json`** stores the full `CandidateListing` (normalized listing, category,
  attributes, LLM attempts) on both outcome tables. This is what makes revalidation possible
  without the model.
- **`processed_items`** keyed by `(feed_item_id, rules_version)` drives idempotency.

## 6. Versioning, idempotency, revalidation

`pipeline version = hash(rule files) + hash(taxonomy content)`. Every outcome is stamped
with it.

![Versioning and revalidation](diagrams/catalog-onboarding-06-versioning.png)

| Command | Reuses | Re-runs | LLM calls |
|---|---|---|---|
| `ingest` | nothing | all stages | up to 2 per item |
| `revalidate` | clean, candidates, classification, stored LLM attributes | reconcile, validate, comply, route | 0 |

Use `revalidate` when a category spec or a prohibited list changes. Use `ingest` when the
LLM must be asked something new, for example a newly required attribute; under `revalidate`
that attribute becomes `ATTR_MISSING`.

## 7. Deterministic vs. LLM boundary

| Concern | Owner | Enforcement |
|---|---|---|
| Cleaning, tag mapping, size/color/pack/price parsing | Python | test client that fails on any LLM invocation |
| Category shortlist | Python (BM25) | leaves only |
| Pick a category from the shortlist | LLM | `Literal` over candidate ids, plus an explicit leaf check |
| Fill missing required attributes | LLM | JSON schema generated from `AttributeSpec`; out-of-vocabulary values cannot parse |
| Attribute validation | Python | 100% branch coverage on `validate.py` |
| Prohibited keywords, price, title, duplicates | Python | LLM prompt never contains compliance vocabulary (grep-level test) |
| Draft vs. quarantine | Python | property test on the routing invariant |

## 8. Serving (inspection API)

- One read-only connection per process, shared by request threads, all statements serialized
  behind one lock. This was chosen after load testing: thread-local connections were used
  from the wrong thread (500s), and unserialized concurrent reads hit a GIL convoy
  (about 1,000 req/s down to about 35 req/s on 8 threads).
- Scale out with processes, not threads: `scripts/serve.py --workers N`.
- Cursor pagination ordered by `(created_at, id)`, default 50, max 500.
- All responses are Pydantic models; the OpenAPI schema contains no `Any` fields.
- Taxonomy is loaded once at startup; `/health` reports the same pipeline version the engine
  stamps on outcomes.

## 9. Cross-cutting

| Concern | Design |
|---|---|
| Explainability | Ordered `ReasonCode{code, severity, stage, detail}` on every outcome; all codes kept, not just the first |
| Observability | JSON logs; `feed_item_id` and `run_id` attached to every per-item line via a contextvar; access log in every API worker |
| Configuration | Env vars and `.env` (env wins): provider, model, effort, retries, concurrency, thresholds, `RULES_DIR`. Bad taxonomy specs or env values fail fast at startup with exit 2 |
| Testability | `LLMClient` protocol with a deterministic fake; the test suite blocks network access |
| Security | pip-audit, bandit (all severities), gitleaks over full history in CI |

Quality gates (CI on every push and PR): lint, `mypy --strict`, unit (branch coverage
>= 92%), integration, e2e against a real HTTP server, combined coverage >= 93%, load,
security.

Measured against the targets (from the dev plan results log):

| Target | Result |
|---|---|
| Ingest >= 200 items/min at concurrency 8, 0.5 s per LLM call | 837 items/min |
| List endpoints p95 < 100 ms on 10k rows | worst 10.7 ms |
| Live server, 8 clients | 323 req/s on 1 worker, 977 req/s on 4 workers, 0 errors |

## 10. Key decisions

| # | Decision | Why | Trade-off |
|---|---|---|---|
| 1 | LLM limited to shortlist classification and gap-filling extraction | Compliance and schema outcomes must be deterministic and auditable | Recall is capped by the BM25 shortlist; fallback to all leaves when there is no lexical overlap |
| 2 | Per-call schemas generated from candidates and attribute specs | Invalid categories and out-of-vocabulary values fail at parse time, not downstream | A schema failure costs a retry |
| 3 | Two-phase execution: parallel LLM stages, single ordered writer | Throughput without SQLite write contention or non-deterministic duplicate detection | Phase B is serial; fine while it stays CPU-cheap |
| 4 | Store the full candidate with every outcome | Rule and taxonomy changes re-decide in seconds with no model cost | Larger rows; stored candidates must stay schema-compatible |
| 5 | Version = rules hash + taxonomy hash | A spec change is automatically a new version; supersede instead of duplicate | Any taxonomy edit invalidates every item on the next ingest |
| 6 | SQLite, no ORM, all SQL in `store.py` | Zero infrastructure, fits a batch tool with one writer | One writer, one host |
| 7 | API as a separate read-only process | Inspection cannot corrupt pipeline state; scales independently | No quarantine resolution workflow in v1 |

## 11. Limits and evolution

Current limits, in the order I expect them to bite:

1. **Single writer, single host.** Ingest cannot be sharded across machines while SQLite is
   the store. Move to Postgres when feed volume or multiple concurrent batches require it;
   `store.py` is the only module to change, and the two-phase engine maps directly to
   "N stateless workers, one transactional writer".
2. **Duplicate detection needs ordered writes.** In a multi-writer setup, replace the
   read-then-insert check with a unique index on `fingerprint` and handle the conflict.
3. **Full re-ingest on any taxonomy edit.** The version is a hash of the whole taxonomy.
   Prefer `revalidate` for spec changes; if LLM cost becomes material, version per category
   subtree so only affected items re-run.
4. **Shortlist recall.** BM25 on names and paths misses synonyms. Add embeddings as a second
   candidate source before raising K; the LLM contract does not change.
5. **Read-only API.** Quarantine resolution (`resolved_at`, `resolution` columns already
   exist) and draft-to-live publishing are the next product steps and need a write path with
   auth, kept out of the inspection service.
6. **Trail naming.** The extract call is recorded in `pipeline_runs` under stage `classify`.
   Give it its own stage name so traces and per-stage timings are unambiguous.

Out of scope for v1 (spec §10): review UI, publishing to live, images, pricing, inventory,
non-English titles, taxonomy learning.
