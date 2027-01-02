"""Composition root: the sole place that selects concrete backend providers."""
from backend.plugins import PluginRegistry, PluginState
from backend.plugins.runtime import ModuleCapability, ModelStore, SubprocessRunner, TorchDevices


# Entries are import paths, never eagerly imported inference implementations.
MODULES = {}
RUNTIME_IMPORTS = {}


def create_application(*, services=None, bindings=None, external=True):
    registry = PluginRegistry()
    if external:
        registry.discover()
    defaults = {"devices": TorchDevices(), "models": ModelStore(), "processes": SubprocessRunner()}
    defaults.update(services or {})
    app = registry.assemble(defaults, bindings)
    for name, error in registry.discovery_errors.items():
        app.states[f"entry:{name}"] = (PluginState.FAILED, error)
    for key, capability in app.capabilities.items():
        if isinstance(capability, ModuleCapability):
            capability.required_modules = RUNTIME_IMPORTS.get(key, ())
    # Services are owned by this executor's application, not module singletons.
    if "models" not in (services or {}):
        app._resources.insert(0, defaults["models"])
    return app
