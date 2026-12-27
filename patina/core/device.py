"""Adapter selection and device creation for patina.

`PATINA_DEVICE` picks the adapter:

- ``cpu``: the first Vulkan adapter of type CPU (Mesa lavapipe).
- ``gpu``: the best hardware adapter: DiscreteGPU, else IntegratedGPU (RADV).
  Never lavapipe; no hardware adapter is error E503.
- anything else: a case-insensitive substring of the adapter's device name,
  vendor or description (``5080``, ``nvidia``, ``llvmpipe``); no match is E503.
- unset: like ``gpu``, but with no hardware adapter at all it uses lavapipe and
  says so (warning W512), so a sandboxed run without the variable still works.

The chosen adapter's name is reported with
every render (``EvalResult.adapter``). The ``nvidia-smi`` VRAM guard
(``vram_guard``) runs only when the chosen adapter is NVIDIA.

Only the Vulkan backend is enumerated (`set_instance_extras(backends=["Vulkan"])`),
which also hides the llvmpipe OpenGL adapter that would otherwise appear twice.
On macOS only Metal is enumerated instead; there is no CPU adapter there.

When ``cpu`` is requested we also set ``VK_LOADER_DRIVERS_SELECT=*lvp*`` before
the Vulkan instance exists, so the NVIDIA driver is never loaded at all. That keeps
CPU runs from touching the real GPU (and is cheaper). The variable only works if
it is set before the first adapter enumeration in the process.

Limits: the device requests the adapter's own values for the limits patina
depends on. wgpu-py 0.33 already fills every limit that is not given with the
adapter's value (unlike WebGPU, whose default is the spec minimum: 4 storage
textures per stage, 128 MiB storage buffer binding), but we pass them
explicitly so a change in wgpu-py cannot lower them silently.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

ENV_VAR = "PATINA_DEVICE"

# Limits patina requests at the adapter's maximum.
REQUESTED_LIMITS = (
    "max-storage-textures-per-shader-stage",
    "max-sampled-textures-per-shader-stage",
    "max-storage-buffers-per-shader-stage",
    "max-storage-buffer-binding-size",
    "max-buffer-size",
    "max-texture-dimension-2d",
    "max-compute-workgroup-storage-size",
    "max-compute-invocations-per-workgroup",
    "max-compute-workgroup-size-x",
    "max-compute-workgroup-size-y",
    "max-compute-workgroups-per-dimension",
    "max-bind-groups",
)
# Not requested: max-bindings-per-bind-group. NVIDIA reports 4294967295 and
# wgpu-native clamps the device to 1000 (measured); patina uses far fewer.

# Features patina enables when the adapter has them. None is required.
OPTIONAL_FEATURES = ("timestamp-query",)

_instance_configured = False


class DeviceSelectionError(RuntimeError):
    code = "E503"


@dataclass
class AdapterRecord:
    index: int
    device: str
    vendor: str
    description: str
    adapter_type: str
    backend_type: str
    adapter: object = field(repr=False)
    notes: list = field(default_factory=list, repr=False)   # selection warnings (dicts, internals 8.2)

    @property
    def is_nvidia(self) -> bool:
        return "nvidia" in (self.vendor + " " + self.device).lower() or self.vendor == "4318"

    @classmethod
    def from_adapter(cls, index, adapter):
        info = adapter.info
        return cls(
            index=index,
            device=info["device"],
            vendor=info["vendor"],
            description=info["description"],
            adapter_type=info["adapter_type"],
            backend_type=info["backend_type"],
            adapter=adapter,
        )

def _configure_instance(spec: str) -> None:
    """Must run before the first enumerate/request_adapter call in the process."""
    global _instance_configured
    if _instance_configured:
        return
    if spec == "cpu" and "VK_LOADER_DRIVERS_SELECT" not in os.environ:
        os.environ["VK_LOADER_DRIVERS_SELECT"] = "*lvp*"
    from wgpu.backends.wgpu_native.extras import set_instance_extras

    set_instance_extras(backends=["Metal" if sys.platform == "darwin" else "Vulkan"])
    _instance_configured = True


def device_spec() -> str:
    return os.environ.get(ENV_VAR, "").strip().lower()


def list_adapters(spec: str | None = None) -> list[AdapterRecord]:
    spec = device_spec() if spec is None else spec
    _configure_instance(spec)
    import wgpu

    return [
        AdapterRecord.from_adapter(i, a)
        for i, a in enumerate(wgpu.gpu.enumerate_adapters_sync())
    ]


def pick_adapter(records: list[AdapterRecord], spec: str) -> AdapterRecord:
    """Pure selection rule, testable without a GPU."""
    spec = spec.strip().lower()
    vulkan = [r for r in records if r.backend_type == "Vulkan"]
    pool = vulkan or records
    if not pool:
        raise DeviceSelectionError("no wgpu adapters found")

    def by_type(*types):
        for t in types:
            for r in pool:
                if r.adapter_type == t:
                    return r
        return None

    if spec == "cpu":
        hit = by_type("CPU")
    elif spec == "gpu":
        hit = by_type("DiscreteGPU", "IntegratedGPU")
    elif spec == "":
        hit = by_type("DiscreteGPU", "IntegratedGPU", "CPU")
        if hit is not None and hit.adapter_type == "CPU":
            hit.notes.append({
                "code": "W512", "severity": "warning",
                "message": f"no hardware GPU is visible; rendering on {hit.device}",
                "hint": f"set {ENV_VAR}=cpu to silence this, or run outside the sandbox"})
    else:
        hit = next(
            (
                r
                for r in pool
                if spec in r.device.lower()
                or spec in r.vendor.lower()
                or spec in r.description.lower()
            ),
            None,
        )
    if hit is None:
        names = ", ".join(f"{r.device} ({r.adapter_type})" for r in pool)
        raise DeviceSelectionError(
            f"{ENV_VAR}={spec!r} matches no adapter; available: {names}"
        )
    return hit


def select_adapter(spec: str | None = None) -> AdapterRecord:
    spec = device_spec() if spec is None else spec.strip().lower()
    return pick_adapter(list_adapters(spec), spec)


def create_device(record: AdapterRecord, extra_features=(), extra_limits=None):
    """Request a device with the adapter's maximum for REQUESTED_LIMITS."""
    adapter = record.adapter
    feats = [f for f in OPTIONAL_FEATURES if f in adapter.features]
    feats += [f for f in extra_features if f not in feats]
    limits = {k: adapter.limits[k] for k in REQUESTED_LIMITS if k in adapter.limits}
    if extra_limits:
        limits.update(extra_limits)
    return adapter.request_device_sync(
        label=f"patina:{record.device}",
        required_features=feats,
        required_limits=limits,
    )


