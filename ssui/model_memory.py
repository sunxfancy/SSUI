from backend.model_memory import (ModelMemoryOptions, offload_component, configure_diffsynth_manager, run_pipeline)

def model_memory(config, *, cpu_offload_default=False, allow_fp8=False):
    """Expose loader options as ordinary workflow controls, including prepare."""
    from ssui.controller import Select, Switch
    for name, controller, default in (
        ("quantization", Select(*(("none", "fp8", "int8") if allow_fp8 else ("none", "int8"))), "none"),
        ("cpu_offload", Switch(), cpu_offload_default),
    ):
        if name not in config:
            config.register(name, {
                "controller": controller.__class__.__name__,
                "args": controller,
                "default": default,
            })
    if config.is_prepare():
        return {"quantization": "none", "cpu_offload": cpu_offload_default}
    options = ModelMemoryOptions(config["quantization"], config["cpu_offload"], allow_fp8=allow_fp8)
    return {"quantization": options.quantization, "cpu_offload": options.cpu_offload}
