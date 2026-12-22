"""Portable single-script SSUI workflows. Reading a bundle never executes it."""

import argparse
import hashlib
import json
import platform
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode
from importlib import metadata
from pathlib import Path, PureWindowsPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

Text = Annotated[str, Field(min_length=1)]
Package = Annotated[str, Field(pattern=r"^[A-Za-z0-9]([A-Za-z0-9_.-]*[A-Za-z0-9])?$")]
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Environment(Record):
    ssui: Text
    python: Text
    system: Text
    machine: Text


class ModelFile(Record):
    path: Text
    version: Text
    sha256: Digest


class Execution(Record):
    callable: Text
    details: dict[str, JsonValue]


class Bundle(Execution):
    schema_version: Literal["ssui.workflow/1"]
    script: Text
    script_sha256: Digest
    parameters: dict[str, JsonValue]
    seed: int | None
    packages: dict[Package, Text]
    models: dict[Text, ModelFile]
    environment: Environment


def _environment():
    desktop = Path(__file__).resolve().parents[1] / "desktop" / "package.json"
    version = _read(desktop)["version"] if desktop.is_file() else metadata.version("ssui")
    return Environment(ssui=version, python=platform.python_version(), system=platform.system(),
                       machine=platform.machine())


def _seed(value):
    """Summarize integer seeds without evaluating executor function descriptors."""
    def walk(item):
        if isinstance(item, dict):
            for key, child in item.items():
                if key == "seed" and type(child) is int:
                    yield child
                elif key == "seed" and isinstance(child, dict):
                    params = child.get("params")
                    if isinstance(params, dict) and type(params.get("value")) is int:
                        yield params["value"]
                    yield from walk(child)
                elif key == "seed" and child is not None:
                    raise ValueError("seed must be an integer or a descriptor")
                else:
                    yield from walk(child)
        elif isinstance(item, list):
            for child in item:
                yield from walk(child)

    seeds = set(walk(value))
    return seeds.pop() if len(seeds) == 1 else None


def _model_digest(root, name):
    if root is None:
        raise ValueError("model root required")
    if ":" in name or "\\" in name or any(
        not part or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
        for part in name.split("/")
    ):
        raise ValueError("expected a relative model path with forward slashes")
    base = Path(root).resolve(strict=True)
    path = (base / name).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise ValueError("missing model or path outside model root")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def export_bundle(script: str, parameters: dict, *, packages=(), models=None, model_root=None,
                  callable="generate", details=None):
    """Pin explicitly declared Python distributions and model files on the source host."""
    if not isinstance(parameters, dict) or not isinstance(script, str):
        raise ValueError("expected a script string and a parameters object")
    files = {}
    if models is not None and not isinstance(models, dict):
        raise ValueError("expected a models object")
    for key, spec in (models or {}).items():
        if not isinstance(spec, dict) or set(spec) != {"path", "version"} or not isinstance(spec["path"], str):
            raise ValueError(f"{key}: expected path and version")
        files[key] = ModelFile(**spec, sha256=_model_digest(model_root, spec["path"]))
    return Bundle(
        schema_version="ssui.workflow/1", script=script,
        callable=callable, details={} if details is None else details,
        script_sha256=hashlib.sha256(script.encode()).hexdigest(),
        parameters=parameters, seed=_seed([parameters, details]),
        packages={name: metadata.version(name) for name in packages},
        models=files, environment=_environment(),
    ).model_dump(mode="json")


def check_bundle(bundle: dict, model_root=None):
    errors, warnings = [], []
    report = {"errors": errors, "warnings": warnings}
    try:
        data = Bundle.model_validate(bundle)
    except ValidationError as exc:
        errors.append(str(exc))
        return report
    if hashlib.sha256(data.script.encode()).hexdigest() != data.script_sha256:
        errors.append("script SHA256 mismatch")
    try:
        if _seed([data.parameters, data.details]) != data.seed:
            errors.append("seed mismatch")
    except ValueError as exc:
        errors.append(str(exc))
    current = _environment()
    for key, expected in data.environment.model_dump().items():
        actual = getattr(current, key)
        if expected != actual:
            major_minor = key == "python" and expected.split(".")[:2] != actual.split(".")[:2]
            (errors if major_minor or key == "ssui" else warnings).append(
                f"{key}: expected {expected}, found {actual}"
            )
    for name, expected in data.packages.items():
        try:
            actual = metadata.version(name)
        except metadata.PackageNotFoundError:
            errors.append(f"{name}: expected {expected}, missing")
            continue
        if actual != expected:
            errors.append(f"{name}: expected {expected}, found {actual}")
    for key, spec in data.models.items():
        try:
            if _model_digest(model_root, spec.path) != spec.sha256:
                errors.append(f"{key}@{spec.version}: SHA256 mismatch")
        except (OSError, ValueError, RuntimeError) as exc:
            errors.append(f"{key}@{spec.version}: {exc}")
    return report