def open_device(spec: str | None = None):
    """Select and open in one step. Returns (AdapterRecord, GPUDevice)."""
    rec = select_adapter(spec)
    return rec, create_device(rec)


# ------------------------------------------------------------------ VRAM guard

LIGHT_WORK_MIB = 2048   # 512 px to 2K evaluations
HEAVY_WORK_MIB = 10240  # bakes and 4K exports


def nvidia_free_mib() -> int | None:
    """Free VRAM of the first NVIDIA GPU, or None when unknown (sandbox, no driver)."""
    import subprocess

    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    try:
        return int(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def vram_guard(record: AdapterRecord, records: list[AdapterRecord], need_mib=LIGHT_WORK_MIB,
               free_mib=None) -> tuple[AdapterRecord, list[dict]]:
    """Apply the VRAM guard to a chosen adapter. Only NVIDIA adapters are checked.

    Returns (adapter to use, warnings). Below ``need_mib`` free, falls back to
    lavapipe (W510); unknown free VRAM goes ahead with W511.
    """
    if not record.is_nvidia:
        return record, []
    free = nvidia_free_mib() if free_mib is None else free_mib
    if free is None:
        return record, [{"code": "W511", "severity": "warning",
                         "message": "free VRAM is unknown (nvidia-smi unavailable); going ahead on "
                                    f"{record.device}"}]
    if free >= need_mib:
        return record, []
    cpu = next((r for r in records if r.adapter_type == "CPU" and r.backend_type == "Vulkan"), None)
    if cpu is None:
        raise DeviceSelectionError(
            f"only {free} MiB VRAM free on {record.device} (need {need_mib}) and no lavapipe adapter")
    return cpu, [{"code": "W510", "severity": "warning",
                  "message": f"only {free} MiB VRAM free on {record.device} (need {need_mib}); "
                             f"rendering on {cpu.device} instead",
                  "data": {"free_mib": free, "need_mib": need_mib}}]


_DEFAULT: dict = {}


def default_device(spec: str | None = None, need_mib=LIGHT_WORK_MIB):
    """Process-wide (AdapterRecord, GPUDevice, warnings) for ``spec`` (default: PATINA_DEVICE).

    Opened once per spec and reused, so pipelines cached per device stay warm.
    """
    spec = device_spec() if spec is None else spec.strip().lower()
    if spec not in _DEFAULT:
        records = list_adapters(spec)
        rec = pick_adapter(records, spec)
        warnings = list(rec.notes)
        # whenever the chosen adapter is NVIDIA, also when named explicitly (internals 3.5)
        rec, w = vram_guard(rec, records, need_mib)
        warnings += w
        _DEFAULT[spec] = (rec, create_device(rec), warnings)
    return _DEFAULT[spec]
