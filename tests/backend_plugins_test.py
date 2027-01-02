"""Behavioral tests for dependency injection, isolation and lifecycle."""
import unittest
import sys
import subprocess
from backend.plugins.runtime import ModelStore

from backend.plugins import AssemblyError, Plugin, PluginRegistry, PluginState
from unittest.mock import Mock, patch


class BackendPluginsTest(unittest.TestCase):
    def test_injection_and_reverse_cleanup(self):
        events = []
        class Service:
            def __init__(self, name): self.name = name
            def close(self): events.append(self.name)
        registry = PluginRegistry()
        registry.register(Plugin("consumer", ("consumer",),
            lambda dependency: {"consumer": Service(dependency.name + ".consumer")},
            requires={"dependency": "service"}))
        registry.register(Plugin("provider", ("service",), lambda: {"service": Service("provider")}))
        with registry.assemble() as app:
            self.assertEqual(app.capabilities["consumer"].name, "provider.consumer")
        self.assertEqual(events, ["provider.consumer", "provider"])

    def test_cycles_report_chain(self):
        registry = PluginRegistry()
        registry.register(Plugin("first", ("a",), lambda other: {"a": other}, requires={"other": "b"}))
        registry.register(Plugin("second", ("b",), lambda other: {"b": other}, requires={"other": "a"}))
        with self.assertRaisesRegex(AssemblyError, "first -> second -> first"):
            registry.assemble()

    def test_missing_and_failed_plugins_do_not_break_unrelated_capabilities(self):
        registry = PluginRegistry()
        registry.register(Plugin("missing", ("missing",), lambda dependency: {}, requires={"dependency": "absent"}))
        def fail(): raise RuntimeError("incompatible runtime")
        registry.register(Plugin("failed", ("failed",), fail))
        registry.register(Plugin("healthy", ("healthy",), lambda: {"healthy": 42}))
        app = registry.assemble()
        self.assertEqual(app.capabilities["healthy"], 42)
        self.assertEqual(app.states["missing"][0], PluginState.MISSING_DEPENDENCY)
        self.assertEqual(app.states["failed"][0], PluginState.FAILED)

    def test_optional_dependency_and_explicit_provider(self):
        registry = PluginRegistry()
        for name in ("one", "two"):
            registry.register(Plugin(name, ("service",), lambda name=name: {"service": name}))
        registry.register(Plugin("consumer", ("consumer",), lambda optional: {"consumer": optional}, optional={"optional": "absent"}))
        with self.assertRaisesRegex(AssemblyError, "Ambiguous"):
            registry.assemble()
        app = registry.assemble(bindings={"service": "two"})
        self.assertEqual(app.capabilities["service"], "two")
        self.assertIsNone(app.capabilities["consumer"])

    def test_duplicate_and_incompatible_api_are_rejected(self):
        registry = PluginRegistry()
        plugin = Plugin("one", ("one",), lambda: {"one": 1})
        registry.register(plugin)
        with self.assertRaisesRegex(AssemblyError, "Duplicate"):
            registry.register(plugin)
        with self.assertRaisesRegex(AssemblyError, "Unsupported"):
            registry.register(Plugin("two", ("two",), lambda: {}, api_version=2))

    def test_discovery_is_atomic_per_entry(self):
        registry = PluginRegistry()
        broken, partial, healthy = Mock(), Mock(), Mock()
        broken.name, partial.name, healthy.name = "a", "b", "c"
        broken.load.side_effect = ImportError("optional package")
        plugin = Plugin("ok", ("ok",), lambda: {"ok": 42})
        def fail(target):
            target.register(plugin)
            raise ValueError("invalid metadata")
        partial.load.return_value = fail
        healthy.load.return_value = lambda target: target.register(plugin)
        with patch("backend.plugins.registry.entry_points", return_value=[healthy, partial, broken]):
            registry.discover()
        self.assertEqual(set(registry.discovery_errors), {"a", "b"})
        self.assertEqual(registry.assemble().capabilities, {"ok": 42})

    def test_model_stores_are_per_application(self):
        a, b = ModelStore(), ModelStore()
        first = a.get_or_load("model", object)
        self.assertIs(a.get_or_load("model", object), first)
        self.assertIsNot(b.get_or_load("model", object), first)
        a.clear()
        self.assertIsNot(a.get_or_load("model", object), first)

    def test_discovery_does_not_import_inference_libraries(self):
        result = subprocess.run([sys.executable, "-c", "from backend.application import create_application; "
            "import sys; app = create_application(external=False); "
            "assert 'torch' not in sys.modules; assert 'diffusers' not in sys.modules; app.close()"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_runner_reports_failures_and_honors_pre_cancel(self):
        from backend.contracts.services import ExecutionContext
        from backend.plugins.runtime import SubprocessRunner
        runner = SubprocessRunner()
        context = ExecutionContext(progress=lambda line: None)
        with self.assertRaisesRegex(RuntimeError, "7.*diagnostic"):
            runner.run([sys.executable, "-c", "print('diagnostic'); raise SystemExit(7)"], context=context)
        context.cancelled.set()
        with self.assertRaises(InterruptedError):
            runner.run([sys.executable, "-c", "raise SystemExit(0)"], context=context)

    def test_external_entrypoint_registers_without_special_treatment(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        def register(registry):
            registry.register(Plugin("external", ("external",), lambda: {"external": 123}))
        entry = SimpleNamespace(name="external", load=lambda: register)
        registry = PluginRegistry()
        with patch("backend.plugins.registry.entry_points", return_value=[entry]):
            registry.discover()
        self.assertEqual(registry.assemble().capabilities["external"], 123)


    def test_cancel_when_descendant_holds_output_pipe(self):
        from backend.contracts.services import ExecutionContext
        from backend.plugins.runtime import SubprocessRunner
        import threading
        context = ExecutionContext(progress=lambda line: context.cancelled.set())
        command = "import subprocess,sys; subprocess.Popen([sys.executable,'-c','import time;time.sleep(3)']);print('ready')"
        timer = threading.Timer(1, context.cancelled.set)
        timer.start()
        try:
            with self.assertRaises(InterruptedError):
                SubprocessRunner().run([sys.executable, "-c", command], context=context)
        finally:
            timer.cancel()

    def test_sdk_wire_type_names_remain_compatible(self):
        from ssui.backend_adapter import public_type_module
        from ssui.base import Image
        from backend.contracts.media import Image as BackendImage
        self.assertIs(Image, BackendImage)
        self.assertEqual(public_type_module(Image.__module__), "ssui.base")
        self.assertEqual(public_type_module("backend.plugins.image.SD1"), "ssui_image.SD1")

    def test_sdk_class_accepts_backend_loader_instances(self):
        from ssui.backend_adapter import _sdk_class
        class Model:
            pass
        cached = Model()
        adapter = _sdk_class(Model, "example", {"load": staticmethod(lambda: cached)})
        self.assertIs(adapter.load(), cached)
        self.assertIsInstance(adapter.load(), adapter)
        self.assertNotIsInstance(object(), adapter)
        class Derived(adapter):
            pass
        self.assertNotIsInstance(cached, Derived)
