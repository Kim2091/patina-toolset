"""Graph evaluator: IR document (internals 1.1) -> numpy fields.

Public API (the CLI calls exactly this)::

    evaluate(doc, *, size=(w, h), seed=None, outputs=None, device=None, profile=False)
        -> EvalResult(fields, adapter, timings, warnings)

- Lazy: only the nodes the requested outputs depend on run, in document order
  (which internals 1.1 requires to be topological).
- Textures come from a liveness-based pool with a byte budget that grows with the size
  (``pool_budget``, internals 3/7): a field goes back to the pool after its last consumer has
  been recorded, and the next node of the same format and size reuses it. What does not fit is
  planned before any GPU work (``patina.core.memory``): a better order of the nodes, and fields
  that wait long are kept in main memory meanwhile. Only a single node that needs more than the
  budget at once is refused (E505).
- Submit rules (internals 3.5): a fresh command encoder per evaluation, every
  command buffer is submitted exactly once, and a texture is only destroyed
  after the command buffer that used it has been submitted.
- Pipelines are cached per evaluator (one evaluator per device, kept for the
  process), keyed by (kernel name, version, sha256 of the WGSL, workgroup, device).
- The final outputs are checked for NaN/Inf; a hit is traced back through the
  inputs to the first node whose output is bad (E501).
- One evaluation at a time per evaluator: ``evaluate`` holds a lock, so threads
  that share ``get_evaluator()``'s instance (an MCP server) wait for each other.
- Refused before any GPU work: sizes that are not a square power of two (E205),
  ``wrap=False`` without an atlas description (E302: atlas materials render through
  ``patina.tex.atlas``), seeds outside 0..2^32-1 (E205), documents over ``MAX_IR_NODES`` nodes
  (E217), and neighbourhood nodes that have no atlas form in an atlas document (E303).
- Atlas mode (``atlas=``): ``Context.wrap`` is False, lengths are metres times the
  atlas's texel density, and the real ``coverage`` / ``island_id`` fields are bound to every
  neighbourhood kernel of the render size (internals 4.2).

Errors are raised as ``EvaluationError`` whose ``diagnostics`` are dicts in the
internals 8.2 shape (code, severity, message, node, hint, data).
"""

from __future__ import annotations

import json
import numbers
import os
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from patina.core import memory
from patina.core import registry as R
from patina.core.pace import Pace
from patina.core.registry import Context, FieldType, RegistryError, WORKGROUP, get_registry
from patina.core.wgpu_errors import WgpuLogCollector

POOL_ENV = "PATINA_POOL_MIB"   # texture pool budget in MiB (default 2048); read when the process starts


def _default_budget() -> int:
    v = os.environ.get(POOL_ENV, "").strip()
    if v.isdigit() and 256 <= int(v) <= 65536:
        return int(v) << 20
    return 2 * 1024**3


DEFAULT_BUDGET = _default_budget()


def pool_budget(size: int, base: int | None = None) -> int:
    """Texture bytes an evaluation at ``size`` may hold: 2 GiB up to 2K, 4 GiB at 4K, 8 GiB at 8K (``base``: the 2 GiB)."""
    base = DEFAULT_BUDGET if base is None else base
    return min(4 * base, max(base, int(base * 2 * (size / 4096) ** 2)))


FEED_TYPE = "__feed__"   # internal: a node whose outputs are uploaded arrays (tests, tools)
MIN_SIZE = 16
READBACK_KEEP_MAX = 256 << 20   # mappable readback memory kept between calls
READBACK_CHUNK = 1 << 30        # one mappable buffer at most (devices limit it; lavapipe to 2 GiB)
SUBMIT_TEXELS = 1 << 32         # texels written per command buffer at most, on a CPU
STEP_TEXELS = 1 << 22           # on a card the first step; patina.core.pace sizes the next: long ones freeze the desktop
SUPERSAMPLE = (1, 2, 4, 8)      # evaluate(..., supersample=): render texels along one side of a texel of the result
SURFACE_CHANNELS = ("albedo", "opacity", "normal", "roughness", "metallic")     # of a material: shrunk together
MAX_IR_NODES = 10_000    # same as patina.lang.interp.MAX_NODES: larger documents are refused (E217)


@dataclass
class EvalResult:
    fields: dict[str, np.ndarray]
    adapter: str
    timings: dict[str, float] | None = None
    warnings: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)   # pool and dispatch counters (debug/bench)
    # Material documents only (internals 10): relief, height_range, depth, normal convention and
    # per-layer statistics; None for documents without material(...) or when no material channel
    # was requested.
    material: dict | None = None
    types: dict[str, str] = field(default_factory=dict)   # requested name -> resolved field type


class EvaluationError(RuntimeError):
    def __init__(self, diagnostics: list[dict]):
        self.diagnostics = diagnostics
        super().__init__("; ".join(f"{d['code']} {d['message']}" for d in diagnostics))


def _all_finite(a: np.ndarray) -> bool:
    """np.isfinite(a).all() in one pass without a full-size boolean temporary: a NaN or an
    infinity makes the sum non-finite; a finite sum can only overflow the other way, so a
    non-finite sum is checked again exactly."""
    if a.size == 0:
        return True
    with np.errstate(over="ignore", invalid="ignore"):
        if np.isfinite(a.sum()):
            return True
    return bool(np.isfinite(a).all())


_HOST_POOL = None


def _copy_c(a: np.ndarray) -> np.ndarray:
    return np.array(a, order="C", copy=True)


def _host_pool():
    """Threads for large host-side copies and checks of the outputs (numpy releases the GIL)."""
    global _HOST_POOL
    if _HOST_POOL is None:
        from concurrent.futures import ThreadPoolExecutor

        _HOST_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="patina-host")
    return _HOST_POOL


def _host_map(fn, items, min_bytes=8 << 20):
    """[fn(x) for x in items], in the host thread pool when the data is large enough to pay."""
    items = list(items)
    if len(items) > 1 and sum(getattr(x, "nbytes", 0) for x in items) >= min_bytes:
        return list(_host_pool().map(fn, items))
    return [fn(x) for x in items]


def _diag(code, message, node=None, hint=None, data=None) -> dict:
    sev = {"E": "error", "W": "warning", "I": "info"}[code[0]]
    d = {"code": code, "severity": sev, "message": message}
    if hint:
        d["hint"] = hint
    if node is not None:
        d["node"] = node
    if data:
        d["data"] = data
    return d


# hidden nodes an asset compile emits itself (patina.lang.atlas_interp); allowed in atlas documents only
ASSET_INTERNAL = frozenset({"triplanar_sample"})


def _fail(code, message, node=None, hint=None, data=None):
    raise EvaluationError([_diag(code, message, node, hint, data)])


def _full(message: str) -> bool:
    """Is this error of the driver about a full card? Some drivers report one as a validation error, some only log it."""
    return "enough memory" in message.lower() or "out of memory" in message.lower()


# --------------------------------------------------------------------------
# Texture pool


