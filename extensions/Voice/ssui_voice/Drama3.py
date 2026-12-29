"""Fish Audio Drama 3 via the standalone llama.cpp TTS runtime."""
import os as _os
import re as _re
from pathlib import Path as _Path
import shutil as _shutil
import subprocess as _subprocess
import tempfile as _tempfile
from collections.abc import Iterable as _Iterable
from typing import Union as _Union

from ssui import Random, Select, Switch, Slider, SSUIConfig, Voice
from ssui.annotation import param


_LOCAL_VARIANTS = ("Q3_EXPERT", "Q3_COMPACT")
_VARIANTS = ("Q4_K_M", "Q8_0", "BF16", *_LOCAL_VARIANTS)


def _weights(variant, *, speech_pack=False):
    if variant not in _VARIANTS:
        raise ValueError(f"Unsupported Drama 3 variant: {variant}")
    directory = _os.getenv("SSUI_DRAMA3_DIR")
    if (speech_pack or variant in _LOCAL_VARIANTS) and not directory:
        directory = _Path(__file__).resolve().parents[3] / "models" / "drama3"
    if not directory:
        return ["-hf", f"ggml-org/drama-3-GGUF:{variant}"]
    root = _Path(directory).expanduser().resolve()
    model = root / f"drama-3-{variant}.gguf"
    if variant == "Q3_EXPERT" and _os.getenv("SSUI_DRAMA3_Q3_FILE"):
        model = _Path(_os.environ["SSUI_DRAMA3_Q3_FILE"]).expanduser().resolve()
    projector = root / "mmproj-drama-3-BF16.gguf"
    for path in (model, projector):
        if not path.is_file():
            raise FileNotFoundError(f"Missing Drama 3 weight: {path}")
    return ["-m", str(model), "--mmproj", str(projector)]


def _incremental(chunks, transcript):
    """Accept arbitrary text fragments, including split speaker tags."""
    speaker = "<|speaker:0|>"
    pending = ""
    boundary = _re.compile(r"<\|speaker:\d+\|>|[。！？!?\n]+|[.](?=\s)")
    for chunk in chunks:
        if not isinstance(chunk, str):
            raise TypeError("Drama 3 text chunks must be strings")
        transcript.append(chunk)
        pending += chunk
        while match := boundary.search(pending):
            tag = match.group().startswith("<")
            sentence = pending[:match.start() if tag else match.end()].strip()
            pending = pending[match.end():]
            if sentence:
                yield speaker + " " + sentence
            if tag:
                speaker = match.group()
    if pending.strip():
        yield speaker + " " + pending.strip()


def _turns(script):
    # Keep adjacent speakers together. Each independent request loses context.
    parts = _re.split(r"(?=<\|speaker:\d+\|>)", script)
    turns = []
    for part in parts:
        if not part.strip():
            continue
        tag = _re.match(r"<\|speaker:\d+\|>", part)
        speaker = tag.group() if tag else "<|speaker:0|>"
        body = part[len(tag.group()):] if tag else part
        for line in _re.split(r"\n+|(?<=[。！？!?])\s*|(?<=\.)\s+", body):
            if line.strip():
                turns.append(speaker + " " + line.strip())
    if not turns:
        raise ValueError("Drama 3 requires speech after speaker tags")
    return ["\n".join(turns[i:i+2]) for i in range(0, len(turns), 2)]


