"""On-Policy Codec Distillation for Efficient All-in-One Video Generation (CodecOPSD).

Authors: Boyang Wang, Kevin Blackburn-Matzen, Oindrila Saha, Matheus Gadelha, Zezhou Cheng

Copyright (c) 2026 The CodecOPSD Authors. All rights reserved.

Prompt + reference pictures / videos -> video, with MiniMax-H3 (Ref2VA) and a CodecOPSD student condition LoRA."""

import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from types import SimpleNamespace

import imageio.v3 as iio
import numpy as np
import torch
from accelerate import cpu_offload_with_hook
from ...h3.autoencoder_kl_minimax_h3 import AutoencoderKLMiniMaxH3
from ...h3.scheduling_minimax_h3 import MiniMaxH3Scheduler
from ...h3.before_denoise import (
    MiniMaxH3Ref2VAPrepareLayoutStep,
    patchify_video_latents,
)
from ...h3.encoders import (
    MiniMaxH3Ref2VATextEncoderStep,
    encode_vae_condition,
)
from ...h3.modular_pipeline import (
    MINIMAX_H3_AUDIO_CHANNELS,
    MINIMAX_H3_AUDIO_TAG,
    MINIMAX_H3_FPS,
    MINIMAX_H3_TEXT_TAG,
    MINIMAX_H3_VIDEO_TAG,
    align_num_frames,
    audio_latent_num_frames,
    resolve_canvas_size,
    video_latent_num_frames,
)
from ...h3.references import MiniMaxH3ImageReference, MiniMaxH3VideoReference
from diffusers.pipelines.pipeline_utils import DiffusionPipeline
from diffusers.utils.torch_utils import randn_tensor
from diffusers.video_processor import VideoProcessor
from PIL import Image, ImageOps
from safetensors import safe_open
from safetensors.torch import load_file
from transformers import (
    AutoModelForImageTextToText, AutoProcessor, PreTrainedModel, PreTrainedTokenizerBase, ProcessorMixin,
)

from ...codec_pruning import MINIMAX_H3, submit_prune
from ...configs import load
from ...download import lora_from_hub
from ...models import MiniMaxH3CodecOPSDTransformer3DModel, text_encoder_to_fp8
from ...models.fp8_linear import load_fp8_text_encoder
from ...offload import offload_all, pinned_model_offload
from ...stats import Clock
from .pipeline_output import MiniMaxH3CodecOPSDPipelineOutput
from .samplers import SAMPLERS, few_step, load_pika_adapter
from .vlm_drop import drop_vision_rows, vision_token_keep

CONFIG = load("minimax_h3_ref2va")  # src/codecopsd/configs/minimax_h3_ref2va.yaml
PIXEL_MEAN, PIXEL_STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)  # the VAE's pixel normalization (ImageNet)
TEXT_LAYER = CONFIG["text_encoder_layer"]
REFERENCE_T = CONFIG["references"]["noise_t"]
CANVAS = dict(canvas_multiple=CONFIG["canvas"]["multiple"], short_edge=CONFIG["canvas"]["short_edge"],
              max_pixels=CONFIG["canvas"]["max_pixels"])
PICTURE_SHORT_EDGE = CONFIG["references"]["picture_short_edge"]
VIDEO_TIERS = sorted(tuple(t) for t in CONFIG["references"]["video_tiers"])  # (short edge, area cap), Pika H3 Flex's


def video_tier(height, width):
    """(short edge, area cap) of the canvas a reference video is read on for an output of `height` x `width`: the
    smallest of `VIDEO_TIERS` whose short edge reaches the output's, the largest when none does (Pika H3 Flex's rule)."""
    return next((t for t in VIDEO_TIERS if t[0] >= min(height, width)), VIDEO_TIERS[-1])


def video_frames(frames, fps, num_frames, canvas):
    """A reference video's frames as uint8 [T, H, W, 3] at 24 fps, cut to `num_frames`, and the (height, width) of the
    canvas of its own aspect ratio (`canvas`: short edge, area cap) they go on: the steps of diffusers'
    `MiniMaxH3Ref2VASetupStep._normalize_video_condition` (0.43.0) in the same order, without its final per-frame
    LANCZOS resize, which `normalize_references` runs on threads."""
    if isinstance(frames, list):
        frames = np.stack([np.asarray(frame.convert("RGB")) for frame in frames])
    if isinstance(frames, torch.Tensor):
        frames = frames.movedim(-3, -1).cpu().numpy()
    frames = np.asarray(frames)
    if frames.dtype != np.uint8:
        frames = (frames * 255.0).round().clip(0, 255).astype(np.uint8)
    if frames.ndim != 4 or frames.shape[3] != 3:
        raise ValueError(
            f"A reference video must be `(num_frames, height, width, 3)` RGB frames, got {tuple(frames.shape)}.")
    if fps <= 0:
        raise ValueError(f"A reference video must have a positive frame rate, got {fps}.")
    target_fps = float(MINIMAX_H3_FPS)
    if fps != target_fps:  # each frame held until the slot of the next one, as ffmpeg's fps filter does
        scale = target_fps / fps
        slots = np.floor(np.arange(frames.shape[0]) * scale + 0.5).astype(np.int64)
        frames = np.repeat(frames, np.diff(slots, append=math.floor(frames.shape[0] * scale + 0.5)), axis=0)
    frames = frames[:num_frames]
    return frames, resolve_canvas_size(frames.shape[2], frames.shape[1], CANVAS["canvas_multiple"], *canvas)


PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def _resident(module):
    """On a GPU and not moved by an offload hook (`enable_model_cpu_offload`, `enable_block_streaming`)."""
    return not hasattr(module, "_hf_hook") and next(module.parameters()).device.type == "cuda"


def _condition_lora_start(model, start, enabled):
    """Select adapter rows independently of the reference boundary used for the noise schedule."""
    if not enabled:
        return None
    return 0 if getattr(model, "condition_lora_all_rows", False) else start


