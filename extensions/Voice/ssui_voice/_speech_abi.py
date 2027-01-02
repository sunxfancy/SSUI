"""Python bindings for the existing Windows x64 b13791 llama/mtmd runtime."""
import ctypes as c
import os
from pathlib import Path
import subprocess

P, I, F, Z, B, S = c.c_void_p, c.c_int32, c.c_float, c.c_size_t, c.c_bool, c.c_char_p


def fields(*groups):
    return [(key, kind) for kind, names in groups for key in names.split()]


class Perf(c.Structure):
    _fields_ = fields((c.c_double, "start load prefill decode"),
                      (I, "prompt tokens reused same changed"))


class Model(c.Structure):
    _fields_ = fields((P, "devices overrides"), (I, "layers split load lazy gpu"),
                      (P, "ratios progress userdata kv"), (B, "vocab check extra nohost noalloc mtp"))


class Context(c.Structure):
    _fields_ = fields((I, "ctx batch ubatch sequences rs outputs per_seq threads batch_threads kind rope pool attn flash"),
                      (F, "base scale ext factor fast slow"), (I, "original"), (P, "eval user"),
                      (I, "k v act"), (Z, "cache"), (F, "share"), (Z, "host"),
                      (P, "dir abort data"), (B, "embeddings offload no_perf ops swa unified"),
                      (P, "samplers"), (Z, "num"), (P, "other"))


class Media(c.Structure):
    _fields_ = fields((B, "gpu"), (P, "device"), (B, "timings"), (I, "threads"),
                      (P, "image marker"), (I, "flash"), (B, "warmup"), (I, "min max"),
                      (P, "eval user"), (I, "batch"), (P, "progress data"))


class Input(c.Structure):
    _fields_ = fields((I, "kind code"), (P, "embedding"), (I, "k"), (F, "p temp penalty"),
                      (I, "last"), (P, "codes"), (Z, "count"), (P, "features"), (Z, "nfeatures"),
                      (F, "speed"), (P, "state"), (Z, "length"), (I, "past steps"), (F, "cfg"))


class Output(c.Structure):
    _fields_ = fields((P, "codes"), (Z, "count"), (P, "features"), (Z, "nfeatures"),
                      (P, "embedding"), (B, "eos"), (P, "audio"), (Z, "samples"))


class Embedding(c.Structure):
    _fields_ = fields((P, "data"), (Z, "rows size"))


class Runtime:
    def __init__(self, directory):
        directory = Path(directory).resolve()
        if os.name != "nt" or c.sizeof(P) != 8:
            raise RuntimeError("Speech pack requires Windows x64")
        version = subprocess.check_output([str(directory / "llama-server.exe"), "--version"],
                                          stderr=subprocess.STDOUT, creationflags=0x08000000)
        if b"fb89eb95f" not in version or c.sizeof(P) != 8:
            raise RuntimeError("Speech pack requires llama.cpp b13791 Windows x64")
        with os.add_dll_directory(str(directory)):
            llama, media, ggml = [c.CDLL(str(directory / (name + ".dll"))) for name in ("llama", "mtmd", "ggml")]

        def bind(lib, name, result, *args):
            func = getattr(lib, name)
            func.argtypes, func.restype = list(args), result
            setattr(self, name.split("_", 1)[1], func)

        bind(ggml, "ggml_backend_load_all_from_path", None, S)
        bind(llama, "llama_backend_init", None)
        bind(llama, "llama_model_default_params", Model)
        bind(llama, "llama_model_load_from_file", P, S, Model)
        bind(llama, "llama_model_free", None, P)
        bind(llama, "llama_model_get_vocab", P, P)
        bind(llama, "llama_model_n_embd_out", I, P)
        bind(llama, "llama_vocab_n_tokens", I, P)
        bind(llama, "llama_tokenize", I, P, S, I, P, I, B, B)
        bind(llama, "llama_context_default_params", Context)
        bind(llama, "llama_init_from_model", P, P, Context)
        bind(llama, "llama_perf_context", Perf, P)
        bind(llama, "llama_free", None, P)
        bind(llama, "llama_get_memory", P, P)
        bind(llama, "llama_memory_clear", None, P, B)
        bind(llama, "llama_batch_ext_init", P, P)
        bind(llama, "llama_batch_ext_free", None, P)
        bind(llama, "llama_batch_ext_clear", None, P)
        bind(llama, "llama_batch_ext_add_embd", I, P, I, Embedding)
        bind(llama, "llama_batch_ext_set_pos", B, P, I, P)
        bind(llama, "llama_batch_ext_set_output_logits", B, P, I, B)
        bind(llama, "llama_process", I, P, I, P)
        bind(llama, "llama_get_embeddings_ith", P, P, I)
        bind(llama, "llama_get_logits_ith", P, P, I)
        bind(media, "mtmd_context_params_default", Media)
        bind(media, "mtmd_init_from_file", P, S, P, Media)
        self.media_free = media.mtmd_free
        self.media_free.argtypes, self.media_free.restype = [P], None
        bind(media, "mtmd_gen_state_init", P, P, c.c_uint32)
        bind(media, "mtmd_gen_state_free", None, P)
        bind(media, "mtmd_gen_inp_default", Input, P)
        bind(media, "mtmd_gen_audio_process", I, P, P, P, P)
        self.backend_load_all_from_path(bytes(directory))
        self.backend_init()
