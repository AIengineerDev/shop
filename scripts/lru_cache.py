"""LRU Cache (LeetCode 146) with O(1) average get/put.

Approach: hash map (key -> node) plus a doubly linked list ordered from least
recently used (next to head sentinel) to most recently used (before tail
sentinel). Sentinels remove all empty-list edge cases.

Complexity: get/put O(1) average time, O(capacity) space.
Not thread-safe; single-threaded use only.
"""

from __future__ import annotations


class _Node:
    __slots__ = ("key", "next", "prev", "value")

    def __init__(self, key: int = 0, value: int = 0) -> None:
        self.key = key
        self.value = value
        self.prev: _Node | None = None
        self.next: _Node | None = None


class LRUCache:
    """Fixed-capacity cache evicting the least recently used key.

    Single-threaded; no locking.
    """

    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self._capacity = capacity
        self._map: dict[int, _Node] = {}
        self._head = _Node()  # LRU side sentinel
        self._tail = _Node()  # MRU side sentinel
        self._head.next = self._tail
        self._tail.prev = self._head

    @staticmethod
    def _unlink(node: _Node) -> None:
        prev, nxt = node.prev, node.next
        assert prev is not None and nxt is not None
        prev.next = nxt
        nxt.prev = prev
        node.prev = node.next = None

    def _append_mru(self, node: _Node) -> None:
        last = self._tail.prev
        assert last is not None
        last.next = node
        node.prev = last
        node.next = self._tail
        self._tail.prev = node

    def get(self, key: int) -> int:
        node = self._map.get(key)
        if node is None:
            return -1
        self._unlink(node)
        self._append_mru(node)
        return node.value

    def put(self, key: int, value: int) -> None:
        node = self._map.get(key)
        if node is not None:
            node.value = value
            self._unlink(node)
            self._append_mru(node)
            return
        node = _Node(key, value)
        self._map[key] = node
        self._append_mru(node)
        if len(self._map) > self._capacity:
            lru = self._head.next
            assert lru is not None and lru is not self._tail
            self._unlink(lru)
            del self._map[lru.key]


def solution(
    operations: list[str], arguments: list[list[int]]
) -> list[int | None]:
    """Drive LRUCache from parallel operation/argument lists."""
    if len(operations) != len(arguments):
        raise ValueError("operations and arguments length mismatch")
    if not operations or operations[0] != "LRUCache":
        raise ValueError("first operation must be 'LRUCache'")

    cache: LRUCache | None = None
    out: list[int | None] = []
    for i, (op, args) in enumerate(zip(operations, arguments)):
        if op == "LRUCache":
            if i != 0 or len(args) != 1:
                raise ValueError(f"bad constructor call at {i}")
            cache = LRUCache(args[0])
            out.append(None)
        elif op == "get":
            if cache is None or len(args) != 1:
                raise ValueError(f"bad get call at {i}")
            out.append(cache.get(args[0]))
        elif op == "put":
            if cache is None or len(args) != 2:
                raise ValueError(f"bad put call at {i}")
            cache.put(args[0], args[1])
            out.append(None)
        else:
            raise ValueError(f"unknown operation {op!r} at {i}")
    return out
