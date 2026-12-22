"""Build the redistributable adult mannequin. Requires anny==0.6.2 (no SMPL assets)."""
import itertools
import json
from pathlib import Path

import anny
import numpy as np
import torch

OUT = Path(__file__).resolve().parents[1] / "public" / "anny"
LOCAL = {
    "torso": ["torso-scale-horiz-incr"],
    "waist": ["measure-waist-circ-incr"],
    "hips": ["hip-scale-horiz-incr"],
    "head": ["head-scale-horiz-incr"],
    "jaw": ["chin-width-incr"],
    "nose": ["nose-scale-depth-incr"],
    **{part: [f"{side}-{segment}{part}-scale-vert-incr"
              for side in ("l", "r") for segment in ("upper", "lower")]
       for part in ("arm", "leg")},
}


@torch.no_grad()
def main():
    assert anny.__version__ == "0.6.2"
    torch.set_num_threads(4)
    model = anny.Anny(local_changes="default")
    labels = model.bone_labels
    parents = [int(i) if i is not None else -1 for i in model.bone_parents]
    faces = np.asarray(model.faces, dtype="<u2")
    indices = model.vertex_bone_indices.numpy()
    weights = model.vertex_bone_weights.numpy()
    top = np.argsort(-weights, axis=1)[:, :4]
    ids = np.take_along_axis(indices, top, axis=1)
    w = np.take_along_axis(weights, top, axis=1)
    assert (w.sum(1) > 0).all()
    ids[w == 0] = 0
    assert ids.min() >= 0 and ids.max() < len(labels)
    w = w / w.sum(1, keepdims=True)

    # Anny's young-adult anchor is 2/3. The editor slider runs female to male.
    def sample(gender=.5, muscle=.5, weight=.5, local=None):
        out = model(phenotype_kwargs=dict(age=2/3, gender=1-gender, muscle=muscle,
                                          weight=weight, height=.5, proportions=.5),
                    local_changes_kwargs=local or {})
        xyz = torch.cat([out["rest_vertices"][0], out["rest_bone_heads"][0]]).numpy()
        return xyz[:, [0, 2, 1]] * [1, 1, -1]

    shapes = [sample(*p) for p in itertools.product((0., 1.), (0., .5, 1.), (0., .5, 1.))]
    neutral = sample()
    print(list(zip(labels, parents, neutral[len(w):].round(3).tolist()))[:7])
    print([(k, neutral[len(w)+labels.index(k)]) for k in
           ["upperarm01.L", "lowerarm01.L", "wrist.L", "head", "eye.L"]])
    for keys in LOCAL.values():
        for sign in (-.65, .65):
            shapes.append(sample(local=dict.fromkeys(keys, sign)) - neutral)
    shapes = np.asarray(shapes) * 10000
    assert np.isfinite(shapes).all() and abs(shapes).max() < 32767
    OUT.mkdir(exist_ok=True, parents=True)
    header = dict(vertices=len(w), indices=faces.size, bones=labels,
                  parents=parents, local=list(LOCAL), version=1)
    with (OUT / "adult.bin").open("wb") as f:
        meta = json.dumps(header).encode()
        meta += b" " * (-len(meta) % 4)
        f.write(len(meta).to_bytes(4, "little"))
        f.write(meta)
        f.write(ids.astype("u1").tobytes())
        f.write(w.astype("<f4").tobytes())
        f.write(faces.tobytes())
        f.write(shapes.round().astype("<i2").tobytes())


if __name__ == "__main__":
    main()
