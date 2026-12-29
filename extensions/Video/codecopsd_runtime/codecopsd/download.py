"""On-Policy Codec Distillation for Efficient All-in-One Video Generation (CodecOPSD).

Authors: Boyang Wang, Kevin Blackburn-Matzen, Oindrila Saha, Matheus Gadelha, Zezhou Cheng

Copyright (c) 2026 The CodecOPSD Authors. All rights reserved.

Everything the demo and the command line read, downloaded on first use into `models/` (the released models and the
CodecOPSD LoRAs from the Hugging Face Hub at pinned revisions), `assets/examples/refs/` (the media of the bundled
examples) and, for the demo, `assets/examples/cache/` (its stored example results); the last two come as one zip
archive per LoRA repository on the Hub (`EXAMPLE_ARCHIVES`).

    python -m codecopsd.download                       # both models + the example media
    python -m codecopsd.download --results             # + the demo's stored example results
    python -m codecopsd.download minimax_h3_image      # one model
    python -m codecopsd.download --dry-run             # what would be downloaded, and its size
    python -m codecopsd.download minimax_h3_ref2va_extreme   # the extreme path (12 to 48 GB GPUs, inference/extreme/)

Older layouts keep working: a model folder at the repository root (`MiniMax-H3-Ref2VA/`) or a LoRA in `weights/` is
used when `models/` has none. MiniMax-H3 and MiniMax-H3-Image ship the same text encoder (63 GB): it is downloaded once
and linked into the second folder when the Hub files are identical.

The text encoder (VLM) is downloaded already converted to FP8 (`ensure_vlm_fp8`, 29.6 GB), and the bf16 one of the
releases only when that fails or a run reads the bf16 VLM (the teacher of `--mode baseline`, `--bf16-vlm` here).
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = ROOT / "models"
EXAMPLES = ROOT / "assets" / "examples"
# The example media (assets/examples/refs/) and the demo's stored example results (assets/examples/cache/) stay out of
# git. They come as one zip archive per LoRA repository on the Hugging Face Hub (`LORA_REPOS`), its paths as in this
# repository (assets/examples/...), downloaded once per install (the demo unpacks it before it starts). New data = a new
# archive name here (`python scripts/pack_examples.py` writes them at the repository root; upload them to assets/ of
# the repository), which every install downloads again.
EXAMPLE_ARCHIVES = {"minimax_h3_ref2va": "CodecOPSD_examples_video_20261127b.zip",  # the video page and its extreme page
                    "minimax_h3_ref2va_extreme": "CodecOPSD_examples_video_20261127b.zip",
                    "minimax_h3_image": "CodecOPSD_examples_image_20261129.zip"}
# The extreme path (12 to 48 GB GPUs; `python app.py ref2va_extreme`, inference/extreme/): its key, and the key it had
# before, still accepted (`ALIASES`)
EXTREME = "minimax_h3_ref2va_extreme"
ALIASES = {"h3_flash_ref2va": EXTREME}

_META = ["processor/*", "tokenizer/*", "scheduler/*", "model_index.json", "modular_model_index.json"]
# folder under models/: (Hub repo, pinned revision, files). MiniMax-H3-Ref2VA/ is MiniMaxAI/MiniMax-H3 with only its
# Ref2VA transformer (transformer_ref/), its VAE, its text encoder and its audio VAE and audio scheduler (0.6 GB, read
# only by a request with audio on).
REPOS = {
    "MiniMax-H3-Ref2VA": ("MiniMaxAI/MiniMax-H3", "42ed227ee7df40d41602854ae760620d6eb651fe",
                          ["transformer_ref/*", "vae/*", "text_encoder/*", "audio_vae/*", "audio_scheduler/*"]
                          + _META),
    "Pika-H3-Flex": ("Pika-Labs/Pika-H3-Flex", "0ddf55ad7067ca1e76812253bd7b4600df87f759", ["ref2va/adapter.safetensors"]),
    "MiniMax-H3-Image": ("MiniMaxAI/MiniMax-H3-Image", "492fd8c4eca666f1085f57e30738c1e0d86b3439",
                         ["transformer_diffusers/*", "vae_diffusers/*", "text_encoder/*"] + _META),
    # The extreme path's transformers (inference/extreme/dits.py).
    # HyperFlow H3 Flash (`--dit flash`):
    "hyperflow-h3-flash": ("VideoRebirthAI/hyperflow-h3-flash", "6834923e1a9ca4d15a2349a622b6677bea1404cb",
                           ["ref2va_int8_convrot/*", "LICENSE", "NOTICE"]),
    # the full Ref2VA transformer as Comfy-Org's pruned INT8 ConvRot file (`--dit pih3`, the default, and `--dit pika`):
    "MiniMax-H3-Comfy-Org": ("Comfy-Org/MiniMax-H3", "54472221d27c695fca9621b0c3ed52f06c4af707",
                             ["diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors"]),
    # pi-H3's plain 4-step adapter (`--dit pih3`) and the pruned FL2VA model it was trained on, of which only 58 AdaLN
    # and output tensors (80 MB) are read with HTTP range requests (`TENSORS`)
    "pi-H3": ("Lakonik/pi-H3", "4a864589b0fac3d14768f932c930c4dcf1a17b56",
              ["pi_h3_4step_adapter/diffusion_pytorch_model.safetensors"]),
    "MiniMax-H3-Pruned": ("multimodalart/MiniMax-H3-Pruned", "1a0ef5e65b639e84af81d883817968532180e9c7",
                          ["transformer/diffusion_pytorch_model.safetensors.index.json"]),
    # The FP8 text encoder (VLM), already converted: a third-party ModelOpt copy of the MiniMax-H3 VLM (the same VLM as
    # MiniMax-H3-Image's), only its text encoder folder. Its FP8 tensors equal our own conversion byte for byte
    # (codecopsd.models.fp8_linear).
    "MiniMax-H3-ModelOpt-Mixed9-Dynamic-FP8": ("feizhai123/MiniMax-H3-ModelOpt-Mixed9-Dynamic-FP8",
                                               "98f87ad983dbcd6a956b6623308626b2245b5098",
                                               ["Ref2VA/text_encoder/*", "LICENSE", "NOTICE"]),
}
REF2VA_V1 = "codecopsd_minimax_h3_ref2va.safetensors"
REF2VA_V15 = "codecopsd_minimax_h3_ref2va_v1.5.safetensors"

# model: (folders it reads, its CodecOPSD LoRA file). The extreme path with its default transformer (`--dit pih3`):
# Comfy-Org's INT8 file and pi-H3 in place of the released Ref2VA transformer, with the same LoRA, text encoder and VAE
# (its other transformers: inference/extreme/dits.py `ensure`).
NEEDS = {
    "minimax_h3_ref2va": (["MiniMax-H3-Ref2VA", "Pika-H3-Flex"], REF2VA_V15),
    EXTREME: (["MiniMax-H3-Ref2VA", "MiniMax-H3-Comfy-Org", "pi-H3"], REF2VA_V15),
    "minimax_h3_image": (["MiniMax-H3-Image"], "codecopsd_minimax_h3_image.safetensors"),
}
# model: {folder: patterns of REPOS it does not read} (the extreme path: the 62 GB released Ref2VA transformer)
SKIP = {EXTREME: {"MiniMax-H3-Ref2VA": ["transformer_ref/*"]}}
# model: the model whose example folders and media it reuses (the extreme page runs the video examples at 480p)
EXAMPLES_OF = {EXTREME: "minimax_h3_ref2va"}
# folder: (the REPOS folder some of its tensors come from, the file under models/<folder>/ they are saved to, their
# names), read with HTTP range requests (`ensure_tensors`): pi-H3's adapter is a difference to the pruned FL2VA model,
# whose 50 block AdaLN projections, time table and output layers it needs (80 MB of its 37 GB).
TENSORS = {"pi-H3": ("MiniMax-H3-Pruned", "pruned_fl2va_tensors.safetensors",
                     [f"transformer_blocks.{i}.adaln_proj.linear.weight" for i in range(50)]
                     + ["time_embedder.table", "norm_out.linear.weight", "norm_out.folded_bias", "norm_out.norm.weight",
                        "proj_out.weight", "proj_out.bias", "audio_proj_out.weight", "audio_proj_out.bias"])}
# The CodecOPSD LoRAs: their file under models/ -> (Hugging Face repository, pinned revision). Each repository also
# holds the example archive of its model under assets/.
LORA_REPOS = {
    REF2VA_V15: ("HikariDawn/CodecOPSD-H3-Ref2VA", "c2b05dab44d17fa61c2d47e20b8b4490aec1a329"),
    REF2VA_V1: ("HikariDawn/CodecOPSD-H3-Ref2VA", "d93fbaa59fc918a99f6a714a50d65ec1555a08ec"),
    "codecopsd_minimax_h3_image.safetensors": ("HikariDawn/CodecOPSD-H3-Image", "4cb7e0fbc5532ba209a0a5826b297955f8e78136"),
}

# The text encoder (VLM) of every model: why it comes already converted to FP8. Converting the bf16 release at load
# reads all 66 GB of it into CPU memory first (and, under strict overcommit, needs that much commit headroom), more
# than many machines with a 12-32 GB GPU have. So the FP8 VLM is downloaded pre-quantized and read as file views.
# Sources, in this order (`vlm_fp8_source`): the downloaded ModelOpt copy (VLM_FP8, its text encoder folder
# VLM_FP8_SUBFOLDER), then an FP8 VLM saved once by `python -m inference.vlm_fp8` (SAVED_VLM_FP8), then the bf16
# release converted at load (the fallback when the download fails).
VLM_FP8 = "MiniMax-H3-ModelOpt-Mixed9-Dynamic-FP8"
VLM_FP8_SUBFOLDER = "Ref2VA/text_encoder"
SAVED_VLM_FP8 = "MiniMax-H3-VLM-FP8"


def model_dir(folder):
    """models/<folder>, or <folder> at the repository root when only that exists (older layout). Pika H3 Flex and
    HyperFlow H3 Flash sit next to the MiniMax-H3 folder in use (the pipeline looks for them there)."""
    if folder in ("Pika-H3-Flex", "hyperflow-h3-flash"):
        return model_dir("MiniMax-H3-Ref2VA").parent / folder
    new, old = MODELS_DIR / folder, ROOT / folder
    return old if not new.exists() and old.is_dir() else new


def lora_path(name, *, filename=None):
    """models/<LoRA file>, or weights/<LoRA file> when only that exists (older layout)."""
    file = filename or NEEDS[name][1]
    new, old = MODELS_DIR / file, ROOT / "weights" / file
    return old if not new.exists() and old.is_file() else new


def _hub_files(repo, revision, patterns):
    """{path: (size, sha256)} of the Hub files a download fetches."""
    from fnmatch import fnmatch
    from huggingface_hub import HfApi

    files = {}
    for f in HfApi().list_repo_tree(repo, revision=revision, recursive=True, expand=True):
        if getattr(f, "size", None) is not None and any(fnmatch(f.path, p) for p in patterns):
            files[f.path] = (f.size, f.lfs.sha256 if getattr(f, "lfs", None) else None)
    return files


PLANNED = set()  # --dry-run: the folders this run would download


def _shared_text_encoder(folder):
    """The other MiniMax folder whose downloaded text encoder is byte-identical on the Hub to the one `folder` needs."""
    other = {"MiniMax-H3-Ref2VA": "MiniMax-H3-Image", "MiniMax-H3-Image": "MiniMax-H3-Ref2VA"}.get(folder)
    if other is None or not ((model_dir(other) / "text_encoder").is_dir() or other in PLANNED):
        return None
    mine = {p: v for p, v in _hub_files(*REPOS[folder][:2], ["text_encoder/*"]).items()}
    theirs = {p: v for p, v in _hub_files(*REPOS[other][:2], ["text_encoder/*"]).items()}
    return model_dir(other) / "text_encoder" if mine and mine == theirs else None


def _downloaded(path):
    """True when the folder `path` holds a finished download: a file besides huggingface_hub's `.cache/` folder, and no
    `.incomplete` part left there by an interrupted download (`snapshot_download` resumes it). A folder holding only
    `.cache/`, or a part, is downloaded again; a finished one is left as it is, without a request to the Hub."""
    if any((path / ".cache" / "huggingface" / "download").glob("**/*.incomplete")):
        return False
    return any(p.name != ".cache" for p in path.iterdir())


def ensure_folder(folder, dry_run=False, skip=()):
    """Download `folder` (a key of REPOS) into models/ unless it is already there, without the patterns in `skip`;
    a folder that lacks a subfolder a pattern names gets those files. Returns its path."""
    path = model_dir(folder)
    repo, revision, patterns = REPOS[folder]
    patterns = [p for p in patterns if p not in skip]
    if path.is_dir() and _downloaded(path):
        patterns = [p for p in patterns if p.endswith("/*") and p.count("/") == 1 and not (path / p[:-2]).is_dir()]
        if not patterns:
            return path
    shared = _shared_text_encoder(folder) if "text_encoder/*" in patterns else None  # not when the FP8 VLM is used
    if shared is not None:
        patterns = [p for p in patterns if not p.startswith("text_encoder")]
    size = sum(s for s, _ in _hub_files(repo, revision, patterns).values())
    note = f" (+ the text encoder linked from {shared.parent.name}/)" if shared is not None else ""
    print(f"[download] {repo} -> {path.relative_to(ROOT)}/: {size / 1e9:.1f} GB{note}", flush=True)
    if dry_run:
        PLANNED.add(folder)
        return path
    from huggingface_hub import snapshot_download

    snapshot_download(repo, revision=revision, local_dir=path, allow_patterns=patterns, max_workers=16)
    for part in (path / ".cache" / "huggingface" / "download").glob("**/*.incomplete"):
        part.unlink(missing_ok=True)  # left by a killed download: every file is complete now (`_downloaded`)
    if shared is not None and not os.path.lexists(path / "text_encoder"):
        os.symlink(os.path.relpath(shared, path), path / "text_encoder")
    return path


def _range(url, start, end):
    """Bytes [start, end) of `url` (an HTTP range request; HTTPS checked with certifi's certificates when present)."""
    import ssl
    import urllib.request

    from huggingface_hub.utils import build_hf_headers

    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = None
    headers = {**build_hf_headers(token=False), "Range": f"bytes={start}-{end - 1}"}  # a public repo: no token sent
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), context=context, timeout=300) as r:
        data = r.read()
    if len(data) != end - start:
        raise OSError(f"{url}: asked bytes {start}-{end - 1}, got {len(data)}")
    return data


