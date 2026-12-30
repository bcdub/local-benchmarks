"""Run generated Python inside CPython-on-WASI; nothing touches the host interpreter.

The runtime is the pinned ``cpython-wasi-build`` 3.15.2 archive vendored at
``runtime/python.zip``.  It is extracted once into ``<data>/.wasi`` (or a temp
cache when ``data`` is not writable) and then driven in-process by ``wasmtime``.
Guest memory, fuel, and stdout are bounded per execution.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path

RUNTIME_ZIP = Path(__file__).resolve().parent / "runtime" / "python.zip"
RUNTIME_SHA256 = "b8a63559c56760bbdc310dedb74fd69d10bcbafae26b705bea0ad353ad256888"
STDOUT_LIMIT = 65536

# Compiled wasmtime artifacts keyed by the absolute python.wasm path.
_ENGINES: dict[str, tuple] = {}
_ENGINE_LOCK = threading.Lock()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for block in iter(lambda: fp.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_runtime_zip(path: Path = RUNTIME_ZIP) -> None:
    got = _sha256(path)
    if got != RUNTIME_SHA256:
        raise ValueError(
            f"WASI runtime archive digest mismatch: {got} != {RUNTIME_SHA256}"
        )


def _extract(dest: Path) -> None:
    verify_runtime_zip()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f".{dest.name}.tmp-{os.getpid()}-{threading.get_ident()}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        with zipfile.ZipFile(RUNTIME_ZIP) as zf:
            for info in zf.infolist():
                name = info.filename
                if name.startswith("/") or ".." in Path(name).parts:
                    raise ValueError(f"unsafe runtime archive member: {name!r}")
            zf.extractall(tmp)
        if not (tmp / "python.wasm").is_file():
            raise ValueError("runtime archive is missing python.wasm")
        try:
            tmp.rename(dest)
        except OSError:
            # Another process won the race; reuse its extraction.
            shutil.rmtree(tmp, ignore_errors=True)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)


def runtime_root(data: Path | None = None) -> Path:
    """Return a directory containing ``python.wasm`` and ``lib/``.

    Resolution order: ``LOCALBENCH_CODING_WASI`` env var, ``<data>/.wasi``,
    then a per-user temp cache.  Extraction happens lazily on first use.
    """
    env = os.environ.get("LOCALBENCH_CODING_WASI")
    if env:
        root = Path(env)
        if (root / "python.wasm").is_file():
            return root

    candidates: list[Path] = []
    if data is not None:
        candidates.append(Path(data) / ".wasi")
    candidates.append(Path(tempfile.gettempdir()) / "localbench-coding-wasi")

    last_error: OSError | None = None
    for dest in candidates:
        if (dest / "python.wasm").is_file() and (dest / "lib").is_dir():
            return dest
        try:
            _extract(dest)
            return dest
        except OSError as exc:  # e.g. read-only data directory
            last_error = exc
            continue
    if last_error is not None:
        raise last_error
    raise RuntimeError("unable to materialise the WASI runtime")


def _compiled(root: Path):
    key = str((root / "python.wasm").resolve())
    with _ENGINE_LOCK:
        entry = _ENGINES.get(key)
        if entry is None:
            import wasmtime

            config = wasmtime.Config()
            config.consume_fuel = True
            config.cranelift_opt_level = "none"
            engine = wasmtime.Engine(config)
            module = wasmtime.Module.from_file(engine, key)
            linker = wasmtime.Linker(engine)
            linker.define_wasi()
            entry = (wasmtime, engine, module, linker)
            _ENGINES[key] = entry
        return entry


def execute(
    root: Path,
    script: str,
    *,
    stdin: str | None = None,
    memory: int = 128 << 20,
    fuel: int = 2_000_000_000,
    stdout_limit: int = STDOUT_LIMIT,
    capture_stderr: bool = False,
    dev_mode: bool = False,
) -> dict:
    """Execute ``script`` with ``python -B -S -c`` in a fresh WASI store.

    Returns a dict with ``ok`` (clean exit 0), ``exit_code``, ``reason``,
    ``stdout``/``stderr`` bytes, ``truncated``, and ``infrastructure``.
    Never raises for guest failures; host/runtime problems set
    ``infrastructure`` True and ``ok`` False.
    """
    try:
        wasmtime, engine, module, linker = _compiled(root)
    except Exception as exc:
        return dict(
            ok=False, exit_code=None,
            reason=f"WASI infrastructure error: {type(exc).__name__}: {exc}"[:300],
            stdout=b"", stderr=b"", truncated=False, infrastructure=True,
        )
    out = bytearray()
    err = bytearray()

    def capture(buf: bytearray):
        def write(chunk: bytes) -> int:
            room = stdout_limit + 1 - len(buf)
            if room > 0:
                buf.extend(chunk[:room])
            return len(chunk)

        return write

    tmp_name = None
    try:
        with wasmtime.Store(engine) as store:
            store.set_limits(memory_size=memory)
            store.set_fuel(fuel)
            wasi = wasmtime.WasiConfig()
            wasi.argv = ["python", "-B", "-S"] + (["-X", "dev"] if dev_mode else []) + ["-c", script]
            wasi.preopen_dir(str(root / "lib"), "/lib", fs_mutable=False)
            wasi.env = [("PYTHONHOME", "/"), ("PYTHONHASHSEED", "0")]
            wasi.stdout_custom = capture(out)
            if capture_stderr:
                wasi.stderr_custom = capture(err)
            else:
                wasi.stderr_custom = lambda chunk: len(chunk)
            if stdin is not None:
                fp = tempfile.NamedTemporaryFile(mode="wb", delete=False)
                tmp_name = fp.name
                fp.write((stdin.rstrip("\n") + "\n").encode("utf-8"))
                fp.close()
                wasi.stdin_file = tmp_name
            store.set_wasi(wasi)
            instance = linker.instantiate(store, module)
            try:
                instance.exports(store)["_start"](store)
                exit_code = 0
            except wasmtime.ExitTrap as exc:
                exit_code = exc.code
        if exit_code != 0:
            return dict(
                ok=False, exit_code=exit_code, reason="runtime error",
                stdout=bytes(out), stderr=bytes(err),
                truncated=len(out) > stdout_limit, infrastructure=False,
            )
        return dict(
            ok=True, exit_code=0, reason=None,
            stdout=bytes(out), stderr=bytes(err),
            truncated=len(out) > stdout_limit, infrastructure=False,
        )
    except wasmtime.Trap:
        return dict(
            ok=False, exit_code=None, reason="fuel exhausted or trap",
            stdout=bytes(out), stderr=bytes(err),
            truncated=len(out) > stdout_limit, infrastructure=False,
        )
    except Exception as exc:  # runtime missing, wasmtime error, bad module, ...
        return dict(
            ok=False, exit_code=None,
            reason=f"WASI infrastructure error: {type(exc).__name__}: {exc}"[:300],
            stdout=bytes(out), stderr=bytes(err),
            truncated=len(out) > stdout_limit, infrastructure=True,
        )
    finally:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