class TexturePool:
    """Free lists by (format, w, h) with a byte budget over everything it created."""

    def __init__(self, device, budget: int = DEFAULT_BUDGET):
        self.device = device
        self.budget = budget
        self.free: dict[tuple, list] = {}
        self.bytes = 0          # bytes of all live pool textures (in use + free)
        self.peak = 0
        self.free_bytes = 0     # bytes of the textures on the free lists (kept for reuse, trimmed under pressure)
        self.used_peak = 0      # the most bytes in use at once (free textures left out): what a step needs
        self.created = 0
        self.reused = 0
        self._sizes: dict[int, int] = {}
        self._views: dict[int, tuple] = {}   # id(texture) -> (texture, default view)
        self.flush = None       # set by the evaluator: submits pending work

    @staticmethod
    def nbytes(ftype: FieldType, size) -> int:
        return ftype.bytes_per_texel * int(size[0]) * int(size[1])

    def acquire(self, ftype: FieldType, size):
        key = (ftype.format, int(size[0]), int(size[1]))
        lst = self.free.get(key)
        if lst:
            self.reused += 1
            tex = lst.pop()
            self.free_bytes -= self._sizes[id(tex)]
            self.used_peak = max(self.used_peak, self.bytes - self.free_bytes)
            return tex
        need = self.nbytes(ftype, size)
        if self.bytes + need > self.budget and self._free_bytes():
            # Destroying needs the work that used them submitted first (internals 3.5), and frees memory once it is done.
            if self.flush is not None:
                self.flush()
                self.device.queue.on_submitted_work_done_sync()
            self.trim(max(0, self._free_bytes() - (self.bytes + need - self.budget)))
        if self.bytes + need > self.budget:
            _fail("E505", f"texture pool budget of {self.budget >> 20} MiB exceeded "
                          f"({self.bytes >> 20} MiB live, {need >> 20} MiB more needed)",
                  hint=f"render at a smaller size (each halving needs a quarter of the memory); the budget is "
                       f"{POOL_ENV} (MiB) in the environment of the patina command or MCP server, read when it "
                       "starts (an MCP client cannot change it)")
        import wgpu

        U = wgpu.TextureUsage
        tex = self.device.create_texture(
            size=(key[1], key[2], 1), format=key[0],
            usage=U.STORAGE_BINDING | U.TEXTURE_BINDING | U.COPY_SRC | U.COPY_DST)
        self._sizes[id(tex)] = need
        self.bytes += need
        self.peak = max(self.peak, self.bytes)
        self.used_peak = max(self.used_peak, self.bytes - self.free_bytes)
        self.created += 1
        return tex

    def views(self, tex):
        """The texture's default view, made once per texture (pool textures and dummies)."""
        hit = self._views.get(id(tex))
        if hit is None or hit[0] is not tex:
            hit = self._views[id(tex)] = (tex, tex.create_view())
        return hit[1]

    def release(self, tex):
        key = (tex.format, tex.size[0], tex.size[1])
        self.free.setdefault(key, []).append(tex)
        self.free_bytes += self._sizes.get(id(tex), 0)

    def _free_bytes(self) -> int:
        return sum(self._sizes[id(t)] for lst in self.free.values() for t in lst)

    def trim(self, keep_bytes: int):
        """Destroy free textures until at most keep_bytes of free textures remain.

        Only call when every command buffer that used them has been submitted.
        """
        free = self._free_bytes()
        for key in sorted(self.free, key=lambda k: -k[1] * k[2]):
            lst = self.free[key]
            while lst and free > keep_bytes:
                t = lst.pop()
                n = self._sizes.pop(id(t))
                self._views.pop(id(t), None)
                t.destroy()
                self.bytes -= n
                self.free_bytes -= n
                free -= n


# --------------------------------------------------------------------------
# Readback / upload helpers


def _channels(ftype: FieldType) -> int:
    return {"r32float": 1, "r32uint": 1, "rg32float": 2, "rgba32float": 4}[ftype.format]


def read_texture(device, tex, ftype: FieldType) -> np.ndarray:
    w, h = tex.size[0], tex.size[1]
    data = device.queue.read_texture(
        {"texture": tex, "mip_level": 0, "origin": (0, 0, 0)},
        {"offset": 0, "bytes_per_row": ftype.bytes_per_texel * w}, (w, h, 1))
    ch = _channels(ftype)
    a = np.frombuffer(data, dtype=ftype.numpy_dtype).reshape(h, w, ch)
    return (a[..., 0] if ch == 1 else a).copy()