def ensure_tensors(folder, dry_run=False):
    """models/<folder>/<file> of `TENSORS[folder]`: the named tensors of another Hub repo's sharded safetensors model
    (pinned revision), read from its shards with HTTP range requests, one tensor at a time, so only those bytes are
    downloaded. Written once. Returns the file's path."""
    import json

    source, file, keys = TENSORS[folder]
    path = model_dir(folder) / file
    if path.is_file():
        return path
    repo, revision, (index,) = REPOS[source]
    print(f"[download] {len(keys)} tensors of {repo} -> {path.relative_to(ROOT)}", flush=True)
    if dry_run:
        return path
    import torch
    from huggingface_hub import hf_hub_download, hf_hub_url
    from safetensors.torch import save_file

    weight_map = json.loads(Path(hf_hub_download(repo, index, revision=revision)).read_text())["weight_map"]
    prefix = index.rsplit("/", 1)[0]
    dtypes = {"BF16": torch.bfloat16, "F16": torch.float16, "F32": torch.float32}
    by_shard = {}
    for key in keys:
        by_shard.setdefault(weight_map[key], []).append(key)
    tensors = {}
    for shard, names in sorted(by_shard.items()):
        url = hf_hub_url(repo, f"{prefix}/{shard}", revision=revision)
        size = int.from_bytes(_range(url, 0, 8), "little")
        header = json.loads(_range(url, 8, 8 + size))
        for key in names:
            info = header[key]
            start, end = info["data_offsets"]
            data = bytearray(_range(url, 8 + size + start, 8 + size + end))
            tensors[key] = torch.frombuffer(data, dtype=dtypes[info["dtype"]]).reshape(info["shape"]).clone()
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    save_file(tensors, str(part), metadata={"repo": repo, "revision": revision})
    part.replace(path)
    return path


