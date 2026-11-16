# Task: lru-cache — LRU Cache with O(1) get/put (LeetCode 146)

- **Branch:** `task/lru-cache-impl` (current checkout is `lru_cache`; use it if CTO prefers)
- **Commit prefix:** `feat(lru-cache): ...`
- **Priority:** normal
- **Language:** Python 3 (this repo is Python/pytest; the uSport TS stack in CLAUDE.md does not apply here — no ADR needed, no new deps)

## Goal

Implement an LRU cache with average O(1) `get` and `put`, plus a harness function `solution(operations, arguments)` that drives it as an operation sequence.

## Deliverables

| File | Purpose |
|---|---|
| `scripts/lru_cache.py` | `LRUCache` class + `solution()` |
| `tests/unit/test_lru_cache.py` | pytest suite (create `tests/unit/` if missing) |

## API

```python
class LRUCache:
    def __init__(self, capacity: int) -> None: ...
    def get(self, key: int) -> int: ...          # value or -1; marks key MRU
    def put(self, key: int, value: int) -> None: ...  # insert/update; marks MRU; evict LRU if over capacity

def solution(operations: list[str], arguments: list[list[int]]) -> list[int | None]: ...
```

### Semantics
- `get(key)`: present → return value, promote to MRU. Absent → `-1`, no state change.
- `put(key, value)`: existing key → update value, promote to MRU, **no eviction**. New key → insert as MRU; if `len > capacity`, evict exactly one LRU key.
- `capacity >= 1`. Constructor must raise `ValueError` on `capacity < 1`.
- Keys/values are ints (LC range: key 0..10^4, value 0..10^5); do not rely on the range. Value `-1` is a legal stored value only by LC convention being non-negative — don't special-case it.

### `solution` harness
- `operations[0]` is always `"LRUCache"`; args `[capacity]`.
- `"get"` args `[key]` → append returned int.
- `"put"` args `[key, value]` → append `None`.
- Constructor → append `None`.
- Output length == `len(operations)`.
- Unknown op name or arg-arity mismatch → raise `ValueError` (fail loud; don't silently skip).
- `len(operations) != len(arguments)` → raise `ValueError`.

## Implementation requirements

- Average O(1) `get`/`put`. Two acceptable approaches:
  1. **Preferred (reference):** hash map + hand-rolled doubly linked list with sentinel head/tail nodes. Shows the mechanism; no hidden O(n).
  2. `collections.OrderedDict` with `move_to_end` / `popitem(last=False)` — allowed as a secondary/cross-check implementation only if kept out of `LRUCache` itself.
- No `functools.lru_cache` (defeats the exercise, wrong interface).
- Use `__slots__` on the node class. No recursion. No third-party deps.
- Single-threaded; no locking required (document this in the class docstring).
- Docstring at top of file: problem summary, approach, complexity (time O(1) avg, space O(capacity)).

## Test plan (pytest)

Required cases:

1. **Example 1 trace** — capacity 2:
   - ops `['LRUCache','put','put','get','put','get','put','get','get','get']`
   - args `[[2],[1,1],[2,2],[1],[3,3],[2],[4,4],[1],[3],[4]]`
   - expect `[None,None,None,1,None,-1,None,-1,3,4]`
2. **Example 2 trace** — expect `[None,None,None,1,None,-1]`.
3. **Capacity 1** — `put(1,1); put(2,2); get(1)=-1; get(2)=2`.
4. **Update existing key** — updates value, promotes to MRU, does not evict (cap 2: `put(1,1) put(2,2) put(1,10) put(3,3)` → `get(2)=-1`, `get(1)=10`, `get(3)=3`).
5. **`get` miss** doesn't change order.
6. **`get` promotes** — verified via which key gets evicted next.
7. **Eviction order over a longer sequence** (≥ 20 ops, capacity 3).
8. **Constructor-only** input → `[None]`.
9. **Validation** — `capacity` 0 / negative → `ValueError`; unknown op → `ValueError`; mismatched list lengths → `ValueError`.
10. **Randomized differential test** — `hypothesis` is already in the repo (`.hypothesis/`): generate random op sequences, compare `LRUCache` against a naive reference (list-based, O(n)) defined in the test file. Capacity 1..8, keys 0..12.
11. **Perf sanity** — 200k ops at capacity 1000 completes in well under 2s (loose bound; mark it so it isn't flaky, e.g. assert < 5s).

## Acceptance criteria

- [ ] `pytest tests/unit/test_lru_cache.py` green.
- [ ] Both provided examples pass exactly (including `None` placement).
- [ ] Differential test passes ≥ 500 hypothesis examples.
- [ ] Repo linters/type-checks clean — check `pyproject`/CI config for ruff and mypy (both caches exist locally); run whichever are configured. Fully type-annotated.
- [ ] No behavior depends on key/value range.
- [ ] PR body = this spec + what changed + how tested.

## Out of scope

- Thread safety, TTL, size-by-bytes, persistence.
- Integration into `repricer/`, `catalog_onboard/`, or `shopfeed/`.
- Any Makefile or new test framework.

## Notes / flags for CTO

- This repo is Python and does not match the uSport TS stack/`tasks/` conventions in CLAUDE.md; spec follows CLAUDE.md task format regardless. `tasks/` did not exist — created.
- File location (`scripts/`) is my default. Tell me if it belongs in a package instead.
