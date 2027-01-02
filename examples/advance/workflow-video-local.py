from ssui.model_memory import model_memory
from ssui import workflow, Prompt, Image, Video
from ssui.config import SSUIConfig
from ssui_video.Wan2 import Wan2T2VModel, Wan2TextToVideo, Wan2I2VModel, Wan2ImageToVideo
from ssui_video.Wan22 import (
    Wan22TI2VModel,
    Wan22TextToVideo,
    Wan22ImageToVideo,
    Wan22T2VA14BModel,
    Wan22T2VA14BTextToVideo,
    Wan22I2VA14BModel,
    Wan22I2VA14BImageToVideo,
)
from ssui_video.LTX2 import LTX2TextToVideo, LTX2ImageToVideo, LTXAdapters
from ssui_video.MiniMaxH3 import H3TextToVideo, H3ImageToVideo
from ssui_video.Hunyuan import HunyuanImageToVideoModel, HunyuanImageToVideo
from ssui_video.CogVideo import CogVideoModel, CogVideoTextToVideo
from ssui_video.Hunyuan15 import Hunyuan15Generate
from ssui_video.LongCat import LongCatGenerate

config = SSUIConfig()


@workflow
def txt2vid_wan2(prompt: Prompt, negative_prompt: Prompt) -> Video:
    """Wan 2.1-14B 文生视频（本地，推荐 24GB+ 显存）。"""
    memory = model_memory(config("Wan2T2VModel Options"), cpu_offload_default=True, allow_fp8=True)
    if config.is_prepare():
        model = Wan2T2VModel()
    else:
        model = Wan2T2VModel.load(**memory)
    video = Wan2TextToVideo(config("Generate Video"), model, prompt, negative_prompt)
    return Video("mp4", video, fps=16)


@workflow
def img2vid_wan2(image: Image, prompt: Prompt, negative_prompt: Prompt, end_image: Image = None) -> Video:
    """Wan 2.1-I2V-14B-720P 图生视频（可选尾帧控制，本地）。"""
    memory = model_memory(config("Wan2I2VModel Options"), cpu_offload_default=True, allow_fp8=True)
    if config.is_prepare():
        model = Wan2I2VModel()
    else:
        model = Wan2I2VModel.load(**memory)
    video = Wan2ImageToVideo(config("Generate Video"), model, image, prompt, negative_prompt, end_image)
    return Video("mp4", video, fps=16)


@workflow
def img2vid_hunyuan(image: Image, prompt: Prompt) -> Video:
    """HunyuanVideo I2V-720p 图生视频（本地）。"""
    memory = model_memory(config("HunyuanImageToVideoModel Options"), cpu_offload_default=True, allow_fp8=True)
    if config.is_prepare():
        model = HunyuanImageToVideoModel()
    else:
        model = HunyuanImageToVideoModel.load(**memory)
    video = HunyuanImageToVideo(config("Generate Video"), model, image, prompt)
    return Video("mp4", video, fps=24)


@workflow
def txt2vid_cogvideo(prompt: Prompt, negative_prompt: Prompt) -> Video:
    """CogVideoX-5B 文生视频（本地，低显存选择）。"""
    memory = model_memory(config("CogVideoModel Options"), cpu_offload_default=False, allow_fp8=False)
    if config.is_prepare():
        model = CogVideoModel()
    else:
        model = CogVideoModel.load(**memory)
    video = CogVideoTextToVideo(config("Generate Video"), model, prompt, negative_prompt)
    return Video("mp4", video, fps=8)


@workflow
def txt2vid_wan22(prompt: Prompt, negative_prompt: Prompt) -> Video:
    """Wan 2.2-TI2V-5B 文生视频（本地，推荐 24GB+ 显存，diffsynth 1.1.9）。"""
    memory = model_memory(config("Wan22TI2VModel Options"), cpu_offload_default=True, allow_fp8=True)
    if config.is_prepare():
        model = Wan22TI2VModel()
    else:
        model = Wan22TI2VModel.load(**memory)
    video = Wan22TextToVideo(config("Generate Video"), model, prompt, negative_prompt)
    return Video("mp4", video, fps=16)


@workflow
def img2vid_wan22(image: Image, prompt: Prompt, negative_prompt: Prompt, end_image: Image = None) -> Video:
    """Wan 2.2-TI2V-5B 图生视频（可选尾帧，本地，推荐 24GB+ 显存）。"""
    memory = model_memory(config("Wan22TI2VModel Options"), cpu_offload_default=True, allow_fp8=True)
    if config.is_prepare():
        model = Wan22TI2VModel()
    else:
        model = Wan22TI2VModel.load(**memory)
    video = Wan22ImageToVideo(config("Generate Video"), model, image, prompt, negative_prompt, end_image)
    return Video("mp4", video, fps=16)


