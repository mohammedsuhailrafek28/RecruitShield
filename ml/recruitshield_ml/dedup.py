"""Deterministic MinHash-LSH near-duplicate grouping (numpy only)."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict

import numpy as np

_NON = re.compile(r"[^\w\s]")
_WS = re.compile(r"\s+")
_PRIME = (1 << 61) - 1


def norm(text: str) -> str:
    return _WS.sub(" ", _NON.sub(" ", (text or "").lower())).strip()


def _shingle_hashes(text: str, k: int) -> np.ndarray:
    toks = norm(text).split()
    if len(toks) < k:
        grams = [" ".join(toks)] if toks else []
    else:
        grams = [" ".join(toks[i : i + k]) for i in range(len(toks) - k + 1)]
    return np.array(sorted({int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "little") & _PRIME for g in grams}), dtype=np.uint64)


class UnionFind:
    def __init__(self, n: int) -> None:
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def near_duplicate_pairs(texts: list[str], threshold: float = 0.8, k: int = 5, num_perm: int = 64, bands: int = 16,
                         seed: int = 2026, min_tokens: int = 20) -> list[tuple[int, int, float]]:
    """Return candidate pairs whose estimated Jaccard >= threshold (verified exactly on shingle sets)."""
    rng = np.random.default_rng(seed)
    a = rng.integers(1, _PRIME, size=num_perm, dtype=np.uint64)
    b = rng.integers(0, _PRIME, size=num_perm, dtype=np.uint64)
    rows = num_perm // bands
    sets: list[set[int] | None] = []
    buckets: dict[tuple[int, bytes], list[int]] = defaultdict(list)
    for i, t in enumerate(texts):
        if len(norm(t).split()) < min_tokens:
            sets.append(None)
            continue
        h = _shingle_hashes(t, k)
        sets.append(set(h.tolist()))
        # (a*h + b) mod p computed in float-safe way via Python ints would be slow; uint64 wraparound is a valid hash family here.
        sig = ((h[None, :] * a[:, None] + b[:, None]) & np.uint64(_PRIME)).min(axis=1)
        for band in range(bands):
            buckets[(band, sig[band * rows : (band + 1) * rows].tobytes())].append(i)
    seen: set[tuple[int, int]] = set()
    out: list[tuple[int, int, float]] = []
    for members in buckets.values():
        if len(members) < 2 or len(members) > 500:
            continue
        for x in range(len(members)):
            for y in range(x + 1, len(members)):
                i, j = members[x], members[y]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                si, sj = sets[i], sets[j]
                assert si is not None and sj is not None
                jac = len(si & sj) / len(si | sj)
                if jac >= threshold:
                    out.append((i, j, round(jac, 4)))
    return sorted(out)
