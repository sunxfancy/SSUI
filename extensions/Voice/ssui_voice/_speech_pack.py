"""Prepare an embedding-input Drama 3 backbone with EOS + speech output rows."""
import json
from pathlib import Path
import sys
import tempfile

import gguf
import numpy as np


def codec_pack(source, destination):
    """Private DAC-only cache for the pinned mtmd ABI. Never use for GEN_CODE."""
    stat = source.stat()
    target = destination / f"dac-v1-{stat.st_size}-{stat.st_mtime_ns}.gguf"
    if target.exists():
        return target
    reader = gguf.GGUFReader(source)
    if reader.fields["clip.gen.audio.projector_type"].contents() != "drama3_gen":
        raise ValueError("Expected Drama 3 audio projector")
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        path = Path(tmp) / "dac.gguf"
        writer = gguf.GGUFWriter(path, reader.fields["general.architecture"].contents())
        try:
            for key, field in reader.fields.items():
                if key.startswith("GGUF.") or key == "general.architecture":
                    continue
                value = field.contents()
                if key == "clip.gen.audio.block_count":
                    value = 0
                elif key == "clip.has_audio_encoder":
                    value = False
                writer.add_key_value(key, value, field.types[0], field.types[-1])
            for tensor in reader.tensors:
                data = tensor.data
                if tensor.name in ("a.gen.code.embd.weight", "a.gen.code.head.weight",
                                   "a.gen.code.out_embd.weight"):
                    # mtmd reserves a graph and reads the number of codebooks
                    # from these tables even for a decoder-only context.
                    data = np.ascontiguousarray(data[..., :1, :])
                elif not tensor.name.startswith("a.gen.wav."):
                    continue
                writer.add_tensor(tensor.name, data, raw_dtype=tensor.tensor_type)
            writer.write_header_to_file()
            writer.write_kv_data_to_file()
            writer.write_tensors_to_file()
        finally:
            writer.close()
        try:
            path.rename(target)
        except FileExistsError:
            pass  # A concurrent packer already published the same cache.
    return target


def prepare(source, destination):
    reader = gguf.GGUFReader(source)
    if reader.fields["general.architecture"].contents() != "qwen35moe":
        raise ValueError("Expected Drama 3 Qwen35MoE backbone")
    tokens = reader.fields["tokenizer.ggml.tokens"].contents()
    first = tokens.index("<|semantic:0|>")
    eos = tokens.index("<|im_end|>")
    if tokens[first:first+4096] != [f"<|semantic:{i}|>" for i in range(4096)]:
        raise ValueError("Non-contiguous Drama 3 semantic vocabulary")
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / "speech.gguf"
    for path in (target, target.with_suffix(".partial"), target.with_suffix(".json")):
        if path.exists():
            raise FileExistsError(path)
    if not {"token_embd.weight", "output.weight"}.issubset(t.name for t in reader.tensors):
        raise ValueError("Expected separate token embeddings and output weights")
    writer = gguf.GGUFWriter(target.with_suffix(".partial"), "qwen35moe")
    for key, field in reader.fields.items():
        if key.startswith(("GGUF.", "tokenizer.")) or key == "general.architecture":
            continue
        writer.add_key_value(key, field.contents(), field.types[0], field.types[-1])
    writer.add_tokenizer_model("none")
    writer.add_uint32("qwen35moe.vocab_size", 4097)
    tensors = []
    for tensor in reader.tensors:
        data = tensor.data
        if tensor.name in ("token_embd.weight", "output.weight"):
            if tuple(tensor.shape[:2]) != (2048, len(tokens)):
                raise ValueError(f"{tensor.name}: {tensor.shape}, {len(tokens)}, {tensor.data.shape}")
            data = data.reshape(len(tokens), -1)
            if tensor.name == "token_embd.weight":
                if tensor.tensor_type != gguf.GGMLQuantizationType.Q4_K:
                    raise ValueError("Expected Q4_K token embeddings")
                meta = dict(offset=int(tensor.data_offset), rows=len(tokens), stride=data.shape[1],
                            quant=int(tensor.tensor_type), size=source.stat().st_size,
                            mtime=source.stat().st_mtime_ns, first=first, eos=eos)
            data = np.concatenate((data[eos:eos+1], data[first:first+4096]))
        writer.add_tensor_info(tensor.name, data.shape, data.dtype, data.nbytes, raw_dtype=tensor.tensor_type)
        tensors.append(data)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    for data in tensors:
        writer.write_tensor_data(data)
    writer.close()
    (destination / "speech.json").write_text(json.dumps(meta), encoding="utf-8")
    target.with_suffix(".partial").rename(target)
    print(meta)


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:]))
