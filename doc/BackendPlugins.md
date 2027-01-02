# Backend plugins and dependency injection

[中文](BackendPlugins.zh.md)

The catalog in `backend/application.py` lists the migrated image, video, voice, LLM, mesh and motion providers. Other nodes continue to run through the extension API. The application builds services first and imports a model implementation on demand. The example requires a local SD1 checkpoint.

```python
from backend.application import create_application

with create_application(external=False) as app:
    print(app.states["image.SD1"])
    loader = app.capabilities["image.SD1"]
    model = loader.call("SD1Model.load", "models/sd1.safetensors")
```

## Workflow compatibility

Keep SDK imports, parameter controls and workflow signatures under `extensions/*/ssui_*`. Put inference in `backend/plugins/<family>` and share values through `backend/contracts`. A provider that needs another provider receives an injected operation. Qwen pixel generation uses the image finisher, and motion rendering uses a BVH exporter.

Each executor owns an application. The loader scopes workflow execution and parameter conversion to that application. Standalone SDK imports use a fallback application. Model factories may return cached backend instances. The SDK recognizes these instances without copying weights. Script metadata retains public SDK module names.

## Registering a provider

Use the Python entry point group `ssui.backend_plugins` to expose a registration function from a trusted installed package. These functions run in the host process. The extension manifest trust rules still apply to workflow projects and extension packages.

```python
from backend.plugins import Plugin

def register(registry):
    registry.register(Plugin(
        "example.device", ("example.device",),
        lambda devices: {"example.device": devices.select()},
        requires={"devices": "devices"},
    ))
```

An entry that raises while loading or registering loses its partial registrations. Inspect `app.states["entry:<name>"]` for the reason. Provide `bindings={capability: provider_id}` for ambiguous capabilities. Use `services` to inject a caller-owned dependency. Close the application to release its own resources.

## Verification

```sh
yarn test --test backend_plugins_test
yarn test --test ss_executor_test
yarn test:dependency-config
node dependencies/venv.cjs python -m backend.plugins
node dependencies/venv.cjs python -m backend.plugins --check-imports
```

The default report inspects assembly. The import check also loads implementations and can report optional packages as missing. It does not generate output with model weights. Extension vendor trees and isolated runner scripts retain their current locations. Dependency generation uses the UTF-8 JavaScript tooling and the platform profiles in `dependencies/dependencies.yaml`.