def import_bundle(bundle: dict, model_root=None):
    """Return untrusted source and arguments only after successful dependency checks."""
    report = check_bundle(bundle, model_root)
    if report["errors"]:
        raise ValueError("\n".join(report["errors"]))
    return bundle["script"], bundle["parameters"]


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write(path, data):
    with path.open("x", encoding="utf-8", newline="") as stream:
        stream.write(data)


def _run(project, port):
    if not 1 <= port <= 65535:
        raise ValueError("invalid port")
    project = project.resolve(strict=True)
    for name in ("workflow.py", "parameters.json", "execution.json", "ssproject.yaml"):
        path = project / name
        if not path.is_file() or path.resolve().parent != project:
            raise ValueError(f"missing or external project file: {name}")
    execution = Execution.model_validate(_read(project / "execution.json"))
    params = _read(project / "parameters.json")
    if not isinstance(params, dict):
        raise ValueError("expected a parameters object")
    query = urlencode({"script_path": str(project / "workflow.py"), "callable": execution.callable})
    body = json.dumps({"params": params, "details": execution.details}, allow_nan=False)
    # A direct socket avoids environment proxies and does not follow redirects.
    client = HTTPConnection("127.0.0.1", port, timeout=3600)
    try:
        client.request("POST", "/api/execute?" + query, body, {"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError(f"execution failed: HTTP {response.status}")
        result = json.loads(response.read())
        if isinstance(result, dict) and (result.get("error") is not None or result.get("success") is False):
            raise ValueError(f"execution failed: {result.get('error', result)}")
        return result
    finally:
        client.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export")
    export.add_argument("script", type=Path)
    export.add_argument("--parameters", type=Path)
    export.add_argument("--callable", default="generate")
    export.add_argument("--details", type=Path)
    export.add_argument("--package", action="append", default=[])
    export.add_argument("--models", type=Path)
    load = commands.add_parser("import", allow_abbrev=False)
    run = commands.add_parser("run", allow_abbrev=False)
    run.add_argument("project", type=Path)
    run.add_argument("--port", type=int, default=7422)
    for command in (export, load, commands.add_parser("check")):
        command.add_argument("bundle", type=Path)
        command.add_argument("--model-root", type=Path)
    load.add_argument("destination", type=Path)
    for command in (load, run):
        command.add_argument("--trust-script", action="store_true", required=True,
                             help="I reviewed this code. Running it may access local files and the network.")
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            print(json.dumps(_run(args.project, args.port), allow_nan=False))
            return 0
        if args.command == "export":
            data = export_bundle(
                args.script.read_bytes().decode("utf-8-sig"),
                _read(args.parameters) if args.parameters else {},
                packages=args.package, models=_read(args.models) if args.models else None,
                model_root=args.model_root,
                callable=args.callable, details=_read(args.details) if args.details else {},
            )
            _write(args.bundle, json.dumps(data, indent=2, allow_nan=False))
            return 0
        data = _read(args.bundle)
        report = check_bundle(data, args.model_root)
        print(json.dumps(report, indent=2))
        if report["errors"]:
            return 1
        if args.command == "import":
            args.destination.mkdir()
            _write(args.destination / "workflow.py", data["script"])
            _write(args.destination / "parameters.json", json.dumps(data["parameters"], indent=2))
            execution = {key: data[key] for key in ("callable", "details")}
            _write(args.destination / "execution.json", json.dumps(execution, indent=2))
            version = json.dumps(data["environment"]["ssui"])
            _write(args.destination / "ssproject.yaml", f"ssui_version: {version}\ndependencies: []\n")
        return 0
    except (ValueError, OSError, HTTPException, metadata.PackageNotFoundError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
