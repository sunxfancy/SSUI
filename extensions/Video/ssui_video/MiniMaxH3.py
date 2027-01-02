import os
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import uuid

from ssui.annotation import param
from ssui.base import Prompt, Image, Video
from ssui.config import SSUIConfig
from ssui.controller import Random, Slider, Select, Switch


# MiniMax H3（33B 全模态 DiT，开源版最接近 Seedance 2.0 的效果）本地节点。
# H3-Context-IR 与 2K 重生成模块官方未开源，本地只能跑 H3-Base 的 768p 输出；
# 若要做 2K 工作流，需要按官方 Prompting Guidance 自行预处理提示词。
# H3 需要独立 venv（Python>=3.12 / torch>=2.7 / 新版 diffusers ModularPipeline），
# 本节点通过 subprocess 调用同目录的 h3_runner.py。
# 建议环境变量：
#   SSUI_H3_PYTHON   H3 venv 的 python 可执行文件（默认探测 h3-venv 与系统 python）
#   SSUI_H3_MODEL_ID 模型仓库 id（默认 MiniMaxAI/MiniMax-H3）
#   SSUI_H3_NF4_MODEL_ROOT  DiffSynth-Studio NF4 权重目录
#   SSUI_H3_DIFFSYNTH_ROOT  当前 DiffSynth-Studio 源码 checkout（可选）
H3_MODEL_ID = os.environ.get("SSUI_H3_MODEL_ID", "models/h3-mac" if os.path.isdir("models/h3-mac") else "MiniMaxAI/MiniMax-H3")
H3_PYTHON = os.environ.get("SSUI_H3_PYTHON", "")
H3_RUNNER = os.path.join(os.path.dirname(__file__), "h3_runner.py")
H3_NF4_RUNNER = os.path.join(os.path.dirname(__file__), "h3_nf4_runner.py")
H3_NF4_MODEL_ROOT = os.environ.get(
    "SSUI_H3_NF4_MODEL_ROOT", os.path.join(os.environ.get("SSUI_MODEL_DIR", "models"), "minimax-h3-nf4")
)
H3_DIFFSYNTH_ROOT = os.environ.get("SSUI_H3_DIFFSYNTH_ROOT", "")
H3_PROCESSOR_MODEL_ID = os.environ.get("SSUI_H3_PROCESSOR_MODEL_ID", "MiniMax/MiniMax-H3")
H3_VRAM_RESERVE_GIB = os.environ.get("SSUI_H3_VRAM_RESERVE_GIB", "2")


