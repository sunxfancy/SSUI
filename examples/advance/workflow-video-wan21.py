"""Local Wan 2.1 1.3B; download with yarn test:wan:smoke --download-only."""
from ssui import workflow, Prompt, Video
from ssui.config import SSUIConfig
from ssui_video.Wan21 import Wan21T2V13BModel, Wan21TextToVideo
from ssui_video.FilmControl import read_controls

config = SSUIConfig()


@workflow
def txt2vid_wan21_13b(prompt: Prompt, negative_prompt: Prompt) -> Video:
    model = None if config.is_prepare() else Wan21T2V13BModel.load_local()
    frames = Wan21TextToVideo(config("Generate Video"), model, prompt, negative_prompt)
    return Video("mp4", frames, fps=8)


@workflow
def controlled_wan21(prompt: Prompt, negative_prompt: Prompt, guide: str, mode: str,
                     start: int, end: int, strength: float, pose_weight: float, redraw: float = 1.0,
                     reference: str = "") -> Video:
    settings = config("Generate Video")
    model = None
    if not config.is_prepare():
        controls = read_controls(guide, mode, settings["num_frames"],
                                 (settings["width"], settings["height"]),
                                 start, end, strength, pose_weight, redraw, reference)
        model = Wan21T2V13BModel.load_local(controls=controls)
    frames = Wan21TextToVideo(settings, model, prompt, negative_prompt)
    return Video("mp4", frames, fps=8)
