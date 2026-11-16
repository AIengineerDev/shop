import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scripts.lru_cache import LRUCache, solution


@pytest.mark.parametrize(
    "ops,args,expected",
    [
        (
            ["LRUCache", "put", "put", "get", "put", "get", "put", "get", "get", "get"],
            [[2], [1, 1], [2, 2], [1], [3, 3], [2], [4, 4], [1], [3], [4]],
            [None, None, None, 1, None, -1, None, -1, 3, 4],
        ),
        (
            ["LRUCache", "put", "put", "get", "put", "get"],
            [[2], [1, 1], [2, 2], [1], [3, 3], [2]],
            [None, None, None, 1, None, -1],
        ),
        (
            ["LRUCache", "put", "put", "get", "get"],
            [[1], [1, 1], [2, 2], [1], [2]],
            [None, None, None, -1, 2],
        ),
        (
            ["LRUCache", "put", "put", "put", "put", "get", "get", "get"],
            [[2], [1, 1], [2, 2], [1, 10], [3, 3], [2], [1], [3]],
            [None, None, None, None, None, -1, 10, 3],
        ),
        (
            ["LRUCache", "put", "put", "get", "get", "put", "get", "get"],
            [[2], [1, 1], [2, 2], [3], [1], [3, 3], [2], [1]],
            [None, None, None, -1, 1, None, -1, 1],
        ),
        (["LRUCache"], [[5]], [None]),
    ],
)
def test_traces(ops, args, expected):
    assert solution(ops, args) == expected


def test_longer_trace_capacity_3():
    c = LRUCache(3)
    for k in range(1, 4):
        c.put(k, k * 10)
    assert c.get(1) == 10  # order: 2,3,1
    c.put(4, 40)  # evict 2
    assert c.get(2) == -1
    c.put(5, 50)  # evict 3
    assert c.get(3) == -1
    assert [c.get(k) for k in (1, 4, 5)] == [10, 40, 50]
    c.put(6, 60)  # order was 1,4,5 -> evict 1
    assert c.get(1) == -1
    for k in range(7, 12):
        c.put(k, k)
    assert [c.get(k) for k in (9, 10, 11)] == [9, 10, 11]
    assert c.get(8) == -1


@pytest.mark.parametrize("cap", [0, -1])
def test_bad_capacity(cap):
    with pytest.raises(ValueError):
        LRUCache(cap)


def test_validation():
    with pytest.raises(ValueError):
        solution(["LRUCache", "pop"], [[1], [1]])
    with pytest.raises(ValueError):
        solution(["LRUCache"], [[1], [2]])
    with pytest.raises(ValueError):
        solution(["LRUCache", "get"], [[1], [1, 2]])
    with pytest.raises(ValueError):
        solution(["LRUCache", "put"], [[1], [1]])
    with pytest.raises(ValueError):
        solution(["get"], [[1]])


class _Naive:
    def __init__(self, cap):
        self.cap, self.items = cap, []  # LRU first

    def get(self, k):
        for i, (key, v) in enumerate(self.items):
            if key == k:
                self.items.append(self.items.pop(i))
                return v
        return -1

    def put(self, k, v):
        self.items = [(a, b) for a, b in self.items if a != k]
        self.items.append((k, v))
        if len(self.items) > self.cap:
            self.items.pop(0)


_op = st.one_of(
    st.tuples(st.just("get"), st.integers(0, 12)),
    st.tuples(st.just("put"), st.integers(0, 12), st.integers(0, 100)),
)


@settings(max_examples=500, deadline=None)
@given(cap=st.integers(1, 8), ops=st.lists(_op, max_size=60))
def test_differential(cap, ops):
    fast, slow = LRUCache(cap), _Naive(cap)
    for op in ops:
        if op[0] == "get":
            assert fast.get(op[1]) == slow.get(op[1])
        else:
            fast.put(op[1], op[2])
            slow.put(op[1], op[2])


def test_perf_sanity():
    c = LRUCache(1000)
    t = time.perf_counter()
    for i in range(100_000):
        c.put(i % 1500, i)
        c.get((i * 7) % 1500)
    assert time.perf_counter() - t < 5