def vlm_fp8_dir():
    """models/MiniMax-H3-ModelOpt-Mixed9-Dynamic-FP8/Ref2VA/text_encoder: the downloaded FP8 VLM."""
    return model_dir(VLM_FP8) / VLM_FP8_SUBFOLDER


def _complete(folder):
    """Whether a text encoder folder holds its config, its index and every shard the index names."""
    import json

    folder = Path(folder)
    try:
        shards = set(json.loads((folder / "model.safetensors.index.json").read_text())["weight_map"].values())
    except (OSError, ValueError, KeyError):
        return False
    return (folder / "config.json").is_file() and all((folder / s).is_file() for s in shards)


_VLM_FP8_TRIED = {}  # one download attempt per process (the command line and the demo both ask)


def ensure_vlm_fp8(dry_run=False):
    """Download the FP8 VLM (`VLM_FP8`: its text encoder folder, 29.6 GB) into models/ unless it is complete there.
    Returns its folder, or None (with a note) when it cannot be downloaded: the caller falls back to a saved FP8 VLM
    or to the bf16 release (`vlm_fp8_source`)."""
    path = vlm_fp8_dir()
    if _complete(path):
        return path
    if "result" in _VLM_FP8_TRIED:
        return _VLM_FP8_TRIED["result"]
    repo, revision, patterns = REPOS[VLM_FP8]
    result = None
    try:
        size = sum(s for s, _ in _hub_files(repo, revision, patterns).values())
        print(f"[download] FP8 VLM {repo}/{VLM_FP8_SUBFOLDER} -> {model_dir(VLM_FP8).relative_to(ROOT)}/: "
              f"{size / 1e9:.1f} GB", flush=True)
        if dry_run:
            return path
        from huggingface_hub import snapshot_download

        snapshot_download(repo, revision=revision, local_dir=model_dir(VLM_FP8), allow_patterns=patterns,
                          max_workers=16)
        result = path if _complete(path) else None
        if result is None:
            print(f"[download] FP8 VLM: {path} is incomplete after the download", flush=True)
    except Exception as e:  # no network, the Hub down, a full disk: run with the fallbacks
        print(f"[download] FP8 VLM failed ({e!r}); falling back to a saved FP8 VLM or the bf16 release", flush=True)
    _VLM_FP8_TRIED["result"] = result
    return result


