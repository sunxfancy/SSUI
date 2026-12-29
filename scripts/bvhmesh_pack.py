"""Prepare smaller flow checkpoints before starting the Windows HIP worker."""
import argparse
from pathlib import Path

import torch


def pack(root):
    for stage in ('ss', 'slat'):
        path = root / 'checkpoints/image_to_mesh' / f'{stage}_flow.pt'
        state = torch.load(path, weights_only=True, map_location='cpu')
        for name, value in state.items():
            if name.startswith('blocks.') and value.ndim == 2:
                state[name] = value.bfloat16()
        out = path.with_suffix('.bf16.pt')
        temp = out.with_suffix('.tmp')
        torch.save(state, temp)
        temp.replace(out)
        del state
        print(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('models', type=Path)
    pack(parser.parse_args().models)
