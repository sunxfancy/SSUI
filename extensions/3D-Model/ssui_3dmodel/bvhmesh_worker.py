"""Isolated entry point for sig-pku/BvhMesh (its trellis2 conflicts with SSUI's)."""
import argparse
import json
import os
from pathlib import Path
import sys
import time


SPARSE_CALLS = 0


def flash_attn_varlen_func(q, k, v, cu_seqlens_q, cu_seqlens_k, max_seqlen_q, max_seqlen_k):
    import torch
    from torch.nn.functional import scaled_dot_product_attention

    global SPARSE_CALLS
    SPARSE_CALLS += 1
    qs, ks = cu_seqlens_q.tolist(), cu_seqlens_k.tolist()
    if len(qs) != len(ks):
        raise ValueError("Mismatched attention batches")
    chunks = []
    for i in range(len(qs) - 1):
        a, b = qs[i:i+2]
        c, d = ks[i:i+2]
        result = scaled_dot_product_attention(
            *(x.transpose(0, 1).unsqueeze(0) for x in (q[a:b], k[c:d], v[c:d])))
        chunks.append(result.squeeze(0).transpose(0, 1))
    return torch.cat(chunks)


def flash_attn_varlen_qkvpacked_func(qkv, cu_seqlens, max_seqlen):
    return flash_attn_varlen_func(*qkv.unbind(1), cu_seqlens, cu_seqlens, max_seqlen, max_seqlen)


def flash_attn_varlen_kvpacked_func(q, kv, *args, **kwargs):
    return flash_attn_varlen_func(q, *kv.unbind(1), *args, **kwargs)


def topology(mesh):
    import numpy as np

    if not len(mesh.faces) or not np.isfinite(mesh.vertices).all():
        raise ValueError("Empty or non-finite mesh")
    if mesh.faces.min() < 0 or mesh.faces.max() >= len(mesh.vertices):
        raise ValueError("Invalid vertex index")
    counts = np.bincount(mesh.edges_unique_inverse)
    return dict(vertices=len(mesh.vertices), faces=len(mesh.faces),
                boundary_edges=int((counts == 1).sum()), nonmanifold_edges=int((counts > 2).sum()),
                duplicate_faces=len(mesh.faces) - len(np.unique(np.sort(mesh.faces), axis=0)),
                degenerate_faces=int((mesh.area_faces == 0).sum()),
                winding_consistent=bool(mesh.is_winding_consistent), watertight=bool(mesh.is_watertight))