def vlm_fp8_source():
    """The FP8 VLM on disk, in the order of preference: ("downloaded", folder) for the ModelOpt copy, ("saved",
    folder) for one saved by `python -m inference.vlm_fp8`, or (None, None): the bf16 release is converted at load."""
    from .models.fp8_linear import fp8_folder_format

    if _complete(vlm_fp8_dir()) and fp8_folder_format(vlm_fp8_dir()) == "modelopt":
        return "downloaded", vlm_fp8_dir()
    saved = model_dir(SAVED_VLM_FP8)
    if _complete(saved) and fp8_folder_format(saved) == "saved":
        return "saved", saved
    return None, None


_FROM_HUB = set()  # Hub repos a LoRA was loaded from by repo id in this process (`lora_from_hub`)


def lora_from_hub(repo, weight_name):
    """The local path of `weight_name` in the Hub repo `repo` (a LoRA loaded by repo id): `hf_hub_download` the first
    time in this process, the cached file without any request after that."""
    from huggingface_hub import hf_hub_download

    if weight_name is None and repo == LORA_REPOS[REF2VA_V15][0]:
        weight_name = REF2VA_V15
    if repo in _FROM_HUB:
        try:
            return hf_hub_download(repo, weight_name, local_files_only=True)
        except Exception:  # not cached: downloaded below
            pass
    path = hf_hub_download(repo, weight_name)
    _FROM_HUB.add(repo)
    return path