def _h3_python() -> str:
    if H3_PYTHON:
        return H3_PYTHON
    candidates = [
        os.path.join(".venv", "video-mps", "bin", "python"),
        os.path.join("h3-venv", "Scripts", "python.exe"),  # Windows
        os.path.join("h3-venv", "bin", "python"),          # Linux / macOS
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return sys.executable


def _run_h3(
    config: SSUIConfig,
    task: str,
    prompt: Prompt,
    image: Image = None,
    last_image: Image = None,
) -> Video:
    tmpdir = tempfile.mkdtemp(prefix="ssui_h3_")
    output_dir = os.path.abspath(os.environ.get("SSUI_VIDEO_OUTPUT", "output"))
    os.makedirs(output_dir, exist_ok=True)
    output = os.path.join(output_dir, f"h3_{uuid.uuid4().hex}.mp4")
    try:
        quantization = config["quantization"]
        cpu_offload = config["cpu_offload"] if "cpu_offload" in config else True
        runner = H3_NF4_RUNNER if quantization == "nf4" else H3_RUNNER
        cmd = [
            _h3_python(),
            runner,
            "--task", task,
            "--prompt", prompt.text,
            "--num-frames", str(config["num_frames"]),
            "--num-inference-steps", str(config["num_inference_steps"]),
            "--height", str(config["height"]),
            "--width", str(config["width"]),
            "--seed", str(config["seed"]),
            "--output", output,
        ]
        if quantization == "nf4":
            cmd += [
                "--model-root", H3_NF4_MODEL_ROOT,
                "--processor-model-id", H3_PROCESSOR_MODEL_ID,
                "--vram-reserve-gib", H3_VRAM_RESERVE_GIB,
            ]
            if H3_DIFFSYNTH_ROOT:
                cmd += ["--diffsynth-root", H3_DIFFSYNTH_ROOT]
        else:
            cmd += [
                "--model-id", H3_MODEL_ID,
                "--quantization", quantization,
            ]
        if quantization != "nf4":
            cmd += ["--cpu-offload" if cpu_offload else "--no-cpu-offload"]
            if quantization == "int8":
                cmd += ["--quantizer-path", importlib.util.find_spec("ssui.native_quantization").origin]
        elif not cpu_offload:
            raise ValueError("H3 NF4 backend requires CPU offload")
        if image is not None:
            first_path = os.path.join(tmpdir, "first.png")
            image._image.save(first_path)
            cmd += ["--image", first_path]
        if last_image is not None:
            last_path = os.path.join(tmpdir, "last.png")
            last_image._image.save(last_path)
            cmd += ["--last-image", last_path]

        import backend
        env = os.environ.copy()
        if quantization == "nf4" and env.get("SSUI_H3_DEPS"):
            env["PYTHONPATH"] = env["SSUI_H3_DEPS"] + os.pathsep + env.get("PYTHONPATH", "")
        root = os.path.dirname(os.path.dirname(backend.__file__))
        env["PYTHONPATH"] = root + os.pathsep + env.get("PYTHONPATH", "")
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        log = []
        for line in proc.stdout:
            print(line, end="")
            log.append(line)
        proc.wait()
        if proc.returncode != 0:
            tail = "".join(log)[-3000:]
            raise RuntimeError(
                "MiniMax H3 生成失败。请确认 h3-venv 与所选后端依赖、权重均已安装。\n"
                + tail
            )
        if not os.path.exists(output):
            raise RuntimeError("MiniMax H3 未生成输出文件: " + output)
        return Video(format="mp4", path=output, fps=24, metadata={"audio": True})
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


@param("seed", Random(), default=42)
@param("num_frames", Slider(5, 365, 1), default=124)
@param("num_inference_steps", Slider(1, 60, 1), default=50)
@param("height", Slider(32, 1536, 32), default=768)
@param("width", Slider(32, 1536, 32), default=1344)
@param("quantization", Select("none", "int8", "nf4"), default="nf4" if os.path.isfile(os.path.join(H3_NF4_MODEL_ROOT, "minimax-h3-fl2va-pruned-nf4.safetensors")) else "none")
@param("cpu_offload", Switch(), default=True)
def H3TextToVideo(config: SSUIConfig, prompt: Prompt) -> Video:
    """MiniMax H3 文生视频（t2va，768p + 原生音频；独立 H3 venv 运行）。"""
    if config.is_prepare():
        return Video()
    return _run_h3(config, "t2va", prompt)


@param("seed", Random(), default=42)
@param("num_frames", Slider(5, 365, 1), default=124)
@param("num_inference_steps", Slider(1, 60, 1), default=50)
@param("height", Slider(32, 1536, 32), default=768)
@param("width", Slider(32, 1536, 32), default=1344)
@param("quantization", Select("none", "int8", "nf4"), default="nf4" if os.path.isfile(os.path.join(H3_NF4_MODEL_ROOT, "minimax-h3-fl2va-pruned-nf4.safetensors")) else "none")
@param("cpu_offload", Switch(), default=True)
def H3ImageToVideo(
    config: SSUIConfig,
    image: Image,
    prompt: Prompt,
    last_image: Image = None,
) -> Video:
    """MiniMax H3 图生视频（fl2va，可选尾帧；768p + 原生音频；独立 H3 venv 运行）。"""
    if config.is_prepare():
        return Video()
    return _run_h3(config, "fl2va", prompt, image=image, last_image=last_image)


@param("keep_alive", Switch(), default=True)
@param("runtime", Select("CodecOPSD", "Dense"), default="CodecOPSD")
@param("seed", Random(), default=42)
@param("num_frames", Slider(5, 362, 17), default=124)
@param("num_inference_steps", Slider(2, 60, 1), default=50)
@param("height", Slider(32, 1536, 32), default=480)
@param("width", Slider(32, 1536, 32), default=832)
def H3ReferenceToVideo(
    config: SSUIConfig, prompt: Prompt, image: Image = None,
    second_image: Image = None, video: Video = None,
) -> Video:
    """MiniMax H3 Ref2VA，按顺序输入参考图和视频，输出 24 fps 无声视频。"""
    if config.is_prepare():
        return Video()
    if image is None and second_image is None and video is None:
        raise ValueError("请提供参考图或视频")
    if video is not None and (not video.path or not os.path.isfile(video.path)):
        raise ValueError("参考视频需要本地文件路径")
    model = os.path.abspath(os.environ.get("SSUI_H3_REF_MODEL", "models/MiniMax-H3-Ref2VA"))
    for folder in ("transformer_ref", "processor", "text_encoder", "vae", "scheduler"):
        if not os.path.isdir(os.path.join(model, folder)):
            raise FileNotFoundError(f"请设置 SSUI_H3_REF_MODEL，缺少 {model}/{folder}")
    runtime = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "codecopsd_runtime"))
    output_dir = os.path.abspath(os.environ.get("SSUI_VIDEO_OUTPUT", "output"))
    os.makedirs(output_dir, exist_ok=True)
    output = os.path.join(output_dir, f"h3_ref_{uuid.uuid4().hex}.mp4")
    cmd = [
        sys.executable, "-u", "-m", "inference.cli.minimax_h3_ref2va",
        "--model", model, "--prompt", prompt.text, "--out", output,
        "--sampler", "base", "--attention", "sdpa", "--text-encoder", "bf16",
        "--vlm-drop", "off", "--offload", "mapped",
        "--frames", str(config["num_frames"]), "--steps", str(config["num_inference_steps"]),
        "--height", str(config["height"]), "--width", str(config["width"]),
        "--seed", str(config["seed"]),
    ]
    if config["runtime"] == "Dense":
        cmd.extend(["--mode", "baseline", "--dense"])
    else:
        if importlib.util.find_spec("codecopsd_codec") is None:
            raise RuntimeError("请在当前 SSUI 环境安装 codecopsd-codec，详见 Video README")
        if os.environ.get("SSUI_H3_REF_LORA"):
            cmd.extend(["--lora", os.path.abspath(os.environ["SSUI_H3_REF_LORA"])])
    with tempfile.TemporaryDirectory(prefix="ssui_ref_") as temp:
        for index, ref in enumerate((image, second_image)):
            if ref is not None:
                path = os.path.join(temp, f"{index}.png")
                ref._image.save(path)
                cmd.extend(["--reference", path])
        if video is not None:
            cmd.extend(["--reference", os.path.abspath(video.path)])
        from ._ref_session import session
        session.run(cmd, runtime, "keep_alive" in config and config["keep_alive"])
    if not os.path.isfile(output) or not os.path.getsize(output):
        raise RuntimeError("Ref2VA 未生成视频")
    return Video(format="mp4", path=output, fps=24, metadata={"audio": False})