class BatchReadback:
    """Read several textures back with one buffer, one copy command each and one map.

    ``record(encoder)`` adds the texture -> buffer copies to an encoder the caller submits (the
    evaluator's last command buffer, so no extra submit); after that submit has finished,
    ``read()`` maps the buffer once and copies each texture into its own writable array. Same
    bytes as ``read_texture``, without its per-texture buffer, submit, wait and two extra copies.
    """

    def __init__(self, device, items, buf=None):
        """``buf``: a mappable buffer to reuse if it is large enough (the evaluator keeps one:
        allocating a 1 GiB host-visible buffer costs about as much as reading it)."""
        import wgpu

        self.device = device
        self.items = []          # (key, tex, ftype, offset, stride)
        off = 0
        for key, tex, ftype in items:
            w, h = tex.size[0], tex.size[1]
            stride = (ftype.bytes_per_texel * w + 255) // 256 * 256
            self.items.append((key, tex, ftype, off, stride))
            off += stride * h
        self.size = max(off, 4)
        if buf is None or buf.size < self.size:
            buf = device.create_buffer(
                size=self.size, usage=wgpu.BufferUsage.MAP_READ | wgpu.BufferUsage.COPY_DST)
        self.buf = buf
        self.transient = False   # True: read() destroys the buffer afterwards

    @classmethod
    def reusing(cls, device, items, kept, cap: int = None):
        """(readback, buffer to keep): reuse ``kept`` when it is large enough. A call that needs at
        most ``cap`` bytes (default READBACK_KEEP_MAX) keeps its buffer for the next call; a larger
        one gets a buffer of its own, released after read(), and ``kept`` stays as it was, so a
        process never holds more than ``cap`` of mappable memory between calls."""
        cap = READBACK_KEEP_MAX if cap is None else cap
        rb = cls(device, items, kept)
        if rb.buf is kept:
            return rb, kept
        if rb.size > cap:
            rb.transient = True
            return rb, kept
        if kept is not None:
            kept.destroy()
        return rb, rb.buf

    def record(self, encoder):
        for _, tex, _, off, stride in self.items:
            encoder.copy_texture_to_buffer(
                {"texture": tex, "mip_level": 0, "origin": (0, 0, 0)},
                {"buffer": self.buf, "offset": off, "bytes_per_row": stride,
                 "rows_per_image": tex.size[1]},
                (tex.size[0], tex.size[1], 1))

    def read(self) -> dict:
        import wgpu

        out = {}
        self.buf.map_sync(wgpu.MapMode.READ, 0, self.size)
        try:
            m = self.buf.read_mapped(0, self.size, copy=False)
            views = []
            for key, tex, ftype, off, stride in self.items:
                w, h = tex.size[0], tex.size[1]
                ch = _channels(ftype)
                isz = np.dtype(ftype.numpy_dtype).itemsize
                rows = np.frombuffer(m, dtype=ftype.numpy_dtype, count=stride * h // isz,
                                     offset=off).reshape(h, stride // isz)
                a = rows[:, :w * ch].reshape(h, w, ch)
                views.append(a[..., 0] if ch == 1 else a)
            # the copies out of the mapped buffer run in parallel threads for large outputs
            for (key, *_), arr in zip(self.items, _host_map(_copy_c, views)):
                out[key] = arr
            del m, rows, a, views
        finally:
            self.buf.unmap()
            if self.transient:
                self.buf.destroy()
                self.buf = None
        return out


def _texels(ftype: FieldType, arr) -> np.ndarray:
    """An uploaded array as the texture holds it: (h, w, channels) of the field's dtype."""
    a = np.asarray(arr, dtype=ftype.numpy_dtype)
    if a.ndim == 2:
        a = a[..., None]
    if _channels(ftype) == 4 and a.shape[-1] == 3:
        a = np.concatenate([a, np.ones(a.shape[:2] + (1,), a.dtype)], axis=-1)
    return a


def _chunks(items: list, limit: int) -> list[list]:
    """(key, texture, type) items in groups of at most ``limit`` bytes (a larger one alone)."""
    out, held = [], 0
    for it in items:
        n = it[2].bytes_per_texel * it[1].size[0] * it[1].size[1]
        if not out or held + n > limit:
            out.append([])
            held = 0
        out[-1].append(it)
        held += n
    return out


def write_texture(device, tex, ftype: FieldType, arr: np.ndarray):
    w, h = tex.size[0], tex.size[1]
    ch = _channels(ftype)
    a = _texels(ftype, arr)
    if a.shape != (h, w, ch):
        raise ValueError(f"feed of shape {arr.shape} does not fit a {ftype} field of {w}x{h}")
    device.queue.write_texture(
        {"texture": tex, "mip_level": 0, "origin": (0, 0, 0)}, np.ascontiguousarray(a),
        {"offset": 0, "bytes_per_row": ftype.bytes_per_texel * w}, (w, h, 1))


# --------------------------------------------------------------------------
# Document handling


TILE_MODES = ("xy", "x", "none")


def _is_size(size) -> bool:
    try:
        return int(size[0]) > 0 and int(size[1]) > 0
    except (TypeError, ValueError, IndexError):
        return False


def _strip(doc) -> bool:
    """True for a horizontal strip (``"tile": "x"``: wraps across, clamps at the top and bottom)."""
    return doc.get("tile", "xy") == "x"


def _check_structure(doc) -> None:
    """The record shape every later step relies on, so a malformed IR document gets E216 instead
    of a KeyError."""
    if not isinstance(doc, dict):
        _fail("E216", f"the IR document is a {type(doc).__name__}, not an object")
    records = doc.get("nodes", [])
    if not isinstance(records, list):
        _fail("E216", "the IR document's 'nodes' is not a list")
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            _fail("E216", f"IR node record {i} is not an object")
        for key in ("id", "type"):
            if not isinstance(rec.get(key), str) or not rec.get(key):
                _fail("E216", f"IR node record {i} has no {key!r} string",
                      node=rec.get("id") if isinstance(rec.get("id"), str) else None,
                      hint="every node record needs an 'id' and a 'type'; recompile the recipe")
        for key in ("params", "inputs"):
            if key in rec and not isinstance(rec[key], dict):
                _fail("E216", f"IR node {rec['id']}: {key!r} is not an object", node=rec["id"])
    for key in ("outputs", "names"):
        if key in doc and not isinstance(doc[key], dict):
            _fail("E216", f"the IR document's {key!r} is not an object")
    if doc.get("tile", "xy") not in TILE_MODES:
        _fail("E216", f"the IR document's 'tile' is {doc.get('tile')!r}, not one of {list(TILE_MODES)}",
              hint='material(tile="x") makes a strip that repeats across only, tile="none" an atlas; leave it out to tile both ways')


def _parse_ref(ref: str, nodes: dict, decls: dict) -> tuple[str, str]:
    nid, _, out = str(ref).partition(".")
    if nid not in nodes:
        _fail("E216", f"reference {ref!r} names no node")
    if not out:
        out = decls[nid].default_output
    if out not in decls[nid].outputs:
        _fail("E216", f"node {nid} ({nodes[nid]['type']}) has no output {out!r}", node=nid,
              hint=f"outputs: {list(decls[nid].outputs)}")
    return nid, out


def _merged(nodes: dict, decls: dict, req: dict, order: list) -> tuple[dict, dict, dict, list]:
    """Nodes that do the same with the same inputs run once: those that read a later one read the first. A node draws nothing from its own name, so the values stay the same."""
    first, same, out, left = {}, {}, dict(nodes), []

    def of(ref):
        src, o = _parse_ref(ref, nodes, decls)
        return f"{same.get(src, src)}.{o}"

    for nid in order:
        rec = nodes[nid]
        if not isinstance(decls[nid], _FeedDecl):
            ins = {n: of(ref) for n, ref in rec.get("inputs", {}).items()}
            key = json.dumps([rec["type"], rec.get("params", {}), ins], sort_keys=True, default=repr)
            if key in first:
                same[nid] = first[key]
                continue
            first[key] = nid
            out[nid] = {**rec, "inputs": ins}
        left.append(nid)
    return out, decls, {k: (same.get(n, n), o) for k, (n, o) in req.items()}, left


class _FeedDecl:
    """Stand-in declaration for an uploaded node (FEED_TYPE)."""

    def __init__(self, nid, arrays: dict):
        self.name = FEED_TYPE
        self.outputs = {}
        self.arrays = {}
        for out, a in arrays.items():
            if isinstance(a, tuple):  # (array, field type name): explicit, e.g. Vec3
                a, t = a
                self.outputs[out] = R.field_type(t)
                self.arrays[out] = a
                continue
            a = np.asarray(a)
            self.arrays[out] = a
            if a.dtype == np.uint32:
                t = R.Id
            elif a.ndim == 2:
                t = R.Gray
            elif a.shape[-1] == 2:
                t = R.Vec2
            else:
                t = R.Color
            self.outputs[out] = t
        self.default_output = next(iter(self.outputs))


class Evaluator:
    """Evaluates IR documents on one device. Keeps pipelines and the pool warm."""

    def __init__(self, device, adapter: str | None = None, budget: int = DEFAULT_BUDGET,
                 registry=None):
        self.device = device
        info = getattr(device, "adapter_info", {}) or {}
        self.adapter = adapter or info.get("device", "") or "unknown"
        self.device_label = f"{self.adapter}|{info.get('backend_type', '')}"
        self.registry = registry or get_registry()
        self.pool = TexturePool(device, budget)
        self._pipelines: dict[tuple, tuple] = {}
        self._dummies: dict[str, object] = {}
        self._readback_buf = None   # reused across evaluations (BatchReadback), at most:
        self.readback_keep_max = READBACK_KEEP_MAX
        # One evaluation at a time: the pool, its flush hook and the pipeline cache are shared state
        #. get_evaluator hands the same instance to every caller, threads included.
        self._lock = threading.RLock()
        self._expansion = None   # the layer-stack expansion of the call in progress (under _lock)
        self._allow_internal = False
        self._atlas = None       # the atlas description of the call in progress (under _lock)
        self._shrink = 1         # the supersampling of the call in progress (under _lock)
        self._limit = None       # texture budget of the call in progress (under _lock)
        self._out_of_memory = False   # the card had less free than that

    def lookup(self, name: str):
        """A declaration from the registry, hidden internal nodes (the layer stack's) included."""
        return self.registry.lookup_internal(name)

    # ---------------------------------------------------------------- pipelines
    def pipeline(self, k: R.Kernel, node_id=None):
        src = k.source()
        key = (k.name, k.version, k.source_hash(), WORKGROUP, self.device_label)
        hit = self._pipelines.get(key)
        if hit is not None:
            return hit
        import wgpu

        d = self.device
        try:
            bgls = [d.create_bind_group_layout(entries=e) for e in k.layout_entries()]
            mod = d.create_shader_module(label=k.name, code=src)
            pipe = d.create_compute_pipeline(
                label=k.name,
                layout=d.create_pipeline_layout(bind_group_layouts=bgls),
                compute={"module": mod, "entry_point": k.entry})
        except wgpu.GPUError as e:
            if _full(str(e)):
                raise wgpu.GPUOutOfMemoryError(str(e)) from None
            _fail("E502", f"kernel {k.name}: WGSL/pipeline error: {e}", node=node_id)
        self._pipelines[key] = (pipe, bgls)
        return self._pipelines[key]

    def dummy(self, ftype: FieldType):
        t = self._dummies.get(ftype.format)
        if t is None:
            import wgpu

            U = wgpu.TextureUsage
            t = self.device.create_texture(size=(1, 1, 1), format=ftype.format,
                                           usage=U.TEXTURE_BINDING | U.COPY_DST)
            self._dummies[ftype.format] = t
        return t

    # ---------------------------------------------------------------- evaluate
    def evaluate(self, doc: dict, *, size, seed=None, outputs=None, profile=False,
                 feeds: dict | None = None, allow_internal: bool = False, atlas=None, supersample: int = 1) -> EvalResult:
        """``supersample``: render at this many times the size (1, 2, 4 or 8) and shrink the requested fields to ``size``
        on the GPU: the material's surface maps together, so that they reflect like the texels they replace
        (``lib/surface.wgsl``), ids picked, everything else averaged.

        ``allow_internal`` (tests and the property harness only): the document may name hidden
        internal nodes (the layer stack's ``stack_*``) itself. Otherwise only the stack expansion
        may emit them, and a document naming one gets E216 unknown node type.

        ``atlas`` (atlas documents, ``wrap: false``): an object with ``texel_density`` (texels per
        metre at this render size), ``coverage`` (float32 h x w, 1 inside an island) and
        ``island_id`` (uint32 h x w, 0 in the gutter); see ``patina.tex.atlas.AtlasContext``."""
        with self._lock:
            self._allow_internal = bool(allow_internal)
            self._atlas = atlas
            self._limit, self._out_of_memory = None, False
            self._shrink = self._check_supersample(supersample, size)
            if self._shrink > 1:
                size = (int(size[0]) * self._shrink, int(size[1]) * self._shrink)
            try:
                res = self._evaluate_locked(doc, size, seed, outputs, profile, feeds)
                res.stats["supersample"] = self._shrink
                return res
            finally:
                self._allow_internal = False
                self._shrink = 1
                self._atlas = None

    def _check_supersample(self, k, size) -> int:
        if isinstance(k, bool) or k not in SUPERSAMPLE:
            _fail("E205", f"supersample {k!r} is not one of {', '.join(map(str, SUPERSAMPLE))}")
        k = int(k)
        if k > 1 and self._atlas is not None:
            _fail("E205", "an asset's material cannot be supersampled", hint="supersample=1")
        most = int(self.device.limits.get("max-texture-dimension-2d", 8192))
        if k > 1 and _is_size(size) and max(size) * k > most:
            _fail("E505", f"{max(size)} px supersampled x{k} needs textures of {max(size) * k} px; this device allows {most}",
                  hint=f"supersample x{next(f for f in SUPERSAMPLE[::-1] if max(size) * f <= most or f == 1)} or a smaller size")
        return k

    def _evaluate_locked(self, doc, size, seed, outputs, profile, feeds) -> EvalResult:
        _check_structure(doc)
        for name, spec in (doc.get("own") or {}).items():       # the recipe's @pixel functions
            from patina.lang.pixel import declare

            try:
                declare(self.registry, name, spec)
            except (ValueError, KeyError, TypeError, RegistryError) as e:
                _fail("E216", f"the function {name} of the document cannot be used: {e}", hint="recompile the recipe")
        scan_warns: list[dict] = []
        try:
            w, h = int(size[0]), int(size[1])
        except (TypeError, ValueError, IndexError):
            w = h = 0
        if w == h and w >= MIN_SIZE and not w & (w - 1):   # other sizes fail with E205 below
            from patina.tex import scan as scanmod

            if scanmod.has_scans(doc):
                # scan(...) sources become uploads of their sampled channels (patina/tex/scan.py)
                try:
                    doc, feeds, scan_warns = scanmod.prepare_document(doc, (w, h), feeds, requested=outputs, shrink=self._shrink)
                except scanmod.ScanError as e:
                    raise EvaluationError([e.diagnostic(getattr(e, "node", None))]) from None
        try:
            res = self._evaluate_stack(doc, size, seed, outputs, profile, feeds)
            if scan_warns:
                res.warnings = scan_warns + list(res.warnings)
            return res
        except EvaluationError as e:
            # synthetic stack nodes ("n12:h") are reported as the recipe node they came from
            from patina.core.stack import map_node

            for dg in e.diagnostics:
                nid = dg.get("node")
                if nid is not None and ":" in str(nid):
                    dg["node"] = map_node(nid)
                    dg.setdefault("data", {})["part"] = str(nid).split(":", 1)[1]
            raise

    def _evaluate_stack(self, doc, size, seed, outputs, profile, feeds) -> EvalResult:
        """Expand the layer stack (patina.core.stack), evaluate, add material statistics."""
        from patina.core import stack as S

        try:
            exp = S.expand(doc, self.lookup)
            if not exp.is_material and not exp.layers and exp.doc is doc and self._shrink == 1:
                return self._evaluate_plain(doc, size, seed, outputs, profile, feeds)
            flat = exp.doc
            names = list(outputs) if outputs is not None else list(flat.get("outputs", {}))
            if not names:
                _fail("E209", "the document has no outputs and none were requested")
            refs = {n: exp.resolve(n) for n in names}
        except S.StackError as e:
            _fail(e.code, e.message, node=e.node, hint=e.hint, data=e.data)
        # statistics only when a material channel is requested by name (internals 10.3): a
        # document output that names the material node, or "<material id>.<channel>"; a
        # layer:<name>.<channel> that happens to share the material's field does not count
        want_stats = False
        if exp.is_material:
            mid = exp.material["node"]
            mat_names = {k for k, v in doc.get("outputs", {}).items()
                         if isinstance(v, str) and v.partition(".")[0] == mid}
            want_stats = any(n in mat_names or n.partition(".")[0] == mid for n in names)
        internal = exp.internal_refs() if want_stats else {}
        self._expansion = exp
        try:
            if self._shrink > 1:
                flat, refs = self._shrink_outputs(doc, flat, exp, refs, feeds)
            req = list(dict.fromkeys(list(refs.values()) + list(internal.values())))
            res = self._evaluate_plain(flat, size, seed, req, profile, feeds)
        finally:
            self._expansion = None
        fields = {n: res.fields[r] for n, r in refs.items()}
        if want_stats:
            cov = self._atlas.covered if self._atlas is not None else None
            info, warns = S.material_info(exp, {k: res.fields[r] for k, r in internal.items()}, size,
                                          covered=cov)
            res.material = info
            res.warnings = list(res.warnings) + warns
        res.fields = fields
        # types by requested name, like fields (not the expanded refs, no internal statistics refs)
        res.types = {n: res.types[r] for n, r in refs.items() if r in (res.types or {})}
        return res

    def _shrink_outputs(self, doc, flat, exp, refs, feeds) -> tuple[dict, dict]:
        """(document, {name: reference}) with the shrink nodes (patina/tex/nodes/shrink_internal.py) behind the requested fields."""
        nodes, decls, req, _ = self._prepare(flat, list(refs.values()), feeds or {})
        mid = exp.material["node"] if exp.is_material else None
        made, out = {}, {}

        def add(nid, typ, inputs):
            if nid not in made:
                made[nid] = {"id": nid, "type": typ, "version": self.lookup(typ).version, "params": {"factor": self._shrink}, "inputs": inputs}
                exp.synthetic.add(nid)
            return nid

        for name, ref in refs.items():
            node, _, ch = str((doc.get("outputs") or {}).get(name, name)).partition(".")
            if mid is not None and node == mid and ch in SURFACE_CHANNELS:
                nid = add(f"{mid}:shrink", "shrink_surface", {c: exp.map_ref(f"{mid}.{c}") for c in SURFACE_CHANNELS})
                out[name] = f"{nid}.{ch}"
                continue
            src, part = req[ref]
            t = decls[src].outputs[part]
            if part in (getattr(decls[src], "output_sizes", None) or {}):
                out[name] = ref            # a 1 x 1 record
                continue
            typ = "shrink_id" if t == "Id" else "shrink_normal" if t == "Vec3" and name.rpartition(".")[2] == "normal" else "shrink"
            out[name] = add(f"{src}:{typ}_{part}", typ, {"x": f"{src}.{part}"}) + ".out"
        return dict(flat, nodes=list(flat["nodes"]) + list(made.values())), out

    def _evaluate_plain(self, doc, size, seed, outputs, profile, feeds) -> EvalResult:
        base = self.pool.budget
        if self._limit is None:
            self._limit = pool_budget(max(size), base) if _is_size(size) else base
        self.pool.budget = self._limit
        try:
            return self._evaluate_within(doc, size, seed, outputs, profile, feeds)
        finally:
            self.pool.budget = base

    def _evaluate_within(self, doc, size, seed, outputs, profile, feeds) -> EvalResult:
        """Evaluate in the texture budget of the call. When the card itself has less free (another program uses it), the budget
        is halved until it works: slower, the same values."""
        import wgpu

        while True:
            try:
                return self._evaluate_checked(doc, size, seed, outputs, profile, feeds)
            except wgpu.GPUOutOfMemoryError:
                self.pool.trim(0)
                self._out_of_memory = True
                self._limit = self.pool.budget = self.pool.budget // 2
            if self._limit < 1 << 20:
                _fail("E505", "the GPU has no free memory", hint="close other programs that use it, or render with --device cpu")

    def _evaluate_checked(self, doc, size, seed, outputs, profile, feeds) -> EvalResult:
        with WgpuLogCollector() as logs:
            try:
                res = self._evaluate(doc, size, seed, outputs, profile, feeds or {})
            except EvaluationError:
                raise
            except RegistryError as e:
                _fail("E205", str(e))
            except Exception as e:  # wgpu validation errors raised synchronously
                import wgpu

                if isinstance(e, wgpu.GPUError) and _full(str(e)):
                    raise wgpu.GPUOutOfMemoryError(str(e)) from None
                if isinstance(e, wgpu.GPUError) and not isinstance(e, wgpu.GPUOutOfMemoryError):
                    _fail("E502", f"wgpu validation error: {e}")
                raise
        if logs.records:
            if any(_full(m) for m in logs.messages()):
                import wgpu

                raise wgpu.GPUOutOfMemoryError(logs.messages()[0])
            _fail("E502", "wgpu reported errors during evaluation", data={"log": logs.messages()})
        tn = time.perf_counter()
        ks = [k for k, a in res.fields.items() if a.dtype.kind == "f"]
        ok = _host_map(_all_finite, [res.fields[k] for k in ks])
        bad = [k for k, good in zip(ks, ok) if not good]
        res.stats.setdefault("phase_ms", {})["nan_check"] = round((time.perf_counter() - tn) * 1e3, 3)
        if bad:
            raise EvaluationError([self._trace_nan(doc, size, seed, feeds or {}, res, k)
                                   for k in bad])
        return res

    def _prepare(self, doc, outputs, feeds):
        if doc.get("patina_ir") != 1:
            _fail("E216", f"unsupported IR version {doc.get('patina_ir')!r} (expected 1)")
        records = doc.get("nodes", [])
        if len(records) > MAX_IR_NODES:
            _fail("E217", f"the document has {len(records)} nodes; the limit is {MAX_IR_NODES}",
                  hint="simplify the recipe", data={"limit": "IR nodes", "max": MAX_IR_NODES})
        nodes, decls, order_index = {}, {}, {}
        for i, rec in enumerate(records):
            nid = rec["id"]
            if nid in nodes:
                _fail("E216", f"node id {nid} appears twice", node=nid)
            nodes[nid] = rec
            order_index[nid] = i
            if rec["type"] == FEED_TYPE:
                if nid not in feeds:
                    _fail("E216", f"node {nid} is an upload but no array was given", node=nid)
                decls[nid] = _FeedDecl(nid, feeds[nid])
                continue
            d = self.lookup(rec["type"])
            if getattr(d, "bundle", False):
                _fail("E216", f"bundle node {rec['type']!r} was not expanded", node=nid)
            exp = self._expansion
            if d is not None and getattr(d, "hidden", False) and not self._allow_internal \
                    and not (exp is not None and nid in exp.synthetic) \
                    and not (self._atlas is not None and rec["type"] in ASSET_INTERNAL):
                d = None   # internal stack nodes come only from the expansion
            if d is None:
                _fail("E216", f"unknown node type {rec['type']!r}", node=nid,
                      hint="the IR was made for another patina version; recompile the recipe")
            if rec.get("version", d.version) != d.version:
                _fail("E216", f"{rec['type']} version {rec.get('version')} is not the registered "
                              f"version {d.version}", node=nid, hint="recompile the recipe")
            decls[nid] = d

        # requested outputs -> refs
        if outputs is None:
            outputs = list(doc.get("outputs", {}))
            if not outputs:
                _fail("E209", "the document has no outputs and none were requested")
        req = {}
        for name in outputs:
            ref = doc.get("outputs", {}).get(name) or doc.get("names", {}).get(name) or name
            if isinstance(ref, dict):
                _fail("E204", f"output {name!r} is a bundle, not a field")
            req[name] = _parse_ref(ref, nodes, decls)

        # lazy closure over inputs, checking connections and order
        needed: set[str] = set()
        stack = [nid for nid, _ in req.values()]
        while stack:
            nid = stack.pop()
            if nid in needed:
                continue
            needed.add(nid)
            rec, d = nodes[nid], decls[nid]
            if isinstance(d, _FeedDecl):
                continue
            ins = rec.get("inputs", {})
            for n in d.inputs:
                if n not in ins:
                    _fail("E203", f"{d.name}: required input {n!r} is not connected", node=nid)
            for n, ref in ins.items():
                if n not in d.all_inputs():
                    _fail("E202", f"{d.name}: unknown input {n!r}", node=nid)
                src, out = _parse_ref(ref, nodes, decls)
                if order_index[src] >= order_index[nid]:
                    _fail("E216", f"node {nid} reads {ref}, which is not an earlier node", node=nid)
                stack.append(src)
        order = [r["id"] for r in records if r["id"] in needed]

        # types, in document (topological) order: polymorphic nodes are specialised on the
        # actual types of their inputs (internals 2.5), so every later consumer sees
        # concrete output types
        for nid in order:
            d = decls[nid]
            if isinstance(d, _FeedDecl):
                continue
            types = {}
            for n, ref in nodes[nid].get("inputs", {}).items():
                src, out = _parse_ref(ref, nodes, decls)
                got = decls[src].outputs[out]
                fixed = (getattr(decls[src], "output_sizes", None) or {}).get(out)
                if fixed is not None:
                    # a reduction's 1 x 1 record is not a field of the render size
                    _fail("E204", f"{d.name}: input {n!r} reads {ref}, "
                                  + ("a smaller" if callable(fixed) else f"a fixed {fixed[0]} x {fixed[1]}")
                                  + " output that only works as a requested output", node=nid)
                if not R.check_input_type(d.all_inputs()[n], got):
                    _fail("E204", f"{d.name}: input {n!r} needs {R._type_text(d.all_inputs()[n])}, "
                                  f"got {got} from {ref}", node=nid)
                types[n] = got
            if d.polymorphic:
                try:
                    decls[nid] = d.specialise(types)
                except RegistryError as e:
                    _fail("E204", str(e), node=nid)

        # surface channels of an expanded material have fixed types (internals 10.1); the
        # compiler checks recipes, this catches IR documents
        exp = self._expansion
        for ref, want, sid, ch in (exp.channel_types if exp is not None else ()):
            src, out = _parse_ref(ref, nodes, decls)
            if src not in needed:
                continue
            got = decls[src].outputs[out]
            if str(got) != want:
                _fail("E204", f"surface: channel {ch!r} needs {want}, got {got} from {ref}", node=sid,
                      hint="surface channels: albedo and emissive are Color; roughness, metallic, "
                           "height and opacity are Gray", data={"channel": ch})
        return nodes, decls, req, order

    def _plan_memory(self, order, nodes, decls, plans, pinned, size, atlas) -> memory.Schedule:
        """The order of the nodes and which fields wait in main memory (patina.core.memory). E505 when it cannot work."""
        def nbytes(ftype, sz):
            return TexturePool.nbytes(ftype, sz)

        steps = []
        for nid in order:
            d = decls[nid]
            if isinstance(d, _FeedDecl):
                makes = {}
                for out, t in d.outputs.items():
                    a = d.arrays[out]
                    makes[(nid, out)] = nbytes(t, (np.shape(a)[1], np.shape(a)[0]) if np.ndim(a) >= 2 else size)
                steps.append(memory.Step(nid, (), makes, upload=True))
            else:
                reads = dict.fromkeys(_parse_ref(ref, nodes, decls) for ref in nodes[nid].get("inputs", {}).values())
                steps.append(memory.Step(nid, tuple(reads), {(nid, o): nbytes(t, plans[nid].output(o).size) for o, t in d.outputs.items()},
                                         sum(nbytes(h.type, h.size) for h in plans[nid].temps)))
        steps.sort(key=lambda s: not s.upload)       # stable: uploads first
        fixed = nbytes(R.Gray, size) + nbytes(R.Id, size) if atlas is not None else 0      # coverage, island_id
        budget = self.pool.budget
        try:
            plan = memory.schedule(steps, pinned, budget - fixed)
        except memory.TooLarge as e:
            need, big, k = e.need + fixed, max(size), self._shrink
            fits = next((s // k for s in (big >> i for i in range(1, 10)) if need * (s / big) ** 2 <= pool_budget(s)), None)
            less = f", supersample less than x{k}" if k > 1 else ""
            at = f"{big} px" + (f" ({big // k} supersampled x{k})" if k > 1 else "")
            if self._out_of_memory:
                _fail("E505", f"the GPU has less than {2 * budget >> 20} MiB free; this step alone needs {need >> 20} MiB at {at}", e.step,
                      hint="close other programs that use the GPU" + less + (f", render at {fits} px" if fits else "") + ", or use --device cpu",
                      data={"needed": need, "budget": budget, "fits": fits})
            _fail("E505", f"this step alone needs {need >> 20} MiB of textures at {at}; the budget is {budget >> 20} MiB", e.step,
                  hint=(f"render at {fits} px{less}, or raise" if fits else "raise") + f" {POOL_ENV} (MiB) in the environment of the patina "
                       "command or MCP server, read when it starts (an MCP client cannot change it)",
                  data={"needed": need, "budget": budget, "fits": fits})
        info = getattr(self.device, "adapter_info", {}) or {}
        need = plan.host + (plan.peak if str(info.get("adapter_type", "")).upper() == "CPU" else 0)
        free = memory.free_ram()
        if free is not None and need > 1 << 30 and need > 0.9 * free:
            _fail("E505", f"this render needs {need / 2**30:.1f} GiB of main memory at {max(size)} px"
                          + (f" ({max(size) // self._shrink} supersampled x{self._shrink})" if self._shrink > 1 else "")
                          + f"; {free / 2**30:.1f} GiB are free",
                  hint="render at a smaller size (each halving needs a quarter), " + ("supersample less, " if self._shrink > 1 else "")
                       + "or close other programs", data={"needed": need, "free": free})
        plan.budget = budget
        plan.peak, plan.largest = plan.peak + fixed, plan.largest + fixed
        return plan

    def _evaluate(self, doc, size, seed, outputs, profile, feeds) -> EvalResult:
        ph = {"prepare": 0.0, "plan": 0.0, "pipelines": 0.0, "record": 0.0, "submit": 0.0,
              "wait": 0.0, "readback_setup": 0.0, "readback": 0.0}
        tp = time.perf_counter()
        size = (int(size[0]), int(size[1]))
        maxdim = self.device.limits["max-texture-dimension-2d"]
        if min(size) < MIN_SIZE or max(size) > maxdim:
            _fail("E205", f"render size {size} outside {MIN_SIZE}..{maxdim}")
        if size[0] != size[1] or size[0] & (size[0] - 1):
            # blur's decimation and Length units assume a square power-of-two tile (internals 4.1, F6)
            _fail("E205", f"render size {size[0]}x{size[1]} is not a square power of two",
                  hint="use 64, 128, 256, 512, 1024, 2048 or 4096")
        atlas = self._atlas
        if doc.get("wrap", True) is not True:
            if doc.get("wrap") is not False or atlas is None:
                _fail("E302", "wrap=False (an atlas material) needs the mesh's atlas maps",
                      hint="atlas materials come from asset recipes: render the .asset file "
                           "(patina render FILE.asset); in a .pat leave wrap out; tile=\"none\" keeps the borders of an atlas apart")
            cov = np.asarray(atlas.coverage)
            isl = np.asarray(atlas.island_id)
            if cov.shape != (size[1], size[0]) or isl.shape != (size[1], size[0]):
                _fail("E205", f"atlas maps of shape {cov.shape} / {isl.shape} do not match the render "
                              f"size {size[0]}x{size[1]}")
            if not (float(atlas.texel_density) > 0):
                _fail("E205", f"atlas texel density {atlas.texel_density!r} is not positive")
            if doc.get("tile", "xy") != "xy":
                _fail("E302", 'tile="x" (a strip) and tile="none" are for .pat recipes, not for the atlas of an .asset')
        elif atlas is not None:
            _fail("E302", "an atlas description was given for a tiling document (wrap=True)")
        nodes, decls, req, order = _merged(*self._prepare(doc, outputs, feeds))
        raw_seed = doc.get("seed", 0) if seed is None else seed
        if isinstance(raw_seed, bool) or not isinstance(raw_seed, numbers.Integral) \
                or not 0 <= raw_seed <= 0xFFFFFFFF:
            _fail("E205", f"seed {raw_seed!r} is not a whole number from 0 to 4294967295")
        seed = int(raw_seed)
        if atlas is None:
            ctx = Context(size=size, seed=seed, wrap=bool(doc.get("wrap", True)))
        else:
            # the flags tell kernels the fields are real; the textures are uploaded below
            ctx = Context(size=size, seed=seed, wrap=False, texel_density=float(atlas.texel_density),
                          coverage="coverage", island_id="island_id", atlas=atlas)

        # liveness: remaining consumer count per field; requested fields stay pinned
        uses: dict[tuple, int] = {}
        for nid in order:
            for ref in nodes[nid].get("inputs", {}).values():
                key = _parse_ref(ref, nodes, decls)
                uses[key] = uses.get(key, 0) + 1
        pinned = set(req.values())

        tq = time.perf_counter()
        ph["prepare"] = (tq - tp) * 1e3
        # plans (host side only) before any GPU work, so declaration errors come first
        plans = {}
        n_passes = 0
        node_warnings: list[dict] = []
        for nid in order:
            d = decls[nid]
            if isinstance(d, _FeedDecl):
                continue
            rec = nodes[nid]
            try:
                params = d.full_params(rec.get("params", {}))
            except RegistryError as e:
                _fail("E205", str(e), node=nid)
            bound = {n for n in d.optional_inputs if n in rec.get("inputs", {})}
            try:
                plans[nid] = d.plan(ctx, params, bound)
            except R.AtlasUnsupported as e:   # a filter with no atlas form (E303)
                _fail("E303", str(e), node=nid, hint=e.hint)
            except RegistryError as e:   # a parameter combination passes() refuses (E205)
                _fail("E205", str(e), node=nid)
            n_passes += len(plans[nid].dispatches)
            for w in plans[nid].warnings:  # node-warning hook (PassPlan.warn)
                if w["code"] == "W330" and ":" in str(nid):
                    continue   # the stack's own filters (ao, curvature) on bevel strips: expected, not the recipe's
                node_warnings.append(_diag(w["code"], w["message"], nid, w.get("hint"), w.get("data")))
        if _strip(doc):
            # a strip (material(tile="x")): every kernel's neighbourhood reads clamp at the top and
            # bottom edge (common_clamp_y.wgsl); generators stay periodic
            for plan in plans.values():
                for disp in plan.dispatches:
                    disp.kernel = disp.kernel.clamp_y_variant()
        elif doc.get("tile") == "none":     # an atlas laid out on an existing mesh: nothing reads across any border
            for plan in plans.values():
                for disp in plan.dispatches:
                    disp.kernel = disp.kernel.clamp_xy_variant()
        plan_mem = self._plan_memory(order, nodes, decls, plans, pinned, size, atlas)
        order = plan_mem.order
        tr = time.perf_counter()
        ph["plan"] = (tr - tq) * 1e3
        for nid, plan in plans.items():
            for disp in plan.dispatches:
                self.pipeline(disp.kernel, nid)
        ph["pipelines"] = (time.perf_counter() - tr) * 1e3

        import wgpu

        from patina.core.gpu_timing import GpuTimer

        dev = self.device
        B = wgpu.BufferUsage
        fields: dict[tuple, object] = {}
        # Every uniform block (ctx per dispatch size, params per dispatch) and every table goes
        # into one buffer each, at aligned offsets: one buffer per evaluation instead of one
        # or two per dispatch. The bytes each binding sees are the same.
        ua = int(dev.limits.get("min-uniform-buffer-offset-alignment", 256))
        sa = int(dev.limits.get("min-storage-buffer-offset-alignment", 256))
        uni, tabs = bytearray(), bytearray()
        ctx_at: dict[tuple, tuple] = {}
        disp_at: dict[int, tuple] = {}     # id(dispatch) -> (params (off, n), table (off, n) | None)

        def _put(arena, data, align):
            off = (len(arena) + align - 1) // align * align
            arena.extend(b"\0" * (off - len(arena)))
            arena.extend(data)
            return off, len(data)

        for nid, plan in plans.items():
            for disp in plan.dispatches:
                k = disp.kernel
                dsize = (int(disp.size[0]), int(disp.size[1]))
                if dsize not in ctx_at:
                    dctx = ctx.with_size(dsize)
                    if dsize != size and atlas is not None:
                        # the atlas fields exist at the render size only
                        dctx = Context(size=dsize, seed=seed, wrap=False,
                                       texel_density=ctx.texel_density)
                    ctx_at[dsize] = _put(uni, dctx.pack(), ua)
                pa = _put(uni, k.pack_params(disp.params), ua)
                ta = None
                if k.table is not None:
                    tab = np.ascontiguousarray(disp.table, dtype=np.float32)
                    if tab.size == 0:
                        _fail("E502", f"kernel {k.name}: empty table", node=nid)
                    ta = _put(tabs, tab.tobytes(), sa)
                disp_at[id(disp)] = (pa, ta)
        uni_buf = dev.create_buffer_with_data(data=bytes(uni or b"\0" * 16), usage=B.UNIFORM)
        tab_buf = dev.create_buffer_with_data(data=bytes(tabs), usage=B.STORAGE) if tabs else None
        views = self.pool.views
        state = {"enc": dev.create_command_encoder(label="patina-eval"), "pending": False,
                 "submits": 0, "texels": 0}
        pace = Pace(dev, STEP_TEXELS, 1 << 18, SUBMIT_TEXELS)
        host: dict[tuple, np.ndarray] = {}     # fields that left the GPU (patina.core.memory)
        timer = GpuTimer(dev, max_passes=max(1, n_passes)) if profile else None
        if timer is not None and not timer.enabled:
            timer = None

        def end_pass():
            cp = state.pop("cp", None)
            if cp is not None:
                cp.end()

        def flush():
            end_pass()
            if state["pending"]:
                if timer is not None:
                    timer.resolve(state["enc"])
                ts = time.perf_counter()
                pace.submit(state["enc"], state["texels"])
                ph["submit"] += (time.perf_counter() - ts) * 1e3
                state["submits"] += 1
                state["enc"] = dev.create_command_encoder(label="patina-eval")
                state["pending"], state["texels"] = False, 0
                if timer is not None:
                    timings_acc.update({k: timings_acc.get(k, 0.0) + v
                                        for k, v in timer.read_ms().items()})
                    timer.reset()

        timings_acc: dict[str, float] = {}
        self.pool.flush = flush
        t0 = time.perf_counter()

        def release_field(key):
            tex = fields.pop(key, None)
            if tex is not None:
                self.pool.release(tex)

        def read_back(items):
            """{key: array} of textures the recorded work has written; submits it."""
            got = {}
            for part in _chunks(items, READBACK_CHUNK) or [[]]:
                ty = time.perf_counter()
                rb, self._readback_buf = BatchReadback.reusing(dev, part, self._readback_buf, self.readback_keep_max)
                end_pass()
                rb.record(state["enc"])
                ph["readback_setup"] += (time.perf_counter() - ty) * 1e3
                state["pending"] = True
                flush()
                tw = time.perf_counter()
                dev.queue.on_submitted_work_done_sync()
                tx = time.perf_counter()
                ph["wait"] += (tx - tw) * 1e3
                state["done"] = tx
                got.update(rb.read())
                ph["readback"] += (time.perf_counter() - tx) * 1e3
            return got

        def make_room(keys):
            new = [k for k in keys if k not in host and not isinstance(decls[k[0]], _FeedDecl)]
            if new:
                host.update(read_back([(k, fields[k], decls[k[0]].outputs[k[1]]) for k in new]))
            for k in keys:
                release_field(k)

        def bring_back(keys):
            flush()           # a pooled texture may still be read by recorded work, and uploads run before the next submit
            for k in keys:
                d = decls[k[0]]
                arr = d.arrays[k[1]] if isinstance(d, _FeedDecl) else host[k]
                fsize = (int(np.shape(arr)[1]), int(np.shape(arr)[0])) if np.ndim(arr) >= 2 else size
                fields[k] = self.pool.acquire(d.outputs[k[1]], fsize)
                write_texture(dev, fields[k], d.outputs[k[1]], arr)

        atlas_tex = {}
        try:
            if atlas is not None:
                # bound to every full-size neighbourhood kernel (internals 4.2); released at the end
                for nm, ft, arr in (("coverage", R.Gray, atlas.coverage), ("island_id", R.Id, atlas.island_id)):
                    tex = self.pool.acquire(ft, size)
                    write_texture(dev, tex, ft, arr)
                    atlas_tex[nm] = tex
            # uploads first: queue writes land before the next submit's commands
            for nid in order:
                d = decls[nid]
                state["node"] = nid
                if isinstance(d, _FeedDecl) and not plan_mem.tight:      # else each comes in when it is first read
                    for out, ftype in d.outputs.items():
                        a = d.arrays[out]
                        # a feed may have its own size (a triplanar source tile)
                        fsize = (int(a.shape[1]), int(a.shape[0])) if np.ndim(a) >= 2 else size
                        tex = self.pool.acquire(ftype, fsize)
                        write_texture(dev, tex, ftype, d.arrays[out])
                        fields[(nid, out)] = tex
                    for out in d.outputs:
                        if (nid, out) not in pinned and uses.get((nid, out), 0) == 0:
                            release_field((nid, out))
            for nid in order:
                d = decls[nid]
                if isinstance(d, _FeedDecl):
                    continue
                state["node"] = nid
                rec = nodes[nid]
                plan = plans[nid]
                if nid in plan_mem.evict:
                    make_room(plan_mem.evict[nid])
                if nid in plan_mem.load:
                    bring_back(plan_mem.load[nid])
                in_tex = {n: fields[_parse_ref(ref, nodes, decls)]
                          for n, ref in rec.get("inputs", {}).items()}
                handle_tex = {}
                for out in d.outputs:
                    tex = self.pool.acquire(d.outputs[out], plan.output(out).size)
                    fields[(nid, out)] = tex
                    handle_tex[id(plan.output(out))] = tex
                temps = []
                for h in plan.temps:
                    t = self.pool.acquire(h.type, h.size)
                    handle_tex[id(h)] = t
                    temps.append(t)

                def tex_of(h):
                    if h.kind == "input":
                        return in_tex[h.name]
                    if h.kind == "dummy":
                        return self.dummy(h.type)
                    return handle_tex[id(h)]

                for disp in plan.dispatches:
                    k = disp.kernel
                    pipe, bgls = self.pipeline(k, nid)
                    dsize = (int(disp.size[0]), int(disp.size[1]))
                    (po, pn), ta = disp_at[id(disp)]
                    co, cn = ctx_at[dsize]
                    e0 = [{"binding": 0, "resource": {"buffer": uni_buf, "offset": co, "size": cn}},
                          {"binding": 1, "resource": {"buffer": uni_buf, "offset": po, "size": pn}}]
                    if ta is not None:
                        e0.append({"binding": 2, "resource": {"buffer": tab_buf, "offset": ta[0],
                                                              "size": ta[1]}})
                    e1 = []
                    for i, (n, t) in enumerate(k.group1()):
                        if n in disp.inputs:
                            tex = tex_of(disp.inputs[n])
                        elif n in atlas_tex and dsize == size:   # coverage / island_id
                            tex = atlas_tex[n]
                        else:  # tiling, or a pass of another size: 1 x 1 dummies, flags 0
                            tex = self.dummy(t)
                        e1.append({"binding": i, "resource": views(tex)})
                    e2 = [{"binding": j, "resource": views(tex_of(disp.outputs[n]))}
                          for j, n in enumerate(k.outputs)]
                    bgs = [dev.create_bind_group(layout=bgls[g], entries=e)
                           for g, e in enumerate((e0, e1, e2))]
                    if timer is not None:
                        # one pass per dispatch, so each gets its own timestamps
                        tw = timer.pass_writes(nid)
                        cp = state["enc"].begin_compute_pass(timestamp_writes=tw)
                    else:
                        # all dispatches of a command buffer share one pass; WebGPU makes every
                        # dispatch its own usage scope, so wgpu still puts a barrier between a
                        # dispatch that writes a texture and one that reads it
                        cp = state.get("cp")
                        if cp is None:
                            cp = state["cp"] = state["enc"].begin_compute_pass()
                    cp.set_pipeline(pipe)
                    for g, bg in enumerate(bgs):
                        cp.set_bind_group(g, bg)
                    cp.dispatch_workgroups((dsize[0] + WORKGROUP - 1) // WORKGROUP,
                                           (dsize[1] + WORKGROUP - 1) // WORKGROUP, 1)
                    if timer is not None:
                        cp.end()
                    state["pending"] = True
                    state["texels"] += dsize[0] * dsize[1]
                    if state["texels"] >= pace.size:
                        flush()

                for t in temps:
                    self.pool.release(t)
                for ref in rec.get("inputs", {}).values():
                    key = _parse_ref(ref, nodes, decls)
                    uses[key] -= 1
                    if uses[key] == 0 and key not in pinned:
                        release_field(key)
                        host.pop(key, None)
                for out in d.outputs:
                    key = (nid, out)
                    if key not in pinned and uses.get(key, 0) == 0:
                        release_field(key)

            state["node"] = None
            # the readback copies ride in the last command buffer (one submit, one map, unless the outputs are huge)
            got = read_back([(key, fields[key], decls[key[0]].outputs[key[1]]) for key in dict.fromkeys(req.values())
                             if key in fields and key not in host])
            result = {}
            for name, key in req.items():
                a = got.pop(key, None)
                if a is None:
                    a = host.pop(key, None)          # it left early
                if a is None:                        # asked for twice, or an upload nothing read
                    first = next((n for n, k in req.items() if k == key and n in result), None)
                    d = decls[key[0]]
                    a = result[first].copy() if first is not None else np.array(_texels(d.outputs[key[1]], d.arrays[key[1]]))
                    if first is None and a.shape[-1] == 1:
                        a = a[..., 0]
                result[name] = a
            ph["record"] = (state["done"] - t0) * 1e3 - ph["submit"] - ph["readback_setup"] - ph["wait"]
            gpu_ms = (state["done"] - t0) * 1e3
        except EvaluationError as e:
            # name the node that was running (internals 8.2), e.g. E505 from the pool
            for dg in e.diagnostics:
                if "node" not in dg and state.get("node") is not None:
                    dg["node"] = state["node"]
            raise
        except wgpu.GPUOutOfMemoryError:
            raise                          # _evaluate_within tries again in half the budget
        except wgpu.GPUError as e:
            _fail("E502", f"wgpu validation error: {e}", node=state.get("node"))
        finally:
            tz = time.perf_counter()
            # Everything recorded was submitted by flush(), or nothing was; either way
            # no unsubmitted command buffer refers to pool textures any more.
            state.pop("cp", None)
            state["enc"] = None
            for key in list(fields):
                release_field(key)
            for tex in atlas_tex.values():
                self.pool.release(tex)
            self.pool.flush = None
            self.pool.trim(self.pool.budget // 2)
            ph["release"] = (time.perf_counter() - tz) * 1e3

        timings = None
        if profile:
            timings = dict(timings_acc) if timings_acc else {}
            timings["total"] = gpu_ms
        stats = {"nodes": len(order), "passes": n_passes, "submits": state["submits"],
                 "pool_created": self.pool.created, "pool_reused": self.pool.reused,
                 "pool_peak_bytes": self.pool.peak, "pipelines": len(self._pipelines),
                 "memory": {"peak": plan_mem.peak, "largest_step": plan_mem.largest, "host": plan_mem.host, "moved": plan_mem.moved,
                            "budget": plan_mem.budget},
                 "phase_ms": {k: round(v, 3) for k, v in ph.items()}}
        types = {name: str(decls[nid].outputs[out]) for name, (nid, out) in req.items()}
        return EvalResult(fields=result, adapter=self.adapter, timings=timings,
                          warnings=node_warnings, stats=stats, types=types)

    # ---------------------------------------------------------------- NaN trace
    def _trace_nan(self, doc, size, seed, feeds, res, key) -> dict:
        """Walk from a bad output back through the inputs to the first bad node."""
        nodes = {r["id"]: r for r in doc["nodes"]}
        decls = {nid: (_FeedDecl(nid, feeds[nid]) if r["type"] == FEED_TYPE
                       else self.lookup(r["type"])) for nid, r in nodes.items()}
        ref = doc.get("outputs", {}).get(key) or doc.get("names", {}).get(key) or key
        nid, _ = _parse_ref(ref, nodes, decls)
        seen = set()
        while nid not in seen:
            seen.add(nid)
            ins = nodes[nid].get("inputs", {})
            if not ins:
                break
            r = self._evaluate(doc, size, seed, list(ins.values()), False, feeds)
            bad = [ref for ref, a in r.fields.items()
                   if a.dtype.kind == "f" and not np.isfinite(a).all()]
            if not bad:
                break
            nid, _ = _parse_ref(bad[0], nodes, decls)
        t = nodes[nid]["type"]
        a = res.fields[key]
        return _diag("E501", f"{t} (node {nid}) produced NaN or Inf", node=nid,
                     hint="check this node's parameters and inputs (division by zero, log or "
                          "pow of a negative value)",
                     data={"output": key, "nonfinite_texels": int((~np.isfinite(a)).sum())})


# --------------------------------------------------------------------------
# Module-level API

_EVALUATORS: dict[int, Evaluator] = {}


def get_evaluator(device=None, *, spec: str | None = None) -> tuple[Evaluator, list[dict]]:
    """The process-wide evaluator for a device (default: PATINA_DEVICE selection)."""
    warnings: list[dict] = []
    if device is None:
        from patina.core.device import DeviceSelectionError, default_device

        try:
            rec, device, warnings = default_device(spec)
        except DeviceSelectionError as e:
            _fail("E503", str(e), hint="PATINA_DEVICE=cpu|gpu|<name substring>")
        adapter = rec.device
    else:
        adapter = None
    ev = _EVALUATORS.get(id(device))
    if ev is None or ev.device is not device:
        ev = Evaluator(device, adapter=adapter)
        _EVALUATORS[id(device)] = ev
    return ev, list(warnings)


def evaluate(doc: dict, *, size: tuple[int, int], seed: int | None = None,
             outputs: list[str] | None = None, device=None, profile: bool = False,
             feeds: dict | None = None, atlas=None, supersample: int = 1) -> EvalResult:
    """Evaluate an IR document. See the module docstring.

    ``outputs``: channel names from ``doc["outputs"]``, names from ``doc["names"]``,
    or references (``"n3.out"``, ``"n3"`` for the default output); the result's
    ``fields`` are keyed by the strings given. Default: every channel in
    ``doc["outputs"]``. ``feeds`` (internal, tests): node id -> {output: array or
    (array, field type name)} for nodes of type ``"__feed__"``; a bare array's type is
    guessed (uint32: Id, 2-D: Gray, 2 channels: Vec2, 4 channels: Color). ``supersample``: see
    ``Evaluator.evaluate``.
    """
    ev, warnings = get_evaluator(device)
    res = ev.evaluate(doc, size=size, seed=seed, outputs=outputs, profile=profile, feeds=feeds,
                      atlas=atlas, supersample=supersample)
    res.warnings = warnings + res.warnings
    return res