def ensure_lora(name, dry_run=False):
    """The CodecOPSD LoRA of `name`: its path in models/, downloaded from its Hugging Face repository (`LORA_REPOS`) when
    it is not there, or None (with a note) when it cannot be had."""
    path = lora_path(name)
    if path.is_file():
        return path
    repo, revision = LORA_REPOS[path.name]
    print(f"[download] CodecOPSD LoRA {repo} -> {path.relative_to(ROOT)}", flush=True)
    if dry_run:
        return path
    try:
        from huggingface_hub import hf_hub_download

        path = Path(hf_hub_download(repo, path.name, revision=revision, local_dir=MODELS_DIR))
    except Exception as e:  # no network, no access: the teacher still runs
        print(f"[download] CodecOPSD LoRA {path.name}: failed ({e!r}); without it, only the teacher runs", flush=True)
        return None
    return path


def example_files(names=None):
    """The media files the bundled examples of `names` (keys of NEEDS; None = every model) refer to."""
    import json

    files = []
    for name in names or NEEDS:
        for spec in sorted((EXAMPLES / EXAMPLES_OF.get(name, name)).glob("*/example.json")):
            files += [Path(a).name for a in json.loads(spec.read_text())["args"] if str(a).startswith("../../refs/")]
    listed = [n.strip() for n in (EXAMPLES / "references.txt").read_text().splitlines() if n.strip()]
    return [n for n in dict.fromkeys(files) if n in listed]


