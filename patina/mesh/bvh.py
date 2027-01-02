"""A tree of boxes for rays: built once for the forms (``Tree``), its boxes measured again when corners move (``Tree.fit``). Searched by bvh.wgsl, on any card and on the processor.

Binned surface area heuristic (Wald 2007, "On fast Construction of SAH-based Bounding Volume Hierarchies"), all boxes of a level at once; then put together to nodes of eight
children with boxes of 8 bits, 80 bytes each, the children in the order in which a ray comes by (Ylitie, Karras and Laine 2017, "Efficient Incoherent Ray Traversal on GPUs Through
Compressed Wide BVHs"). Written from the papers.

    node, 20 words: 0-2 lowest corner; 3: exponents of the three steps (8 bits each, + 127) and which children are nodes (the top 8 bits); 4: its first child node; 5: its first triangle;
    6, 7: for each child 0 = nothing, else for a node 32 + 24 + its place, for a leaf its triangles one bit each (the top 3 bits) and its first (5 bits); 8-19: lowest x, y, z, highest x, y, z of the children, 8 bits each.
"""

from __future__ import annotations

import numpy as np

LEAF = 3                                                 # triangles in a leaf at most
BINS = 16
WIDE = 8
NODE = 20                                                # words of a node


def _halves(lo: np.ndarray, hi: np.ndarray):
    """The tree of two: (order of the triangles, first of each node, how many, left child or -1). The right child follows the left one."""
    n = len(lo)
    mid = ((lo + hi) * 0.5).astype(np.float32)
    order, first, count, left = np.arange(n), [np.zeros(1, np.int64)], [np.full(1, n)], []
    todo, base = np.array([0]), 0                        # the nodes of this level that are cut, counted within the level
    while True:
        f, c = first[-1], count[-1]
        L = np.full(len(f), -1, np.int64)
        todo = np.flatnonzero(c > LEAF)
        left.append(L)
        base += len(f)
        if not len(todo):
            break
        f, c, k = f[todo], c[todo], len(todo)
        L[todo] = base + 2 * np.arange(k)
        start = np.r_[0, np.cumsum(c)[:-1]]
        slot = np.repeat(f - start, c) + np.arange(c.sum())                        # places in the order that are cut now, node after node
        own, tri = np.repeat(np.arange(k), c), order[slot]
        m = mid[tri]
        a, b = np.minimum.reduceat(m, start), np.maximum.reduceat(m, start)
        best, side, cut = np.full(k, np.inf), np.zeros(k, np.int64), np.zeros(k, np.int64)
        P, Q = lo[tri], hi[tri]
        bins = np.empty((len(tri), 3), np.int64)
        for x in range(3):
            wide = b[:, x] - a[:, x]
            g = bins[:, x] = np.clip((m[:, x] - a[own, x]) * (BINS * 0.9999 / np.maximum(wide, 1e-30))[own], 0, BINS - 1).astype(np.int64)
            g = g + own * BINS
            number = np.bincount(g, minlength=k * BINS).reshape(k, BINS)
            A, B = np.full((k * BINS, 3), np.inf, np.float32), np.full((k * BINS, 3), -np.inf, np.float32)
            for j in range(3):
                np.minimum.at(A[:, j], g, P[:, j])
                np.maximum.at(B[:, j], g, Q[:, j])
            A, B = A.reshape(k, BINS, 3), B.reshape(k, BINS, 3)

            def area(A, B):
                e = np.maximum(B - A, 0)
                return e[..., 0] * e[..., 1] + e[..., 1] * e[..., 2] + e[..., 2] * e[..., 0]
            l, r = number.cumsum(1)[:, :-1], number[:, ::-1].cumsum(1)[:, ::-1][:, 1:]  # noqa: E741
            sl = area(np.minimum.accumulate(A, 1), np.maximum.accumulate(B, 1))[:, :-1]
            sr = area(np.minimum.accumulate(A[:, ::-1], 1), np.maximum.accumulate(B[:, ::-1], 1))[:, ::-1][:, 1:]
            cost = np.where((l > 0) & (r > 0), sl * l + sr * r, np.inf)
            i = cost.argmin(1)
            v = cost[np.arange(k), i]
            new = v < best
            best, side, cut = np.where(new, v, best), np.where(new, x, side), np.where(new, i, cut)
        right = bins[np.arange(len(tri)), side[own]] > cut[own]
        flat = ~np.isfinite(best)                        # all middles in one place: halved by number
        if flat.any():
            right = np.where(flat[own], np.arange(len(tri)) - start[own] >= c[own] // 2, right)
        nr = np.bincount(own, right, k).astype(np.int64)
        nl = c - nr
        to = np.where(right, start[own] + nl[own] + _counted(right, own, start), start[own] + _counted(~right, own, start))
        new = np.empty(len(tri), np.int64)
        new[to] = tri
        order[slot] = new
        first.append(np.stack([f, f + nl], 1).ravel())
        count.append(np.stack([nl, nr], 1).ravel())
    return order, np.concatenate(first), np.concatenate(count), np.concatenate(left)


def _counted(mask, own, start):
    """How many true ones stand before each place within its node."""
    c = np.cumsum(mask) - mask
    return c - c[start][own]


class Tree:
    """order: the triangles as they lie in the tree; nodes: what bvh.wgsl reads, (n, 20) uint32."""

    def __init__(self, lo: np.ndarray, hi: np.ndarray):
        """lo, hi (n, 3): the boxes of the triangles. Give things that move on their own places far apart, and fit() afterwards: then they have boxes of their own."""
        lo, hi = np.asarray(lo, np.float32), np.asarray(hi, np.float32)
        self.room = 3e-7 * float(np.linalg.norm(hi.max(0) - lo.min(0)))           # round every box: what 32 bits lose
        order, first, count, left = _halves(lo, hi)
        n2 = len(first)
        A, B = np.empty((n2, 3), np.float32), np.empty((n2, 3), np.float32)
        leaf = left < 0
        o = np.argsort(first[leaf], kind="stable")
        at = np.flatnonzero(leaf)[o]
        A[at], B[at] = np.minimum.reduceat(lo[order], first[at]), np.maximum.reduceat(hi[order], first[at])
        inner = np.flatnonzero(~leaf)
        deep = np.zeros(n2, np.int32)
        for i in _levels(left):
            deep[left[i]] = deep[left[i] + 1] = deep[i[0]] + 1
        for d in range(int(deep.max(initial=0)) - 1, -1, -1):
            i = inner[deep[inner] == d]
            A[i], B[i] = np.minimum(A[left[i]], A[left[i] + 1]), np.maximum(B[left[i]], B[left[i] + 1])
        e = np.maximum(B - A, 0)
        area = e[:, 0] * e[:, 1] + e[:, 1] * e[:, 2] + e[:, 2] * e[:, 0]
        # eight children: of those of a node the largest is opened until there are eight
        front, kids, rows = np.zeros(1, np.int64), [], 0
        self.level = []                                  # nodes of each level: first, last
        while len(front):
            K = np.full((len(front), WIDE), -1, np.int64)
            K[:, 0] = front
            for j in range(1, WIDE):
                can = np.where((K >= 0) & (left[K] >= 0), area[K], -1.0)
                i = can.argmax(1)
                r = np.flatnonzero(can[np.arange(len(K)), i] >= 0)
                l = left[K[r, i[r]]]  # noqa: E741
                K[r, i[r]], K[r, j] = l, l + 1
            K = self._seated(K, A, B)
            self.level.append((rows, rows + len(front)))
            rows += len(front)
            kids.append(K)
            front = K[(K >= 0) & (left[K] >= 0)]
        K = np.concatenate(kids)
        is_node, is_leaf = (K >= 0) & (left[K] >= 0), (K >= 0) & (left[K] < 0)
        self.child = np.full(K.shape, -1, np.int64)      # which wide node; they were numbered in the order in which they were found
        self.child[is_node] = 1 + np.arange(is_node.sum())
        num = np.where(is_leaf, count[K], 0)
        # the triangles of the leaves of a node lie together
        before = np.cumsum(num, 1) - num
        base = np.r_[0, np.cumsum(num.sum(1))[:-1]]
        self.start, self.num = base[:, None] + before, num
        src, dst = first[K[is_leaf]], self.start[is_leaf]
        c = num[is_leaf]
        k = np.repeat(np.arange(len(c)), c)
        j = np.arange(c.sum()) - np.repeat(np.cumsum(c) - c, c)
        self.order = np.empty(len(order), np.int64)
        self.order[dst[k] + j] = order[src[k] + j]
        self.place = np.empty(len(order), np.int64)      # where each triangle lies in the order
        self.place[self.order] = np.arange(len(order))
        self.leaf_of = np.empty(len(order), np.int64)    # place in the order -> node * 8 + child
        self.leaf_of[dst[k] + j] = np.flatnonzero(is_leaf.ravel())[k]
        self.up = np.zeros(len(K), np.int64)             # node -> node * 8 + child above it
        self.up[self.child[is_node]] = np.flatnonzero(is_node.ravel())
        self.nodes = np.zeros((len(K), NODE), np.uint32)
        kid0 = np.where(is_node.any(1), np.where(is_node, self.child, 1 << 62).min(1), 0)
        slot = np.arange(WIDE)
        meta = np.where(is_node, 32 + 24 + slot, 0) + np.where(is_leaf, ((1 << num) - 1) << 5 | before, 0)
        self.nodes[:, 4], self.nodes[:, 5] = kid0, base
        self.nodes[:, 6:8] = meta.astype(np.uint8).reshape(-1, 2, 4).copy().view(np.uint32)[..., 0]
        self.mask = (is_node << slot).sum(1).astype(np.uint32)
        self.there = K >= 0
        self.A, self.B = np.zeros((len(K), WIDE, 3), np.float32), np.zeros((len(K), WIDE, 3), np.float32)
        self.fit(lo, hi)

    @staticmethod
    def _seated(K, A, B):
        """Each child takes the seat (0 to 7: on the side of + in x, y, z) that fits its direction from the middle of the node best, so that a ray finds the near ones first."""
        there = K >= 0
        lo, hi = np.where(there[..., None], A[K], np.inf).min(1), np.where(there[..., None], B[K], -np.inf).max(1)
        w = (A[K] + B[K] - (lo + hi)[:, None]) * 0.5
        sign = np.array([[1.0 if s >> x & 1 else -1.0 for x in range(3)] for s in range(WIDE)], np.float32)
        gain = np.where(there[..., None], w @ sign.T, -np.inf)                     # node, child, seat
        out, row = np.full(K.shape, -1, np.int64), np.arange(len(K))
        for _ in range(WIDE):
            i = gain.reshape(len(K), -1).argmax(1)
            c, s = i // WIDE, i % WIDE
            ok = np.isfinite(gain[row, c, s])
            out[row[ok], s[ok]] = K[row[ok], c[ok]]
            gain[row, c], gain[row, :, s] = -np.inf, -np.inf
        return out

    def fit(self, lo: np.ndarray, hi: np.ndarray, moved: np.ndarray | None = None) -> np.ndarray:
        """New boxes of the triangles (in their own numbers, all of them); moved: the numbers of those that differ from last time (None: all). Returns the nodes that changed, sorted."""
        lo, hi = np.asarray(lo, np.float32), np.asarray(hi, np.float32)
        at = np.arange(len(self.order)) if moved is None else self.place[moved]
        if not len(at):
            return np.zeros(0, np.int64)
        on = np.zeros(self.start.size, bool)
        on[self.leaf_of[at]] = True
        leaf = np.flatnonzero(on)
        s, c = self.start.ravel()[leaf], self.num.ravel()[leaf]
        a, b = self.A.reshape(-1, 3), self.B.reshape(-1, 3)
        t = self.order[s]
        x, y = lo[t], hi[t]
        for j in range(1, LEAF):
            r = np.flatnonzero(c > j)
            t = self.order[s[r] + j]
            x[r], y[r] = np.minimum(x[r], lo[t]), np.maximum(y[r], hi[t])
        a[leaf], b[leaf] = x - self.room, y + self.room
        new = np.zeros(len(self.nodes), bool)
        new[leaf // WIDE] = True
        for f, l in reversed(self.level):  # noqa: E741
            i = f + np.flatnonzero(new[f:l])
            if not len(i):
                continue
            there = self.there[i][..., None]
            p, q = np.where(there, self.A[i], np.inf).min(1), np.where(there, self.B[i], -np.inf).max(1)
            self._pack(i, p, q, there)
            if f:
                a[self.up[i]], b[self.up[i]] = p, q
                new[self.up[i] // WIDE] = True
        return np.flatnonzero(new)

    def _pack(self, i, p, q, there):
        size = np.maximum(q - p, 1e-20).astype(np.float64)
        e = np.maximum(np.ceil(np.log2(size * 1.0001 / 254)), -120)               # 254 and not 255: room for what 32 bits lose
        step = np.exp2(e)[:, None]
        x = np.where(there, np.clip(np.floor((self.A[i] - p[:, None].astype(np.float64)) / step), 0, 255), 255).astype(np.uint8)        # nothing there: the wrong way round, and meta 0 besides
        y = np.where(there, np.clip(np.ceil((self.B[i] - p[:, None].astype(np.float64)) / step), 0, 255), 0).astype(np.uint8)
        N = self.nodes
        N[i, :3] = p.astype(np.float32).view(np.uint32)
        E = (e + 127).astype(np.uint32)
        N[i, 3] = E[:, 0] | E[:, 1] << 8 | E[:, 2] << 16 | self.mask[i] << 24
        N[i, 8:14] = np.ascontiguousarray(x.transpose(0, 2, 1)).view(np.uint32).reshape(-1, 6)
        N[i, 14:20] = np.ascontiguousarray(y.transpose(0, 2, 1)).view(np.uint32).reshape(-1, 6)


def _levels(left):
    """The nodes that have children, level after level."""
    i = np.zeros(1, np.int64)
    while len(i := i[left[i] >= 0]):
        yield i
        i = np.concatenate([left[i], left[i] + 1])


def triangles(C: np.ndarray) -> np.ndarray:
    """What bvh.wgsl reads of the corners C (n, 3, 3) in the order of a tree, (n, 3, 4): the first corner, the two edges from it."""
    out = np.zeros((len(C), 3, 4), np.float32)
    out[:, 0, :3], out[:, 1, :3], out[:, 2, :3] = C[:, 0], C[:, 1] - C[:, 0], C[:, 2] - C[:, 0]
    return out


__all__ = ["Tree", "triangles"]
