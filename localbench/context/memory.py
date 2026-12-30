"""Small, dependency-free memory guard for macOS and NVIDIA hosts.

The thresholds match the original depth ladder: on macOS at least 12% free
memory and less than 1 GiB of swap growth; on NVIDIA at least 10% free GPU
memory and less than 1 GiB of GPU-memory growth.  Sampling failures are
non-fatal and are reported with ``available=False`` so a portable run is never
blocked by a missing optional telemetry binary.
"""
from __future__ import annotations

import platform
import re
import shutil
import subprocess
from typing import Optional

MIN_FREE_PCT = 12.0
MIN_GPU_FREE_PCT = 10.0
MAX_SWAP_GROWTH_MB = 1024.0
MAX_GPU_GROWTH_MB = 1024.0


def _cmd(args: list[str], timeout: float = 2.0) -> Optional[str]:
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=timeout).strip()
    except Exception:
        return None


def _host_meminfo_pct() -> Optional[float]:
    try:
        text = open("/proc/meminfo", encoding="ascii", errors="ignore").read()
        tm = re.search(r"^MemTotal:\s+(\d+)", text, re.M)
        am = re.search(r"^MemAvailable:\s+(\d+)", text, re.M)
        if not tm or not am:
            return None
        total = int(tm.group(1))
        avail = int(am.group(1))
        return 100.0 * avail / total if total else None
    except Exception:
        return None


def _mac_swap_mb() -> Optional[float]:
    out = _cmd(["sysctl", "-n", "vm.swapusage"])
    if not out:
        return None
    m = re.search(r"used\s*=\s*([\d.]+)([MG])", out)
    if not m:
        return None
    return float(m.group(1)) * (1024.0 if m.group(2) == "G" else 1.0)


def _rss_mb(pid: Optional[int]) -> Optional[float]:
    if not pid:
        return None
    out = _cmd(["ps", "-o", "rss=", "-p", str(int(pid))])
    if not out:
        return None
    try:
        return float(out.split()[0]) / 1024.0
    except Exception:
        return None


def _footprint_mb(pid: Optional[int]) -> Optional[float]:
    if not pid or platform.system() != "Darwin":
        return None
    try:
        import ctypes as c

        buf = (c.c_uint64 * 12)()
        if c.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(int(pid), 0, c.byref(buf)):
            return None
        return float(buf[9]) / (1024.0 * 1024.0)
    except Exception:
        return None


def _nvidia(gpu: int = 0) -> Optional[dict]:
    if not shutil.which("nvidia-smi"):
        return None
    out = _cmd(
        [
            "nvidia-smi",
            "--query-gpu=index,memory.total,memory.used,memory.free",
            "--format=csv,noheader,nounits",
        ]
    )
    if not out:
        return None
    rows = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        try:
            rows.append((int(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])))
        except ValueError:
            continue
    if not rows:
        return None
    chosen = next((r for r in rows if r[0] == int(gpu)), rows[0])
    _, total, used, free = chosen
    return dict(
        gpu=int(chosen[0]),
        gpu_total_mb=total,
        gpu_used_mb=used,
        gpu_free_mb=free,
        gpu_free_pct=(100.0 * free / total) if total else None,
    )


def sample(pid: Optional[int] = None, gpu: int = 0) -> dict:
    """Return a best-effort snapshot; never raises."""
    out = dict(platform=platform.system(), available=False, pid=pid)
    try:
        out["rss_mb"] = _rss_mb(pid)
        out["physical_mb"] = _footprint_mb(pid)
        system = platform.system()
        if system == "Darwin":
            text = _cmd(["memory_pressure", "-Q"])
            if text:
                m = re.search(r"(\d+)%", text)
                if m:
                    out["free_pct"] = float(m.group(1))
            swap = _mac_swap_mb()
            if swap is not None:
                out["swap_mb"] = swap
            if "free_pct" in out or "swap_mb" in out:
                out["available"] = True
        else:
            pct = _host_meminfo_pct()
            if pct is not None:
                out["free_pct"] = pct
            swap = _mac_swap_mb()
            if swap is not None:
                out["swap_mb"] = swap
            if "free_pct" in out:
                out["available"] = True
        nv = _nvidia(gpu)
        if nv:
            out.update(nv)
            out["available"] = True
    except Exception:
        pass
    return out


def growth(snap: dict, base: Optional[dict]) -> dict:
    """Compute growth fields relative to a baseline snapshot."""
    out = dict(snap)
    if base:
        if snap.get("swap_mb") is not None and base.get("swap_mb") is not None:
            out["swap_growth_mb"] = snap["swap_mb"] - base["swap_mb"]
        if snap.get("gpu_used_mb") is not None and base.get("gpu_used_mb") is not None:
            out["gpu_used_growth_mb"] = snap["gpu_used_mb"] - base["gpu_used_mb"]
    return out


def safe(snap: dict, base: Optional[dict] = None) -> bool:
    """Apply the macOS/NVIDIA headroom guard to a snapshot."""
    if not snap or not snap.get("available"):
        return True
    g = growth(snap, base)
    if g.get("free_pct") is not None and g["free_pct"] < MIN_FREE_PCT:
        return False
    if g.get("gpu_free_pct") is not None and g["gpu_free_pct"] < MIN_GPU_FREE_PCT:
        return False
    if g.get("swap_growth_mb") is not None and g["swap_growth_mb"] >= MAX_SWAP_GROWTH_MB:
        return False
    if g.get("gpu_used_growth_mb") is not None and g["gpu_used_growth_mb"] >= MAX_GPU_GROWTH_MB:
        return False
    return True


def reason(snap: dict, base: Optional[dict] = None) -> str:
    if not snap or not snap.get("available"):
        return "telemetry unavailable"
    g = growth(snap, base)
    if g.get("free_pct") is not None and g["free_pct"] < MIN_FREE_PCT:
        return f"free memory {g['free_pct']:.1f}% < {MIN_FREE_PCT:.0f}%"
    if g.get("gpu_free_pct") is not None and g["gpu_free_pct"] < MIN_GPU_FREE_PCT:
        return f"GPU free memory {g['gpu_free_pct']:.1f}% < {MIN_GPU_FREE_PCT:.0f}%"
    if g.get("swap_growth_mb") is not None and g["swap_growth_mb"] >= MAX_SWAP_GROWTH_MB:
        return f"swap growth {g['swap_growth_mb']:.0f} MiB"
    if g.get("gpu_used_growth_mb") is not None and g["gpu_used_growth_mb"] >= MAX_GPU_GROWTH_MB:
        return f"GPU growth {g['gpu_used_growth_mb']:.0f} MiB"
    return "ok"
