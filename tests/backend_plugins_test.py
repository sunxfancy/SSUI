"""Behavioral tests for dependency injection, isolation and lifecycle."""
import unittest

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