def vlm_prompt_embeds(text_encoder, processor, token_ids, vision_inputs, text_encoder_layer, device, dtype):
    """The text encoder's `hidden_states[text_encoder_layer]`, as diffusers' MiniMax-H3 text encoder step computes it,
    without keeping the hidden state of every layer: the input of decoder layer `text_encoder_layer` is taken by a hook
    (the same tensor). The released model's prompts (every vision token of the references, 30K+ rows) otherwise hold
    50 x 10 KB per row and ran out of memory on 80 GB GPUs.

    A text encoder that ends one layer earlier (the downloaded FP8 VLM has decoder layers 0-49 only,
    `codecopsd.models.fp8_linear`) gives the same tensor as the output of its last layer, taken by a forward hook:
    in the VLM's text model (transformers) the input of layer i + 1 is exactly the output of layer i (pre-norm; the final
    norm runs after the loop and makes a new tensor), except after the first layers, where the deepstack visual
    features are added (one layer per `deepstack_visual_indexes` entry: layers 0-2), which a last layer 49 is not."""
    layers = text_encoder.model.language_model.layers
    captured = {}
    if len(layers) > text_encoder_layer:
        def take(module, args, kwargs):
            captured["hidden"] = args[0] if args else kwargs["hidden_states"]

        handle = layers[text_encoder_layer].register_forward_pre_hook(take, with_kwargs=True)
    else:
        deepstack = len(getattr(text_encoder.config.vision_config, "deepstack_visual_indexes", ()) or ())
        if len(layers) != text_encoder_layer or text_encoder_layer - 1 < deepstack:
            raise ValueError(f"the text encoder has {len(layers)} decoder layers: hidden_states[{text_encoder_layer}] "
                             f"needs {text_encoder_layer} or more, the last one after the {deepstack} deepstack layers")

        def take(module, args, output):
            captured["hidden"] = output[0] if isinstance(output, tuple) else output

        handle = layers[text_encoder_layer - 1].register_forward_hook(take)
    input_ids = torch.tensor([token_ids], dtype=torch.long, device=device)
    # SSUI Transformers 4.x derives positions from image/video token IDs.
    modality = {}
    if hasattr(processor, "create_mm_token_type_ids"):
        modality["mm_token_type_ids"] = torch.tensor(
            processor.create_mm_token_type_ids([token_ids]), dtype=torch.long, device=device
        )
    vision = {name: value.to(device, text_encoder.dtype) if name.startswith("pixel_") else value.to(device)
              for name, value in (vision_inputs or {}).items()}
    hook = getattr(text_encoder, "_hf_hook", None)  # model offload: the hook wraps the top-level forward only
    if hook is not None and hasattr(hook, "pre_forward"):
        hook.pre_forward(text_encoder)
    try:
        text_encoder.model(input_ids=input_ids, attention_mask=torch.ones_like(input_ids),
                           use_cache=False, output_hidden_states=False, **modality, **vision)
    finally:
        handle.remove()
    return captured["hidden"].to(device=device, dtype=dtype)


def load_reference(path, num_frames=None):
    """A picture (.png / .jpg / .webp / .bmp, upright by its EXIF orientation) or video file as a diffusers MiniMax-H3
    reference. With `num_frames` (the frames to generate) a video is decoded only as far as the pipeline reads it (its
    first `num_frames` at 24 fps), so a long video is not read whole; the frames the pipeline uses are the same."""
    if str(path).lower().endswith(PICTURES):
        return MiniMaxH3ImageReference(image=ImageOps.exif_transpose(Image.open(path)).convert("RGB"))
    fps = float(iio.immeta(path, plugin="FFMPEG")["fps"])
    limit = None if num_frames is None else math.ceil(align_num_frames(num_frames, 17, 5) * fps / MINIMAX_H3_FPS) + 2
    frames = []
    for frame in iio.imiter(path, plugin="FFMPEG"):
        if limit is not None and len(frames) >= limit:
            break
        frames.append(frame)
    return MiniMaxH3VideoReference(frames=np.stack(frames), fps=fps)