@workflow
def txt2vid_wan22_a14b(prompt: Prompt, negative_prompt: Prompt) -> Video:
    """Wan 2.2-T2V-A14B 文生视频（MoE 双专家，建议 48GB+ 显存）。"""
    memory = model_memory(config("Wan22T2VA14BModel Options"), cpu_offload_default=True, allow_fp8=True)
    if config.is_prepare():
        model = Wan22T2VA14BModel()
    else:
        model = Wan22T2VA14BModel.load(**memory)
    video = Wan22T2VA14BTextToVideo(config("Generate Video"), model, prompt, negative_prompt)
    return Video("mp4", video, fps=16)


@workflow
def img2vid_wan22_a14b(image: Image, prompt: Prompt, negative_prompt: Prompt, end_image: Image = None) -> Video:
    """Wan 2.2-I2V-A14B 图生视频（可选尾帧，建议 48GB+ 显存）。"""
    memory = model_memory(config("Wan22I2VA14BModel Options"), cpu_offload_default=True, allow_fp8=True)
    if config.is_prepare():
        model = Wan22I2VA14BModel()
    else:
        model = Wan22I2VA14BModel.load(**memory)
    video = Wan22I2VA14BImageToVideo(config("Generate Video"), model, image, prompt, negative_prompt, end_image)
    return Video("mp4", video, fps=16)


@workflow
def txt2vid_ltx25(prompt: Prompt, negative_prompt: Prompt, adapters: LTXAdapters = None) -> Video:
    """LTX-2.5 文生视频（独立 LTX venv + 官方 ltx_pipelines，约 66GiB 权重）。"""
    video = LTX2TextToVideo(config("Generate Video"), prompt, negative_prompt, adapters)
    return Video("mp4", video, fps=24)


@workflow
def img2vid_ltx25(image: Image, prompt: Prompt, negative_prompt: Prompt, adapters: LTXAdapters = None) -> Video:
    """LTX-2.5 图生视频（需全量 dev 权重，独立 LTX venv）。"""
    video = LTX2ImageToVideo(config("Generate Video"), image, prompt, negative_prompt, adapters)
    return Video("mp4", video, fps=24)


@workflow
def txt2vid_h3(prompt: Prompt) -> Video:
    """MiniMax H3 文生视频（33B 全模态 DiT，768p + 原生音频，独立 H3 venv）。"""
    return H3TextToVideo(config("Generate Video"), prompt)


@workflow
def img2vid_h3(image: Image, prompt: Prompt, last_image: Image = None) -> Video:
    """MiniMax H3 图生视频（fl2va，可选尾帧，768p + 原生音频，独立 H3 venv）。"""
    return H3ImageToVideo(config("Generate Video"), image, prompt, last_image)


@workflow
def txt2vid_hunyuan15(prompt: Prompt, negative_prompt: Prompt) -> Video:
    """HunyuanVideo 1.5 480p 文生视频。"""
    frames = Hunyuan15Generate(config("HunyuanVideo 1.5"), prompt, negative_prompt)
    return Video("mp4", frames, fps=24)


@workflow
def img2vid_hunyuan15(image: Image, prompt: Prompt, negative_prompt: Prompt) -> Video:
    """HunyuanVideo 1.5 480p 图生视频。"""
    frames = Hunyuan15Generate(config("HunyuanVideo 1.5"), prompt, negative_prompt, image=image)
    return Video("mp4", frames, fps=24)


@workflow
def txt2vid_longcat(prompt: Prompt, negative_prompt: Prompt) -> Video:
    """LongCat-Video 文生视频。"""
    frames = LongCatGenerate(config("LongCat"), prompt, negative_prompt)
    return Video("mp4", frames, fps=15)


@workflow
def img2vid_longcat(image: Image, prompt: Prompt, negative_prompt: Prompt) -> Video:
    """LongCat-Video 首帧图生视频。"""
    frames = LongCatGenerate(config("LongCat"), prompt, negative_prompt, image=image)
    return Video("mp4", frames, fps=15)


@workflow
def extend_longcat(video: Video, prompt: Prompt, negative_prompt: Prompt) -> Video:
    """LongCat-Video 续写，输出新增片段，不重复参考帧。"""
    frames = LongCatGenerate(config("LongCat"), prompt, negative_prompt, video=video)
    return Video("mp4", frames, fps=15)