def export(mesh, output, metrics):
    report = dict(metrics, topology=topology(mesh), up_axis='Y')
    # The upstream canonical frame is Z-up. Both glTF and Blender's OBJ
    # importer expect Y-up. Rotate by -90 degrees about X, preserving winding.
    mesh = mesh.copy()
    mesh.apply_transform([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]])
    output.mkdir(parents=True, exist_ok=True)
    for ext in ('obj', 'glb'):
        mesh.export(str(output / ('mesh.' + ext)))
    (output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('models', type=Path)
    parser.add_argument('image', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--steps', type=int, default=25)
    args = parser.parse_args()
    root = args.models.resolve()
    sys.path.insert(0, str(args.source.resolve()))
    os.environ.update(ATTN_BACKEND='sdpa', SPARSE_ATTN_BACKEND='flash_attn', SPARSE_CONV_BACKEND='none')
    if sys.platform == 'win32':
        for key, folder in [('MIOPEN_USER_DB_PATH', 'miopen-db'), ('MIOPEN_CUSTOM_CACHE_DIR', 'miopen-cache')]:
            cache = Path(os.environ.setdefault(key, str(Path.home() / '.cache' / 'ssui' / folder)))
            cache.mkdir(parents=True, exist_ok=True)
    import torch
    if torch.version.hip:
        os.environ['OCNN_DISABLE_TRITON'] = '1'
    from PIL import Image
    from trellis2.pipelines import Trellis2ImageToOctMeshPipeline
    from trellis2.modules import image_feature_extractor

    if torch.version.hip:
        # The pinned sparse modules import these three functions lazily.
        sys.modules['flash_attn'] = sys.modules[__name__]
    if (root / 'dino').is_dir():
        image_feature_extractor._resolve_dinov3_local_path = lambda name: str(root / 'dino')
    from functools import lru_cache
    from types import SimpleNamespace
    load_encoder = image_feature_extractor._load_dinov3

    @lru_cache(maxsize=1)
    def compatible_encoder(name):
        model = load_encoder(name)
        if not hasattr(model, 'model') and hasattr(model, 'layer'):
            model.model = SimpleNamespace(layer=model.layer)
        return model

    image_feature_extractor._load_dinov3 = compatible_encoder
    if torch.version.hip and sys.platform == 'win32':
        from trellis2.pipelines import trellis2_image_to_octmesh as pipeline

        def load_flow(config_path, ckpt_path, device):
            # Avoid two simultaneous 5 GB CPU copies per denoiser on Windows.
            config = json.loads(Path(config_path).read_text(encoding='utf8'))
            spec = config['models']['denoiser']
            print("Loading", ckpt_path, flush=True)
            with torch.device('meta'):
                model = getattr(pipeline.trellis2_models, spec['name'])(**spec['args'])
            packed = Path(ckpt_path).with_suffix('.bf16.pt')
            weights = packed if packed.is_file() else ckpt_path
            model.load_state_dict(torch.load(weights, map_location='cpu', weights_only=True), assign=True)
            # RoPE frequencies are ordinary attributes, absent from the checkpoint.
            from trellis2.modules.sparse.attention.rope import SparseRotaryPositionEmbedder
            for layer in model.modules():
                if isinstance(layer, SparseRotaryPositionEmbedder) and layer.freqs.is_meta:
                    layer.freqs = SparseRotaryPositionEmbedder(
                        layer.head_dim, layer.dim, layer.rope_freq).freqs
            model.convert_to(torch.bfloat16)
            return model.eval().to(device), config

        pipeline._load_flow_denoiser = load_flow
    ckpt = root / 'checkpoints'
    cfg = args.source.resolve() / 'configs'
    with Image.open(args.image) as source:
        image = source.copy()
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()
    options = dict(
        ss_flow_config=str(cfg / 'trellis2/gen/ss_flow_img_dit_1_3B_64_bf16.json'),
        ss_flow_ckpt=str(ckpt / 'image_to_mesh/ss_flow.pt'),
        ss_vae_config=str(cfg / 'trellis2/scvae/ss_vae_conv3d_16l8_fp16.json'),
        ss_vae_decoder_ckpt=str(ckpt / 'ss_vae/ss_vae_decoder.pt'),
        slat_flow_config=str(cfg / 'trellis2/gen/slat_flow_img2octbvh_bf16.json'),
        slat_flow_ckpt=str(ckpt / 'image_to_mesh/slat_flow.pt'),
        octbvh_config=str(cfg / 'bvhvae.yaml'), octbvh_ckpt=str(ckpt / 'octbvh_vae/octbvh_vae.pth'),
        octedge_config=str(cfg / 'octedge_bvh.yaml'), octedge_ckpt=str(ckpt / 'edgematch/edgematch.pth'),
        load_octmesh=True, device='cuda', steps=args.steps, cfg_interval=(0.5, 1.0), rescale_t=3.0)
    build = Trellis2ImageToOctMeshPipeline.from_components
    staged = bool(torch.version.hip and sys.platform == 'win32')
    if staged:
        first = {k: v for k, v in options.items() if not k.startswith(('slat_', 'oct'))}
        first['load_octmesh'] = False
        pipe = build(**first)
    else:
        pipe = build(**options)
    torch.cuda.synchronize()
    print("Sampling", flush=True)
    ready = time.perf_counter()
    reload_seconds = 0.0
    with torch.no_grad(), torch.autocast(device_type='cuda', dtype=torch.bfloat16):
        if staged:
            import gc
            coords = pipe.run_sparse_voxel(image, seed=args.seed,
                                           sparse_structure_sampler_params={'guidance_strength': 4.0})['coords']
            rng = torch.get_rng_state()
            del pipe
            torch.clear_autocast_cache()
            gc.collect()
            torch.cuda.empty_cache()
            torch.cuda.synchronize()
            reload_start = time.perf_counter()
            with torch.autocast('cuda', enabled=False):
                pipe = build(**{k: v for k, v in options.items() if not k.startswith('ss_')})
            torch.cuda.synchronize()
            reload_seconds = time.perf_counter() - reload_start
            _, cond = pipe._prepare_image_cond(image, flow='slat')
            torch.set_rng_state(rng)
            slat = pipe.sample_slat(cond, pipe._batch_coords(coords), {'guidance_strength': 5.0})
            out = pipe.decode_to_mesh(slat.feats, slat.coords[:, 1:])
        else:
            out = pipe.run(image, seed=args.seed, sparse_structure_sampler_params={'guidance_strength': 4.0},
                           slat_sampler_params={'guidance_strength': 5.0}, preprocess_image=True)
    torch.cuda.synchronize()
    export(out['mesh'], args.output, dict(
        sparse_sdpa_calls=SPARSE_CALLS, ocnn_disable_triton=os.getenv("OCNN_DISABLE_TRITON"),
        gpu=torch.cuda.get_device_name(), torch=torch.__version__, hip=torch.version.hip,
        seed=args.seed, steps=args.steps, staged=staged, load_seconds=ready-start+reload_seconds,
        generation_seconds=time.perf_counter()-ready-reload_seconds,
        peak_allocated_bytes=torch.cuda.max_memory_allocated(), peak_reserved_bytes=torch.cuda.max_memory_reserved()))


if __name__ == '__main__':
    main()