def archive_of(name):
    """(Hub repository, pinned revision, path in it) of the example archive of model `name`."""
    repo, revision = LORA_REPOS[NEEDS[name][1]]
    return repo, revision, f"assets/{EXAMPLE_ARCHIVES[name]}"


def fetch_archive(name, results):
    """Download the example archive of model `name` and unpack its example media into assets/examples/refs/ and, with
    `results`, its stored results of `name` into assets/examples/cache/<name>/ (marked with the archive's name in
    cache/<name>/.release). Returns True when it is in place; a failure is reported and the caller goes on without
    it. The archive stays in the Hugging Face cache, so another model of the same archive does not download it again."""
    import zipfile

    repo, revision, file = archive_of(name)
    wanted = ("assets/examples/refs/",) + ((f"assets/examples/cache/{name}/",) if results else ())
    try:
        from huggingface_hub import hf_hub_download

        print(f"[download] {repo}/{file} -> {EXAMPLES.relative_to(ROOT)}/", flush=True)
        archive = hf_hub_download(repo, file, revision=revision)
        root = ROOT.resolve()
        with zipfile.ZipFile(archive) as z:
            members = [m for m in z.infolist() if m.filename.startswith(wanted) and not m.is_dir()]
            for m in members:  # only files under refs/ or this model's cache folder, inside the repository
                if not (ROOT / m.filename).resolve().is_relative_to(root):
                    raise zipfile.BadZipFile(f"unexpected member {m.filename!r}")
            for m in members:
                if m.filename.startswith("assets/examples/refs/") and (ROOT / m.filename).exists():
                    continue  # media already here (from another archive, or placed by hand)
                z.extract(m, ROOT)
        if results:
            (EXAMPLES / "cache" / name).mkdir(parents=True, exist_ok=True)
            (EXAMPLES / "cache" / name / ".release").write_text(EXAMPLE_ARCHIVES[name] + "\n")
        return True
    except Exception as e:  # no network, no access, a broken archive
        print(f"[download] {file}: {e!r}", flush=True)
        return False