@param("pipeline", Switch(), default=False)
@param("speech_head", Select("standard", "cpu", "gpu", "torch"), default="standard")
@param("expert_cache_mib", Slider(0, 8192, 256), default=0)
@param("quantization", Select(*_VARIANTS), default="Q4_K_M")
@param("reuse_audio", Switch(), default=False)
@param("resident", Switch(), default=False)
@param("stream_playback", Switch(), default=False)
@param("prebuffer_ms", Slider(0, 2000, 50), default=400)
@param("seed", Random(), default=42)
@param("gpu_layers", Slider(-1, 128, 1), default=16)
@param("cpu_expert_layers", Slider(0, 64, 1), default=32)
@param("placement", Select("layers", "auto", "hybrid", "cpu_moe_32", "cpu_moe_all"), default="layers")
@param("max_frames", Slider(32, 1024, 1), default=256)
def GenDrama3(config: SSUIConfig, text: _Union[str, _Iterable[str]], *, on_pcm=None, warmup_only=False) -> Voice:
    if config.is_prepare():
        return Voice()
    transcript = []
    incremental = not warmup_only and not isinstance(text, str)
    script = _incremental(text, transcript) if incremental else (
        "<|speaker:0|> 你好。\n<|speaker:1|> 早上好。" if warmup_only else text.strip())
    if not script:
        raise ValueError("Drama 3 requires non-empty speech text")
    if not incremental and not script.startswith("<|speaker:"):
        script = "<|speaker:0|> " + script

    head = config["speech_head"]
    weights = _weights(config["quantization"], speech_pack=head != "standard")
    from ssui_voice._resident import resident
    placement = config["placement"]
    playback = not warmup_only and on_pcm is None and config["stream_playback"]
    if config["pipeline"] and not warmup_only and not incremental:
        script = _turns(script)
    keep = (head != "standard" or incremental or warmup_only or config["pipeline"]
            or playback or on_pcm is not None or config["resident"])
    if not keep:
        resident.close()
    tool = "llama-server" if keep else "llama-tts"
    configured = _os.getenv("SSUI_LLAMA_SERVER" if keep else "SSUI_LLAMA_TTS")
    if keep and not configured and _os.getenv("SSUI_LLAMA_TTS"):
        sibling = _Path(_os.environ["SSUI_LLAMA_TTS"]).with_name(tool + (".exe" if _os.name == "nt" else ""))
        if sibling.is_file():
            configured = str(sibling)
    executable = _shutil.which(configured or tool)
    if not configured and not executable:
        executable = _shutil.which(tool, path=str(_Path.home() / ".local/share/ssui/llama.cpp"))
    if not executable:
        raise FileNotFoundError(f"Install {tool} with Drama 3 support")
    layers = int(config["gpu_layers"])

    seed, frames = int(config["seed"]), int(config["max_frames"])
    command = [executable, *weights, "-c", "2048"]
    command.extend(["-ub", "128", "-b", "128"])
    cache = int(config["expert_cache_mib"])
    if cache:
        if placement not in ("hybrid", "cpu_moe_32", "cpu_moe_all") or (
                placement == "hybrid" and int(config["cpu_expert_layers"]) == 0):
            raise ValueError("Expert caching requires some experts placed on CPU")
        if not 0 < cache <= 8192:
            raise ValueError("Expert cache must be between 0 and 8192 MiB")
        command.extend(["--moe-cache-mib", str(cache)])
    if head != "standard":
        import sys
        if head not in ("cpu", "gpu", "torch") or config["quantization"] != "Q4_K_M" or weights[0] != "-m":
            raise ValueError("Speech head requires local Q4_K_M weights")
        if placement != "hybrid" or int(config["cpu_expert_layers"]) != 0:
            raise ValueError("Speech head requires hybrid with cpu_expert_layers=0")
        pack = _os.getenv("SSUI_DRAMA3_PACK") or _Path(__file__).resolve().parents[3] / "models/drama3/q4-speech"
        command = [sys.executable, "-u", str(_Path(__file__).with_name("_speech_worker.py")),
                   str(_Path(executable).resolve().parent), str(_Path(weights[1]).parent), str(pack), head]
    elif placement == "auto":
        if config["quantization"] != "Q4_K_M":
            raise ValueError("Automatic placement is calibrated for Q4_K_M only")
        if keep:
            command.append("--ssui-auto")
        else:
            from ssui_voice._placement import auto_args
            command.extend(auto_args(executable))
    elif placement == "layers":
        if layers == 0:
            command.append("--no-mmproj-offload")
        if layers >= 0:
            command.extend(["-ngl", str(layers)])
    elif placement in ("hybrid", "cpu_moe_32", "cpu_moe_all"):
        command.extend(["-ngl", "99", "-nr"])
        count = int(config["cpu_expert_layers"]) if placement == "hybrid" else 32
        command.extend(["-cmoe"] if placement == "cpu_moe_all" else ["-ncmoe", str(count)])
    else:
        raise ValueError(f"Unknown Drama 3 placement: {placement}")
    from io import BytesIO
    if keep:
        if warmup_only:
            # Prime both the streaming decoder and the final Voice conversion.
            import soundfile
            import torch
            resident.generate(command, script, 42, 64, on_pcm=lambda *_: None)
            config["resident"] = True
            return Voice()
        if playback:
            from ssui_voice._resident import play_stream
            output = BytesIO(play_stream(resident, command, script, seed, frames,
                                         int(config["prebuffer_ms"])))
        else:
            output = BytesIO(resident.generate(command, script, seed, frames,
                                               reuse=config["reuse_audio"], on_pcm=on_pcm))
    else:
        with _tempfile.TemporaryDirectory(prefix="ssui-drama3-") as tmp:
            prompt = _Path(tmp) / "script.txt"
            output = _Path(tmp) / "voice.wav"
            prompt.write_text(script, encoding="utf-8")
            command[1:1] = ["--file", str(prompt), "--output", str(output),
                            "--seed", str(seed), "-n", str(frames)]
            with _tempfile.TemporaryFile() as log:
                result = _subprocess.run(command, stdout=_subprocess.DEVNULL, stderr=log)
                if result.returncode or not output.is_file():
                    log.seek(max(0, log.tell() - 2000))
                    detail = log.read().decode("utf-8", errors="replace")
                    raise RuntimeError(f"Drama 3 synthesis failed (exit {result.returncode}): {detail}")
            output = BytesIO(output.read_bytes())
    import soundfile as sf
    import torch

    samples, rate = sf.read(output, dtype="float32", always_2d=True)
    if not len(samples):
        raise RuntimeError("Drama 3 produced an empty WAV")
    return Voice(audio=torch.from_numpy(samples.T.copy()), fps=rate,
                 text="".join(transcript) if incremental else text)
