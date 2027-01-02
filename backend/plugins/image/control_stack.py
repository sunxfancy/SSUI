"""Adapt workflow inputs while preserving single-control API calls."""


def control_fields(control):
    if isinstance(control, list):
        return [item.to_api_field() for item in control]
    return control.to_api_field() if control is not None else None


def control_vaes(control):
    if isinstance(control, list):
        return [item.vae for item in control]
    return control.vae if control is not None else None