def results_wanted(name):
    """Whether the demo's stored results of `name` should be downloaded: none there yet, or those of an older archive
    (cache/<name>/.release names it). Results computed here (no .release file) are kept."""
    folder = EXAMPLES / "cache" / name
    tag = folder / ".release"
    if tag.is_file():
        return tag.read_text().strip() != EXAMPLE_ARCHIVES[name]
    return not any(folder.glob("*/meta.json"))


def ensure_examples(names=None, results=False, dry_run=False):
    """The media of the bundled examples of `names` (None = every model) into assets/examples/refs/ and, with
    `results`, the demo's stored example results into assets/examples/cache/, from the example archives on the Hub
    (`fetch_archive`). What cannot be downloaded is reported and skipped (the examples without media then fail alone)."""
    out = EXAMPLES / "refs"
    for name in names or NEEDS:
        needed = example_files([name])
        missing = [n for n in needed if not (out / n).exists()]
        wants = results and results_wanted(name)
        if missing:
            print(f"[download] example media of {name}: {len(missing)} of {len(needed)} files missing", flush=True)
        if wants:
            print(f"[download] stored example results of {name}", flush=True)
        if (missing or wants) and not dry_run and fetch_archive(name, wants):
            still = [n for n in needed if not (out / n).exists()]
            if still:
                print(f"[download] {len(still)} example files are not in the archive; their examples will not run",
                      flush=True)
    return out


def ensure(names, examples=True, dry_run=False, results=False, bf16_vlm=False, *, lora=True):
    """Everything `names` (keys of NEEDS) read: the FP8 VLM first (`ensure_vlm_fp8`), model folders, LoRAs, the
    example media and, with `results`, the demo's stored example results. The bf16 text encoder of the releases
    (text_encoder/, 66 GB) is downloaded only with `bf16_vlm` (a run that reads the bf16 VLM) or when no FP8 VLM can
    be had (`vlm_fp8_source`): then it is converted at load, as before."""
    fp8 = ensure_vlm_fp8(dry_run) is not None or vlm_fp8_source()[0] is not None
    for name in names:
        for folder in NEEDS[name][0]:
            skip = list(SKIP.get(name, {}).get(folder, ()))
            if fp8 and not bf16_vlm and "text_encoder/*" in REPOS[folder][2]:
                skip.append("text_encoder/*")
            ensure_folder(folder, dry_run, skip)
            if folder in TENSORS:  # tensors of another repo this folder's weights need (pi-H3's base)
                ensure_tensors(folder, dry_run)
        if lora:
            ensure_lora(name, dry_run)
    if examples:
        ensure_examples(names, results, dry_run)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("models", nargs="*", help=f"any of {', '.join(NEEDS)} (default: every model; the extreme path's "
                   "other transformers download on first use: inference/extreme/dits.py)")
    p.add_argument("--no-examples", action="store_true", help="skip the media of the bundled examples")
    p.add_argument("--results", action="store_true", help="also the demo's stored example results")
    p.add_argument("--dry-run", action="store_true", help="print what would be downloaded and its size")
    p.add_argument("--bf16-vlm", action="store_true", help="also the bf16 text encoder of the releases (66 GB), which "
                   "the teacher of --mode baseline reads; default: the FP8 VLM only, the bf16 one when that fails")
    args = p.parse_args()
    args.models = [ALIASES.get(m, m) for m in args.models]
    unknown = [m for m in args.models if m not in NEEDS]
    if unknown:
        p.error(f"unknown model {unknown[0]!r}: one of {', '.join(NEEDS)}")
    ensure(args.models or list(NEEDS), not args.no_examples, args.dry_run, args.results, args.bf16_vlm)


if __name__ == "__main__":
    sys.exit(main())