def map_references(fn, *iterables):
    """`[fn(*args) for args in zip(*iterables)]` on threads, the results in the same order: the reference files are
    read and resized at the same time (PIL and the ffmpeg reader release the interpreter lock), with the same results.
    At most half the CPU cores, since codec pruning runs x264 and its reader on the CPU right after; it is never
    nested (`normalize_references` runs its resizes as a second flat list), so that caps every thread it starts. One
    after the other with CODECOPSD_SERIAL_REFERENCES=1 in the environment, or when the same object is given twice (PIL
    reads a picture from its file on first use, which two threads must not do at once)."""
    items = list(zip(*iterables))
    cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    workers = min(len(items), max(1, cores // 2))
    if (workers < 2 or os.environ.get("CODECOPSD_SERIAL_REFERENCES") == "1"
            or len({id(args[0]) for args in items}) < len(items)):
        return [fn(*args) for args in items]
    with ThreadPoolExecutor(workers, thread_name_prefix="references") as pool:
        futures = [pool.submit(fn, *args) for args in items]
        return [f.result() for f in futures]


def stage_times(timings):
    """One line on where the reference encoding of a request went (`pipe.timings` after a call): preparing the
    references, the VAE, the text encoder, and codec pruning, which runs on the CPU while the VAE encodes. Every part is a
    duration; when the stages run one after the other the printed total is the sum of the printed parts."""
    t = timings or {}
    if not t:
        return ""
    r = lambda key: round(t.get(key) or 0.0, 1)
    vae = f"VAE {r('vae'):.1f} s" if t.get("vae") else "no reference to encode"
    pruning = (f"; codec pruning ran {r('prune'):.1f} s on the CPU during the VAE (waited {r('prune_wait'):.1f} s "
               "for it)" if t.get("prune") else "")
    back = r("offload")
    if t.get("text_parallel"):
        return (f"references {t['encode']:.1f} s: preparing {r('prepare'):.1f} s, then {vae} and the text encoder "
                f"{r('text'):.1f} s at the same time{pruning}")
    parts = [("preparing", r("prepare")), (vae, None), ("waiting for codec pruning", r("prune_wait") if t.get("prune") else None),
             ("text encoder", r("text")), ("text encoder back to the CPU", back or None)]
    total = r("prepare") + r("vae") + (r("prune_wait") if t.get("prune") else 0.0) + r("text") + back
    shown = " + ".join(f"{name} {v:.1f} s" if v is not None else name for name, v in parts if v is not None or name == vae)
    return f"references {total:.1f} s = {shown}{pruning}"


class MiniMaxH3CodecOPSDPipeline(DiffusionPipeline):
    r"""MiniMax-H3 reference-to-video (pictures and videos as references) with a CodecOPSD student condition LoRA.

    The CodecOPSD student uses a LoRA on all tokens (V1.5) or only the retained visual references (V1.0).
    Both versions prune redundant visual reference tokens. Without a LoRA (or with `prune=False` and the
    LoRA off) the pipeline is the released model with silent audio rows (the teacher). Sampling: a step-distilled
    version of the released base by default (`samplers.py`: Pika H3 Flex, 6 calls), on which the LoRA runs unchanged;
    `sampler="base"` is the released 49-call grid.
    """

    model_cpu_offload_seq = "vae->text_encoder->transformer"
    _optional_components = ["transformer"]

    def __init__(
        self,
        scheduler: MiniMaxH3Scheduler,
        vae: AutoencoderKLMiniMaxH3,
        text_encoder: PreTrainedModel,
        tokenizer: PreTrainedTokenizerBase,
        processor: ProcessorMixin,
        transformer: MiniMaxH3CodecOPSDTransformer3DModel | None = None,
    ):
        super().__init__()
        layers = text_encoder.model.language_model.layers
        if len(layers) > TEXT_LAYER + 1:  # hidden_states[50] is the input of layer 50: the later layers are never read
            del layers[TEXT_LAYER + 1 :]
            text_encoder.config.text_config.num_hidden_layers = TEXT_LAYER + 1
        # the downloaded FP8 VLM has 50 layers: hidden_states[50] is then the output of layer 49 (`vlm_prompt_embeds`)
        self.register_modules(
            scheduler=scheduler, vae=vae, text_encoder=text_encoder, tokenizer=tokenizer, processor=processor,
            transformer=transformer,
        )
        self.video_processor = VideoProcessor(vae_scale_factor=16, do_normalize=False)
        self.text_step = MiniMaxH3Ref2VATextEncoderStep(video_sample_fps=CONFIG["vlm_video_fps"])

    @classmethod
    def from_minimax_h3(cls, path, torch_dtype=torch.bfloat16, load_transformer=True, text_encoder_fp8=None,
                        sampler=CONFIG["sampler"], sampler_weights=None, text_encoder=None, text_encoder_path=None, mapped=False):
        """The pipeline from the released MiniMax-H3 folder (`hf download MiniMaxAI/MiniMax-H3`): the Ref2VA
        transformer (`transformer_ref`; not with `load_transformer=False`), the text encoder, the video VAE (diffusers' bf16
        loading: the decoder blocks in bf16, the encoder and the norms in float32; decoding about 7x faster than
        float32 on a B200) and the scheduler.

        `sampler` (`samplers.py`): "pika" (Pika H3 Flex, 6 calls) or "base" (the released grid, 49 calls). "pika"
        reads `sampler_weights`: Pika's `ref2va/adapter.safetensors` (default: `samplers.pika.weights` of the config,
        next to `path`; README: Downloads).

        `text_encoder`: a text encoder that is already loaded, used as it is (MiniMax-H3 and MiniMax-H3-Image ship the same
        one); then `text_encoder_fp8` is not applied again. `text_encoder_path`: an FP8 text encoder that is already
        converted (the downloaded ModelOpt copy or a saved one, `codecopsd.download.vlm_fp8_source`), read with
        `text_encoder_fp8` instead of converting the bf16 release (`models.fp8_linear.load_fp8_text_encoder`).
        """
        if sampler not in SAMPLERS:
            raise ValueError(f"sampler must be one of {SAMPLERS}, got {sampler!r}")
        if load_transformer and sampler != "base":
            sampler_weights = sampler_weights or os.path.join(
                os.path.dirname(os.path.abspath(path)), CONFIG["samplers"][sampler]["weights"])
            if not os.path.exists(sampler_weights):
                raise FileNotFoundError(f"sampler {sampler!r} needs {sampler_weights} (README: Downloads); "
                                        "sampler='base' runs the released 49-call grid without it")
        processor = AutoProcessor.from_pretrained(os.path.join(path, "processor"))
        shared = text_encoder is not None
        if not shared and text_encoder_fp8 and text_encoder_path:  # converted already: nothing to convert below
            text_encoder, shared = load_fp8_text_encoder(text_encoder_path, text_encoder_fp8, torch_dtype), True
        if mapped:
            from ...mapped import mapped_model
            if text_encoder_fp8 or sampler != "base" or shared:
                raise ValueError("Mapped inference requires the BF16 text encoder and base sampler")
            text_encoder = mapped_model(path, "text_encoder", AutoModelForImageTextToText, torch_dtype)
        elif not shared:
            text_encoder = AutoModelForImageTextToText.from_pretrained(path, subfolder="text_encoder", dtype=torch_dtype)
        transformer = None
        if mapped and load_transformer:
            transformer = mapped_model(path, "transformer_ref", MiniMaxH3CodecOPSDTransformer3DModel, torch_dtype)
        elif load_transformer:
            transformer = MiniMaxH3CodecOPSDTransformer3DModel.from_pretrained(
                path, subfolder="transformer_ref", torch_dtype=torch_dtype
            )
            if sampler == "pika":  # before the CodecOPSD LoRA, which wraps these layers
                load_pika_adapter(transformer, sampler_weights)
        pipe = cls(
            scheduler=MiniMaxH3Scheduler.from_pretrained(path, subfolder="scheduler"),
            vae=AutoencoderKLMiniMaxH3.from_pretrained(path, subfolder="vae", torch_dtype=torch.bfloat16),
            text_encoder=text_encoder, tokenizer=processor.tokenizer, processor=processor, transformer=transformer,
        )
        if text_encoder_fp8 and not shared:  # "fp8": FP8 weights and FP8 products; "bf16": FP8 weights, bf16 products
            text_encoder_to_fp8(pipe.text_encoder, text_encoder_fp8)
        pipe.sampler = sampler
        return pipe

    def load_condition_lora(self, path_or_repo_id, weight_name=None, *, lora_scope="auto"):
        """Load a CodecOPSD student LoRA (local .safetensors or `weight_name` in a Hub repo): tensors
        `transformer_blocks.{i}.{module}.lora_{A,B}.weight`, metadata `lora_alpha` and `gazer` ("codec"). A Hub
        repository is fetched once per process (`codecopsd.download.lora_from_hub`). Ref2VA `lora_scope="auto"`
        uses all packed tokens for adapters marked `lora_rows=all` and only reference tokens otherwise.
        Use `"reference"` or `"all"` to override the scope without changing pruning or the sampler."""
        if lora_scope not in ("auto", "reference", "all"):
            raise ValueError(f"lora_scope must be 'auto', 'reference' or 'all', got {lora_scope!r}")
        if os.path.isfile(path_or_repo_id):
            path = path_or_repo_id
        else:
            path = lora_from_hub(path_or_repo_id, weight_name)
        with safe_open(path, framework="pt") as f:
            self.condition_lora_metadata = f.metadata()
        self.transformer.load_condition_lora(load_file(path), float(self.condition_lora_metadata["lora_alpha"]))
        if lora_scope == "auto":
            lora_scope = self.condition_lora_metadata.get("lora_rows", "reference")
        self.transformer.condition_lora_all_rows = lora_scope == "all"

    def enable_model_cpu_offload(self, gpu_id=None, device="cuda"):
        """Diffusers' model offload (one model on the GPU at a time). The transformer's AdaLN projections (26 GB,
        applied to one row per timestep) also stay in CPU memory and are streamed in block by block (`stream_adaln`,
        exact, no time added), so the transformer needs 36 GB plus activations instead of 62 GB on every GPU."""
        if self.transformer is not None:
            self.transformer.stream_adaln()
        super().enable_model_cpu_offload(gpu_id=gpu_id, device=device)

    def enable_pinned_offload(self, device="cuda", stream_text_encoder=True, stream_blocks=0, pin_text_encoder=True):
        """One model on the GPU at a time, the others in page-locked CPU memory (`codecopsd.offload`): moving a model takes
        about 0.4 s per 16 GB on PCIe 5, about 10 times less than `enable_model_cpu_offload`. With
        `stream_text_encoder` the text encoder's decoder layers (26 GB in FP8) are streamed in one by one while it runs
        instead of moving with it, so the largest model on the GPU is the transformer. `stream_blocks` (a number, or
        "all") streams the transformer's last blocks the same way at every step. The VAE moves in two parts: only its encoder (with `quant_conv`) while the
        references are encoded, only its decoder (with `post_quant_conv`, 4.5 GB) for the decode. Exact. The seconds of
        every whole-model move are in `self.moves`. With `pin_text_encoder=False` a text encoder read as file views (an
        FP8 VLM folder, `from_minimax_h3(text_encoder_path=...)`) stays in the page cache, read at each request: about
        26 GB less page-locked CPU memory, a slower text encoder step."""
        stream = {"text_encoder": self.text_encoder.model.language_model.layers} if stream_text_encoder else {}
        blocks = [b for b in self.transformer.transformer_blocks if any(True for _ in b.parameters())]
        count = len(blocks) if stream_blocks == "all" else int(stream_blocks or 0)
        if count:
            stream["transformer"] = blocks[-count:]
        vae = self.vae
        self.moves = pinned_model_offload(
            {"text_encoder": self.text_encoder, "vae": vae, "transformer": self.transformer}, device,
            stream=stream or None, pageable=() if pin_text_encoder else ("text_encoder",),
            parts={"vae": [[vae.encoder, vae.quant_conv], [vae.post_quant_conv, vae.decoder]]})

    def offload_all(self):
        """With `enable_pinned_offload`: every model back to its CPU copy (the GPU is free between requests)."""
        offload_all([self.text_encoder, self.vae, self.transformer])

    def enable_block_streaming(self, device="cuda"):
        """Run any size on one 80 GB GPU: the transformer (62 GB) stays in CPU memory and reaches `device` block by block
        on a side stream, overlapped with compute (diffusers group offload); the VAE (10 GB) and the text encoder (50 GB) are on
        `device` only while they run. Exact. Use instead of `enable_model_cpu_offload`, after `load_condition_lora`."""
        device = torch.device(device)
        self.transformer.enable_group_offload(device, offload_type="block_level", num_blocks_per_group=1, use_stream=True)
        vae_offload = cpu_offload_with_hook(self.vae, device)[1]
        self._text_encoder_offload = cpu_offload_with_hook(self.text_encoder, device, prev_module_hook=vae_offload)[1]

    def _stage(self, name, note=""):
        """`self.clock.stage(name)` while a request runs (`codecopsd.stats`), else nothing."""
        clock = getattr(self, "clock", None)
        return clock.stage(name, note) if clock is not None else nullcontext()

    @property
    def _execution_device(self):
        # Without offloading the pipeline runs where the VAE is (the text encoder may sit on another GPU).
        return self.vae.device if _resident(self.vae) else super()._execution_device

    reference_sizes = None  # `set_reference_sizes`; None = the released sizes

    def set_reference_sizes(self, picture_short_edge=None, picture_long_edge=None, video_short_edge=None):
        """Read the references at other sizes than the defaults (pictures at their own short edge within 1024-2048,
        videos at their output's tier):
        pictures resized (LANCZOS) to `picture_short_edge`, either one size or a (low, high) range that keeps a
        picture's own short edge when it lies inside and brings it to the nearer bound otherwise, their long edge at
        most `picture_long_edge`; videos on the canvas of short edge `video_short_edge` (area capped at that edge's 16:9
        frame, multiples of 32) instead of their output's tier. None keeps the default."""
        self.reference_sizes = dict(picture_short_edge=picture_short_edge, picture_long_edge=picture_long_edge,
                                    video_short_edge=video_short_edge)

    def normalize_references(self, references, num_frames, height=None, width=None):
        """References onto the model's conventions: a picture at its own short edge brought into 1024-2048
        (references.picture_short_edge; released MiniMax-H3 reads every picture at 2048); a video first resized
        onto the canvas of its own aspect ratio at the tier of the `height` x `width` output (`video_tier`, Pika H3
        Flex's rule; without an output size the released 768 canvas), then at 24 fps, cut to `num_frames` and then to
        the longest 17n + 5 frames the VAE encodes. Other sizes: `set_reference_sizes`. On threads (`map_references`):
        first each reference (in order, errors included), then every LANCZOS resize as one job, each picture and each
        video frame."""
        sizes = self.reference_sizes or {}
        short_edge, long_edge = sizes.get("picture_short_edge") or PICTURE_SHORT_EDGE, sizes.get("picture_long_edge")
        video_edge = sizes.get("video_short_edge")
        canvas = ((video_edge, video_edge * ((video_edge * 16 // 9 + 31) // 32 * 32)) if video_edge
                  else video_tier(height, width) if height and width else (CANVAS["short_edge"], CANVAS["max_pixels"]))

        def prepare(ref):  # (RGB picture or uint8 frames [T, H, W, 3], the (width, height) they are resized to)
            if ref.kind == "image":
                image = ref.image if isinstance(ref.image, Image.Image) else Image.fromarray(np.asarray(ref.image))
                image = image.convert("RGB")
                width, height = image.size
                if isinstance(short_edge, (tuple, list)):  # a range: the picture's own short edge, kept inside it
                    low, high = short_edge
                    scale = min(max(min(width, height), low), high) / min(width, height)
                else:
                    scale = short_edge / min(width, height)
                if long_edge:
                    scale = min(scale, long_edge / max(width, height))
                return image, (max(32, round(width * scale / 32) * 32), max(32, round(height * scale / 32) * 32))
            if ref.kind == "video":
                frames, (height, width) = video_frames(ref.frames, float(ref.fps), num_frames, canvas)
                if len(frames) < 22:
                    raise ValueError(f"a reference video needs at least 22 frames at 24 fps, got {len(frames)}")
                return frames[: (len(frames) - 5) // 17 * 17 + 5], (width, height)
            raise ValueError(f"references are pictures or videos, got {ref.kind!r}")

        def resize(x, size):  # a picture, or a video frame as diffusers resizes it (back as an array)
            if isinstance(x, Image.Image):
                return x.resize(size, Image.LANCZOS)
            return np.asarray(Image.fromarray(x).resize(size, Image.Resampling.LANCZOS))

        prepared = map_references(prepare, references)
        shape = lambda x: x.size if isinstance(x, Image.Image) else (x.shape[2], x.shape[1])
        jobs = []  # every LANCZOS resize, in reference order: a picture, or each frame of a video
        for x, size in prepared:
            if shape(x) != size:
                jobs += [(x, size)] if isinstance(x, Image.Image) else [(frame, size) for frame in x]
        resized = iter(map_references(resize, *zip(*jobs)))  # in the order of `jobs`
        out = []
        for x, size in prepared:
            if isinstance(x, Image.Image):
                out.append(MiniMaxH3ImageReference(image=x if x.size == size else next(resized)))
            else:
                frames = x if shape(x) == size else np.stack([next(resized) for _ in range(len(x))])
                out.append(MiniMaxH3VideoReference(frames=frames, fps=MINIMAX_H3_FPS))
        return out

    @torch.no_grad()
    def encode(self, prompt, references, num_frames, prune=True, video_drop=None, vlm_drop=False, teacher_text=False,
               prune_overrides=None, height=None, width=None):
        """Everything the transformer reads about one request.

        Args:
            prune: compute codec pruning masks of the references.
            video_drop: with `prune`, the drop of the video references (`codecopsd.codec_pruning.keep_mask`: None = the
                threshold decision, or a share for priority drop); pictures keep the threshold decision.
            vlm_drop: with `prune`, the prompt embedding is the student's: the text encoder reads only the reference vision
                tokens of the masks' `vlm_keep` (`vlm_drop.py`).
            teacher_text: also return the released prompt embedding (every vision token), for training.
            height, width: the output size, which picks the canvas of the reference videos (`video_tier`); None = the
                released 768 canvas (training).

        Returns:
            dict: "references" (normalized), "latents" ([1, 24, T', h, w] per reference), "masks" (the transformer's
            keep-masks, bool [T', h, w] per reference; empty without `prune`), "vlm_masks" (the student text encoder's masks
            with `vlm_drop`, else None per reference), "text" ([1, L', 5120] text encoder embedding:
            the student's with `vlm_drop`), "text_tags" (H3 modality tag of every row of the full presentation [L]),
            "text_keep" (bool [L]: the rows of the full presentation in "text"; None = all), and with `teacher_text`
            "teacher_text" ([1, L, 5120]).

        Each reference moves to the GPU once. Its pruning starts from the CPU frames just before that copy (the same
        uint8 bytes, so the same masks; x264 + the reader on the CPU, one thread per reference), so it runs while the
        references are copied and the GPU encodes them with the VAE; the masks are collected after.
        When the VAE and the text encoder both stay on the GPU (no offload; the text encoder may sit on another GPU), the text encoder runs at
        the same time as the VAE, in its own thread on its own CUDA stream (with `vlm_drop` it waits for the masks, which
        are ready long before the VAE); with offloading they run one after the other (one model on the GPU at a time).
        The seconds of each stage are left in `self.timings` (`stage_times`).
        """
        t0 = time.perf_counter()
        device = self._execution_device
        with self._stage("references: resize, copy to the GPU"):
            references = self.normalize_references(references, num_frames, height, width)
            host = [torch.from_numpy(np.asarray(r.image)[None] if r.kind == "image" else np.ascontiguousarray(r.frames))
                    for r in references]
            vlm_drop = vlm_drop if prune else False  # True / "dit" (the text encoder reads the transformer's tokens)
            pool = ThreadPoolExecutor(len(host) + 2)
            # the pruning jobs start from the CPU frames (the same uint8 bytes the GPU gets) while they are
            # copied to the GPU
            tg = time.perf_counter()
            prune_jobs = [
                submit_prune(pool, h.permute(0, 3, 1, 2)[0] if r.kind == "image" else h.permute(0, 3, 1, 2),
                            CONFIG["references"]["prune_kinds"][r.kind], MINIMAX_H3,
                            video_drop if r.kind == "video" else None, vlm=vlm_drop, overrides=prune_overrides)
                for r, h in zip(references, host, strict=True)
            ] if prune else []
            prune_end = [0.0]
            for g in prune_jobs:  # when the last pruning job ends, from its start
                g.add_done_callback(lambda _: prune_end.__setitem__(0, max(prune_end[0], time.perf_counter() - tg)))
            pixels = [h.to(device) for h in host]
        t1 = time.perf_counter()  # the references are prepared and on the GPU: the stages below are timed from here
        parallel = not getattr(self, "mapped", False) and _resident(self.vae) and _resident(self.text_encoder)
        with pool:
            vlm_keeps = (lambda: [g.result().vlm_keep for g in prune_jobs]) if vlm_drop else None
            # one text encoder call at a time (the VLM drop hooks the model while it runs)
            prompts = lambda dev: (self.encode_prompt(prompt, references, dev, vlm_keeps),
                                   self.encode_prompt(prompt, references, dev)[0] if teacher_text else None)
            if parallel:
                encoded = pool.submit(self._on_side_stream, prompts, device)
            vae_stage = "references: VAE encode" + (" (text encoder at the same time)" if parallel else "")
            with (nullcontext() if parallel else self._stage(vae_stage)):
                latents = self.encode_references(pixels, device)
                torch.cuda.current_stream(device).synchronize()  # the VAE's stream only (the text encoder has its own)
            vae_end = time.perf_counter() - t1
            with self._stage("codec pruning: waiting for it after the VAE"):
                masks, vlm_masks = [g.result().keep for g in prune_jobs], [g.result().vlm_keep for g in prune_jobs]
            masks_end = time.perf_counter() - t1
            if parallel:
                ((text, text_tags, text_keep), teacher), text_s = encoded.result()
            else:
                t = time.perf_counter()
                with self._stage("text encoder (VLM)"):
                    (text, text_tags, text_keep), teacher = prompts(device)
                    torch.cuda.synchronize(device)
                text_s = time.perf_counter() - t
        del pixels
        t = time.perf_counter()
        if getattr(self, "_text_encoder_offload", None) is not None:  # block streaming: the text encoder back to the CPU
            self._text_encoder_offload.offload()
        self.timings = dict(encode=time.perf_counter() - t0, prepare=t1 - t0, vae=vae_end, prune=prune_end[0],
                            prune_wait=max(0.0, masks_end - vae_end), text=text_s, text_parallel=parallel,
                            offload=time.perf_counter() - t)
        clock = getattr(self, "clock", None)
        if clock is not None:
            if parallel:
                clock.add("references: VAE encode and text encoder (at the same time)", max(vae_end, text_s))
            if prune_jobs:
                vae_row = clock.add(vae_stage if not parallel else
                                    "references: VAE encode and text encoder (at the same time)", 0.0)
                vae_row["note"] = f"codec pruning ran {prune_end[0]:.1f} s on the CPU meanwhile"
        out = dict(references=references, latents=latents, masks=masks, vlm_masks=vlm_masks, text=text,
                   text_tags=text_tags, text_keep=text_keep)
        if teacher_text:
            out["teacher_text"] = teacher
        return out

    def _on_side_stream(self, prompts, device):
        """`prompts(device)` (the prompt encodings of `encode`) on the text encoder's own device and a CUDA stream of its own
        (run from a worker thread); the embeddings come back on `device`."""
        text_device = self.text_encoder.device
        stream = torch.cuda.Stream(text_device)
        t = time.perf_counter()
        with torch.cuda.device(text_device), torch.cuda.stream(stream):
            (text, text_tags, text_keep), teacher = prompts(text_device)
        stream.synchronize()
        seconds = time.perf_counter() - t
        return ((text.to(device), text_tags, text_keep), (teacher.to(device) if teacher is not None else None)), seconds

    @torch.no_grad()
    def encode_references(self, pixels, device):
        """uint8 [T, H, W, 3] per reference -> normalized latents [1, 24, T', H / 16, W / 16] on `device`.

        As the CodecOPSD students were trained: a picture as the released model encodes it (posterior sampled under seed 42,
        rounded to float16), a video as the posterior mode.
        """
        mean = torch.tensor(self.vae.config.latents_mean, device=device).view(1, -1, 1, 1, 1)
        std = torch.tensor(self.vae.config.latents_std, device=device).view(1, -1, 1, 1, 1)
        latents = []
        for p in pixels:
            x = p.permute(3, 0, 1, 2)[None]  # [1, 3, T, H, W] uint8
            if x.shape[2] == 1:
                latents.append(encode_vae_condition(self.vae, x, PIXEL_MEAN, PIXEL_STD, 42).to(device))
                continue
            pixel_mean = torch.tensor(PIXEL_MEAN, device=device).view(1, -1, 1, 1, 1)
            x = (x.float() / 255 - pixel_mean) / torch.tensor(PIXEL_STD, device=device).view(1, -1, 1, 1, 1)
            latents.append((self.vae.encode(x).latent_dist.mode().float() - mean) / std)
        return latents

    @torch.no_grad()
    def encode_prompt(self, prompt, references, device, vlm_keeps=None):
        """The text encoder's hidden_states[50] of the released presentation (`<Picture i>: ` / `<Video k>: ` blocks, then the
        prompt) and the H3 modality tag of each row [L].

        `vlm_keeps` (the student, VLM drop): the references' text encoder masks (bool [T', h, w] each, or a callable that
        returns them: called once the vision inputs are ready); only their vision tokens are read. Returns the
        embedding [1, L', 5120] of the kept rows, the tags of every row [L] and the bool keep [L] of the rows
        (None without `vlm_keeps`: every row, L' = L).
        """
        vision, image_counts, video_counts, video_times = self.text_step._gather_vision_features(
            self.processor, references, MINIMAX_H3_FPS
        )
        token_ids, tags = MiniMaxH3Ref2VATextEncoderStep._build_presentation(
            self.tokenizer, prompt, references, image_counts, video_counts, video_times,
            text_tag=MINIMAX_H3_TEXT_TAG, video_tag=MINIMAX_H3_VIDEO_TAG,
        )
        args = (self.text_encoder, self.processor, token_ids, vision, TEXT_LAYER)
        if vlm_keeps is None:
            return vlm_prompt_embeds(*args, device=device, dtype=torch.bfloat16), torch.tensor(tags), None
        keeps = vlm_keeps() if callable(vlm_keeps) else vlm_keeps
        visual = [ref for ref in references if ref.kind != "audio"]
        vision_keep = vision_token_keep(visual, keeps, vision, self.processor, MINIMAX_H3_FPS, CONFIG["vlm_video_fps"])
        with drop_vision_rows(self.text_encoder, vision_keep) as kept:
            embeds = vlm_prompt_embeds(*args, device=device, dtype=torch.bfloat16)
        return embeds, torch.tensor(tags), kept["rows"]

    @staticmethod
    def pack(latents, shape, generator):
        """Noise of one sample: each reference's latents noised to t = 0.999 (one draw per reference, all its rows),
        then the video noise. Returns the video rows [N, 96] and the dense reference rows [M, 96]."""
        device = latents[0].device
        reference_rows = []
        for z in latents:
            noise = randn_tensor(z.shape, generator=generator, device=device, dtype=torch.float32)
            reference_rows.append(patchify_video_latents(REFERENCE_T * z + (1 - REFERENCE_T) * noise, (1, 2, 2)))
        rows = patchify_video_latents(randn_tensor(shape, generator=generator, device=device, dtype=torch.float32), (1, 2, 2))
        return rows, torch.cat(reference_rows)

    @staticmethod
    def layout(text_tags, kinds, latents, shape, num_frames, keep=None, text_keep=None, *, audio_latents=()):
        """Pack text, reference audio, target audio, target video, and the kept visual reference rows.

        Rotary positions, modality tags and the media clock are those of the released packing (diffusers
        `build_ref2va_packed_sequence`, order `[text | references | audio | video]`); only the physical order differs,
        and dropped reference rows (`keep`, bool per dense reference row) and dropped text rows (`text_keep`, bool per
        row of the full presentation: the student's VLM drop) are left out without moving the others. `text_tags`: the
        tags of the full presentation. `kinds` preserves the order of image, video and standalone audio references.
        Returns the transformer's layout arguments, the start of the visual references, and the audio row counts.
        """
        device = latents[0].device
        build = MiniMaxH3Ref2VAPrepareLayoutStep.build_ref2va_packed_sequence
        descriptors = [SimpleNamespace(kind=kind, has_audio=kind == "audio") for kind in kinds]
        positions, tags, video_idx, audio_idx, text_idx, num_ref, num_audio_ref = build(
            text_tags, descriptors, latents, audio_latents, shape[2], shape[3],
            shape[4], audio_latent_num_frames(num_frames), (1, 2, 2), MINIMAX_H3_AUDIO_CHANNELS, MINIMAX_H3_AUDIO_TAG,
            MINIMAX_H3_VIDEO_TAG,
        )
        ref_idx = video_idx[:num_ref] if keep is None else video_idx[:num_ref][keep.cpu()]
        text_idx = text_idx if text_keep is None else text_idx[text_keep.cpu()]
        order = torch.cat([text_idx, audio_idx, video_idx[num_ref:], ref_idx])
        num_text, num_audio = len(text_idx), len(audio_idx)
        result = dict(
            position_ids=positions[order].to(device), token_tags=tags[order].to(device),
            text_indices=torch.arange(num_text, device=device),
            audio_indices=torch.arange(num_text, num_text + num_audio, device=device),
            video_indices=torch.arange(num_text + num_audio, len(order), device=device),
            start=len(order) - len(ref_idx), num_text=num_text, num_audio=num_audio - num_audio_ref,
        )
        if num_audio_ref:
            result["num_audio_reference"] = num_audio_ref
        return result

    @staticmethod
    def velocity(transformer, rows, reference_rows, text, layout, t, lora=True):
        """Data-ward velocity of the video rows at timestep `t` (t = 1 - sigma): the video and text rows at t, the
        references at 0.999, the silent audio rows clean (t = 1). `lora=False` runs the released weights (the teacher).
        `transformer` may be wrapped (e.g. for data-parallel training)."""
        n, start, num_text, num_audio = len(rows), layout["start"], layout["num_text"], layout["num_audio"]
        row_t = torch.full((len(layout["token_tags"]),), float(t), device=rows.device)
        row_t[num_text : num_text + num_audio] = 1.0
        row_t[start:] = REFERENCE_T
        kwargs = {k: v for k, v in layout.items() if k not in ("start", "num_text", "num_audio")}
        timestep, timestep_indices = torch.unique(row_t, sorted=True, return_inverse=True)
        model = getattr(transformer, "module", transformer)
        channels = model.config.audio_in_channels
        audio = torch.zeros(1, num_audio, channels, device=rows.device)
        out = transformer(
            hidden_states=torch.cat([rows, reference_rows])[None], audio_hidden_states=audio,
            encoder_hidden_states=text, timestep=timestep, timestep_indices=timestep_indices,
            reference_start=_condition_lora_start(model, start, lora), return_dict=False, **kwargs,
        )
        return out[0][0, :n]

    @torch.no_grad()
    def __call__(
        self,
        prompt: str,
        references: list,
        height: int | None = None,
        width: int | None = None,
        num_frames: int = CONFIG["default_num_frames"],
        num_inference_steps: int | None = None,
        prune: bool | None = None,
        video_drop: float | str | None = CONFIG["references"]["video_drop"],
        vlm_drop: bool | float | str | None = None,
        prune_overrides: dict | None = None,
        generator: torch.Generator | None = None,
        output_type: str = "np",
        return_dict: bool = True,
    ):
        r"""Generate one video with silent audio rows.

        Args:
            prompt: the text prompt; refer to the references as `<Picture i>` / `<Video k>` (numbered per modality).
            references: `MiniMaxH3ImageReference` / `MiniMaxH3VideoReference` (diffusers), plain RGB, in prompt order.
            height, width: output size, multiples of 32 (default 480 x 832 = 480p, the demo's default; 768 x 1344 = 768p).
            num_frames: frames at 24 fps, rounded up to 17n + 5.
            num_inference_steps: sampler "base": sigma grid points (default the released 50, i.e. 49 transformer
                calls). The few-step sampler fixed at loading (`from_minimax_h3(sampler=...)`) runs its own 6 calls
                (Pika H3 Flex). No guidance.
            prune: give only the reference tokens codec pruning keeps (default: what the loaded LoRA was trained with,
                off without a LoRA). Codec pruning runs on the CPU while the GPU encodes the references.
            video_drop: with `prune`, how the video references are cut (`codecopsd.codec_pruning.keep_mask`): a share in
                (0, 1) = at least that share of every video's tokens dropped (default 0.70, at any resolution and
                length): priority drop, or the threshold decision when it drops more (`priority_drop.select: max`),
                None = the threshold decision alone. Pictures always keep the threshold decision.
            vlm_drop: with `prune`, the student's text encoder reads only the kept vision tokens of the references
                (default: what the loaded LoRA was trained with); "dit" = exactly the transformer's tokens (extreme); a
                number = the picture threshold scale of the text encoder mask (default 0.25, `codec_pruning.yaml`).
            prune_overrides: {"video" / "image": {"motion_px": ..., "residual": ...}} replaces the codec pruning
                thresholds of that form (`codec_pruning.yaml` kinds) for this call; None = the config's.
            generator: noise of the references (one draw each, in order), then of the video, then (Pika H3 Flex) the
                fresh noise of every call.
            output_type: "np", "pil", "pt" or "latent".
        """
        lora = getattr(self, "condition_lora_metadata", {})
        prune = lora.get("gazer", "none") != "none" if prune is None else prune
        vlm_drop = lora.get("vlm_drop", "false") == "true" if vlm_drop is None else vlm_drop
        if height is None or width is None:
            height, width = CONFIG["default_size"]
        if height % 32 or width % 32:
            raise ValueError(f"height and width must be multiples of 32, got {height} x {width}")
        num_frames = align_num_frames(num_frames, 17, 5)
        device = self._execution_device
        # Where the seconds go (`codecopsd.stats`): `self.clock` after the call, one row per stage.
        self.clock = Clock(getattr(self, "moves", None))

        # 1. References (VAE latents, codec pruning masks) and the prompt (text encoder).
        session = getattr(self, "_ref_session", None)
        if session is not None and "encoded" in session:
            enc = session["encoded"]
        else:
            enc = self.encode(prompt, references, num_frames, prune, video_drop, vlm_drop,
                              prune_overrides=prune_overrides, height=height, width=width)
            if session is not None:
                session["encoded"] = enc
        references, latents, text = enc["references"], enc["latents"], enc["text"]

        # 2. Noise (one draw per reference, all its rows, then the video) and the packed layout of the kept rows.
        with self._stage("noise and packed layout"):
            shape = (1, 24, video_latent_num_frames(num_frames, 17, 5), height // 16, width // 16)
            rows, reference_rows = self.pack(latents, shape, generator)
            keep = torch.cat([m.flatten() for m in enc["masks"]]).to(device) if prune else None
            if keep is not None:
                reference_rows = reference_rows[keep]
            layout = self.layout(enc["text_tags"], [r.kind for r in references], latents, shape, num_frames, keep,
                                 enc["text_keep"])
            sampler = getattr(self, "sampler", "base")
        denoise = f"denoise ({len(layout['token_tags']):,} tokens per step)"

        # 3. Denoise, no guidance: the released sigma grid, or the few-step sampler (`samplers.py`).
        if sampler == "base":
            self.scheduler.set_timesteps(num_inference_steps or CONFIG["num_inference_steps"], device=device)
            context = nullcontext()
            if session is not None and "cache" in session:
                context = nullcontext(session["cache"])
            elif getattr(self, "mapped", False) and not hasattr(self, "condition_lora_metadata"):
                from ...mapped import denoise_cache
                embeddings = []
                for t in self.scheduler.timesteps:
                    values = [float(t), REFERENCE_T]
                    if layout["num_audio"]:
                        values.append(1.0)
                    times = torch.unique(torch.tensor(values, device=device), sorted=True)
                    projected = self.transformer.time_proj(times)
                    mlp = self.transformer.time_embedder
                    embeddings.append(mlp(projected.to(next(mlp.parameters()).dtype)))
                context = denoise_cache(self.transformer, embeddings, device)
                if session is not None:
                    session["cache"] = session["stack"].enter_context(context)
                    context = nullcontext(session["cache"])
            with context as cache:
                for index, t in enumerate(self.progress_bar(self.scheduler.timesteps)):
                    if cache:
                        cache["step"] = index
                    with self._stage(denoise):
                        velocity = self.velocity(self.transformer, rows, reference_rows, text, layout, t)
                        rows = self.scheduler.step(velocity.float(), t, rows, return_dict=False)[0]
        else:
            if num_inference_steps is not None:
                raise ValueError(f"the {sampler} sampler runs its own calls; num_inference_steps is for the sampler "
                                 "'base'")
            plan = few_step(sampler, self.scheduler.config, device)
            for t in self.progress_bar(plan.scheduler.timesteps):
                with self._stage(denoise):
                    velocity = self.velocity(self.transformer, rows, reference_rows, text, layout, t)
                    rows = plan.scheduler.step(velocity.float(), t, rows, generator=generator, return_dict=False)[0]

        _, c, f, h, w = shape
        video = rows.reshape(1, f, h // 2, w // 2, c, 1, 2, 2).permute(0, 4, 1, 5, 2, 6, 3, 7).reshape(shape)
        if output_type != "latent":
            self.maybe_free_model_hooks()  # with model offload: the transformer leaves the GPU before the decode
            with self._stage("VAE decode"):
                mean = torch.tensor(self.vae.config.latents_mean, device=device).view(1, -1, 1, 1, 1)
                std = torch.tensor(self.vae.config.latents_std, device=device).view(1, -1, 1, 1, 1)
                video = self.vae.decode(video * std + mean, return_dict=False)[0].float()
            with self._stage("frames to the CPU"):
                video = video * torch.tensor(PIXEL_STD, device=device).view(1, -1, 1, 1, 1) + torch.tensor(
                    PIXEL_MEAN, device=device
                ).view(1, -1, 1, 1, 1)
                video = self.video_processor.postprocess_video(video.clamp(0, 1), output_type=output_type)
        self.maybe_free_model_hooks()
        if not return_dict:
            return (video,)
        return MiniMaxH3CodecOPSDPipelineOutput(frames=video)
