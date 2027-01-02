"""Default service implementations. No model libraries are imported at startup."""
from __future__ import annotations

import importlib
import os
import inspect
from importlib.util import find_spec
import subprocess
import threading
import time
from typing import Any

from backend.contracts.services import CapabilityProvider, ExecutionContext


class TorchDevices:
    def select(self) -> str:
        import torch
        if torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
        return "cpu"


class ModelStore:
    """For pipeline objects; existing tensor-level ModelCache remains authoritative."""
    def __init__(self):
        self._models = {}
        self._lock = threading.RLock()

    def get_or_load(self, key, load):
        with self._lock:
            if key not in self._models:
                self._models[key] = load()
            return self._models[key]

    def clear(self):
        with self._lock:
            self._models.clear()

    close = clear


class SubprocessRunner:
    def run(self, command, *, context: ExecutionContext, env=None) -> str:
        context.check_cancelled()
        # Output is read on a separate thread so cancellation also works when
        # a native process produces no output for a long time.
        process = subprocess.Popen(list(command), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        lines = []
        completed = threading.Event()
        def wait():
            try:
                process.wait()
            finally:
                completed.set()
        def read():
            assert process.stdout is not None
            try:
                for line in process.stdout:
                    lines.append(line)
            finally:
                if hasattr(process.stdout, "close"):
                    process.stdout.close()
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        waiter = threading.Thread(target=wait, daemon=True)
        waiter.start()
        cursor = 0
        try:
            while not completed.is_set():
                context.check_cancelled()
                while cursor < len(lines):
                    context.progress(lines[cursor])
                    cursor += 1
                context.cancelled.wait(0.05)
            # A grandchild may inherit stdout. Never block on its EOF or on
            # TextIOWrapper.close() from another thread while a read is pending.
            deadline = time.monotonic() + 2
            while reader.is_alive():
                context.check_cancelled()
                if time.monotonic() >= deadline:
                    raise TimeoutError("Child exited but its output pipe remained open")
                reader.join(timeout=0.05)
            for line in lines[cursor:]:
                context.progress(line)
            context.check_cancelled()
            output = "".join(lines)
            if process.returncode:
                raise RuntimeError(f"Process exited with {process.returncode}: {output[-5000:]}")
            return output
        finally:
            if not completed.is_set():
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            reader.join(timeout=0.1)


class ModuleCapability:
    """Lazy adapter for a migrated module, with explicitly injected operations."""
    def __init__(self, module: str, arguments: dict[str, dict[str, Any]] | None = None):
        self.module_name = module
        self._module = None
        self.arguments = arguments or {}
        self._lock = threading.RLock()
        self.required_modules: tuple[str, ...] = ()

    def missing_dependencies(self) -> list[str]:
        return [name for name in self.required_modules if find_spec(name) is None]

    def module(self):
        with self._lock:
            if self._module is None:
                self._module = importlib.import_module(self.module_name)
            return self._module

    def call(self, operation: str, *args, **kwargs):
        supplied = self.arguments.get(operation, {})
        if supplied.keys() & kwargs.keys():
            raise TypeError("Injected dependencies cannot be overridden by inference arguments")
        with self._lock:
            target = self.module()
            for part in operation.split("."):
                target = getattr(target, part)
            if "context" in inspect.signature(target).parameters and "context" not in kwargs:
                kwargs["context"] = ExecutionContext()
            return target(*args, **kwargs, **supplied)


class InjectedOperation:
    """Bind a provider's operation at assembly time, without importing it."""
    def __init__(self, provider: CapabilityProvider, operation: str):
        self._provider = provider
        self._operation = operation

    def __call__(self, *args, **kwargs):
        return self._provider.call(self._operation, *args, **kwargs)

class LegacyModelLoader:
    """Keep distinct loader instances per executor and memory configuration."""
    def __init__(self):
        self._store = ModelStore()

    def __call__(self, quantization="none", cpu_offload=False):
        from backend.plugins.image.api.model import ModelLoaderService
        return self._store.get_or_load((quantization, cpu_offload),
            lambda: ModelLoaderService(quantization=quantization, cpu_offload=cpu_offload))

    def close(self):
        self._store.clear()
