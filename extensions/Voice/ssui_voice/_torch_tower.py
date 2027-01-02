"""Drama 3 codebook tower. Only the isolated HIP worker imports torch."""
import math
import traceback

import gguf
import numpy as np


class Tower:
    def __init__(self, root):
        import torch
        self.t = torch
        if not torch.cuda.is_available():
            raise RuntimeError("Drama 3 torch tower requires a GPU build of PyTorch")
        self.w = {}
        path = root / "mmproj-drama-3-BF16.gguf"
        reader = gguf.GGUFReader(str(path))
        self.lookup = {}
        # The first five layers use the already known main token. Only
        # later lookups depend on tokens generated inside a captured graph.
        host_tables = {"out_embd", "embd", *(f"blk.{i}.embd" for i in range(5))}
        for tensor in reader.tensors:
            if not tensor.name.startswith("a.gen.code."):
                continue
            name = tensor.name.removeprefix("a.gen.code.").removesuffix(".weight")
            if tensor.tensor_type.name == "BF16":
                shape = tuple(map(int, reversed(tensor.shape)))
                if name in host_tables:
                    table = np.memmap(path, mode="r", dtype=np.uint16,
                                      offset=int(tensor.data_offset), shape=shape)
                    self.lookup[name] = table
                    if name == "embd":
                        self.w["cb1"] = torch.from_numpy(table[1].copy()).view(torch.bfloat16).cuda()
                    continue
                # Map only this tensor. Synchronous upload lets us release
                # its resident pages before reading the next weight.
                bits = np.memmap(path, mode="c", dtype=np.uint16,
                                 offset=int(tensor.data_offset), shape=shape)
                data = torch.from_numpy(bits).view(torch.bfloat16)
            elif tensor.tensor_type.name == "F32":
                data = torch.from_numpy(tensor.data.copy())
            else:
                raise ValueError(tensor.name)
            self.w[name] = data.cuda()
        self.steps = torch.arange(2048, device="cuda")
        phase = self.steps.float()[:, None] * (1e7 ** (-self.steps[:32].float()/32))
        self.rot = torch.stack((phase.cos(), phase.sin()), -1)
        self.cache = torch.zeros(13, 2, 2048, 2, 256, device="cuda")
        # One fixed input allocation for both graph stages. All indices
        # fit exactly in fp32; convert to integer inside the captured graph.
        # position, main code, previous-frame flag, nine draws, hidden row
        self.host = torch.zeros(2048+12, pin_memory=True)
        self.inputs = self.host.cuda()
        self.host_rows = torch.zeros(14, 2048, dtype=torch.bfloat16, pin_memory=True)
        self.device_rows = self.host_rows.cuda()
        self.row_bits = self.host_rows.view(torch.int16).numpy().view(np.uint16)
        self.graphs = {}
        self.capture(512)
        self.capture(2048)

    def step(self, size):
        pos, code = self.inputs[:2].long().split(1)
        codes, row = self.forward(self.inputs[12:].view(1, -1), pos, size, code)
        return self.t.cat((codes.float(), row.flatten()))

    def first(self, size):
        pos, code = self.inputs[:2].long().split(1)
        return self.forward(self.inputs[12:].view(1, -1), pos, size, code, stop=5)

    def rest(self, size, first):
        x, pos, codes, _ = first
        return self.forward(x, pos, size, codes[0], prefix=codes)

    def capture(self, size):
        t = self.t
        stream = t.cuda.Stream()
        stream.wait_stream(t.cuda.current_stream())
        with t.cuda.stream(stream):
            for _ in range(2):
                self.rest(size, self.first(size))
        stream.synchronize()
        head, tail = t.cuda.CUDAGraph(), t.cuda.CUDAGraph()
        with t.cuda.graph(head, stream=stream):
            first = self.first(size)
        with t.cuda.graph(tail, stream=stream):
            codes = self.rest(size, first)
        # Retain the intermediate storage read by the second graph.
        self.graphs[size] = head, tail, first, codes

    def replay(self, size):
        head, tail, _, _ = self.graphs[size]
        head.replay()
        tail.replay()

    def forward(self, x, pos, size, code=None, stop=13, prefix=None):
        t = self.t
        f = t.nn.functional
        batch = len(x)
        angle = self.rot.index_select(0, pos)[:, None]
        mask = self.steps[:size][None, :] > pos[:, None]
        speech = code is not None
        codes = [code] if prefix is None else list(prefix)
        start = 0 if prefix is None else 5

        def rotate(a):
            u, v = a[..., :64:2], a[..., 1:64:2]
            co, si = angle.unbind(-1)
            pairs = t.stack((u*co-v*si, v*co+u*si), -1)
            return t.cat((pairs.flatten(-2), a[..., 64:]), -1)

        for i in range(start, stop):
            prefix = f"blk.{i}."
            def norm(a, name):
                return f.rms_norm(a, (a.shape[-1],), self.w[prefix+name], 1e-6)

            def linear(a, name):
                return f.linear(a.bfloat16(), self.w[prefix+name]).float()

            if speech:
                e = (self.device_rows[i:i+1] if i < 5 else
                     self.w[prefix+"embd"].index_select(0, codes[-1])).float()
                if i == 0:
                    e = e + self.device_rows[6:].float().sum(0)*self.inputs[2:3]
                e = norm(e, "enorm")
            else:
                e = t.zeros_like(x)
            x = linear(t.cat((e, norm(x, "hnorm")), -1), "eh_proj")
            z = norm(x, "ln1")
            q = rotate(norm(linear(z, "attn_q").view(batch, 16, 256), "attn_q_norm"))
            k = rotate(norm(linear(z, "attn_k").view(batch, 2, 256), "attn_k_norm"))
            v = linear(z, "attn_v").view(batch, 2, 256)
            keys, values = self.cache[i].unbind()
            keys.index_copy_(0, pos, k)
            values.index_copy_(0, pos, v)
            q = q.view(batch, 2, 8, 256).transpose(0, 1).reshape(2, batch*8, 256)
            scores = t.bmm(q, keys[:size].permute(1, 2, 0)).view(2, batch, 8, size)
            prob = (scores/16).masked_fill(mask[None, :, None], -math.inf).softmax(-1)
            attn = t.bmm(prob.flatten(1, 2), values[:size].transpose(0, 1))
            attn = attn.view(2, batch, 2048).transpose(0, 1).reshape(batch, 4096)
            x = x + linear(attn*linear(z, "attn_gate").sigmoid(), "attn_out")
            z = norm(x, "ln2")
            x = norm(x + linear(f.silu(linear(z, "ffn_gate"))*linear(z, "ffn_up"),
                                "ffn_down"), "out_norm")
            if speech and i >= 4:
                logits = f.linear(x.bfloat16(), self.w["head"][i-4]).float()
                top, ids = logits.topk(30)
                cdf = top.softmax(-1).cumsum(-1)
                cut = (cdf < .9).sum(-1, keepdim=True).clamp_max(29)
                target = self.inputs[3+i-4]*cdf.gather(1, cut)
                idx = (cdf < target).sum(-1, keepdim=True).clamp_max(29)
                codes.append(ids.gather(1, idx).flatten())
        if speech:
            if start:
                return t.cat(codes).int()
            next_row = (self.device_rows[5:6].float()
                        + self.w["cb1"].index_select(0, codes[1]).float()) / math.sqrt(2)
            if stop == 5:
                return x, pos, codes, next_row
            return t.cat(codes).int(), next_row

    def request(self, rows, seed, code, previous, publish=None):
        t = self.t
        if seed is not None:
            self.index = 0
            self.random = np.random.RandomState(seed).randint(
                0, 2**32, (2048, 9), dtype=np.uint32).astype(np.float32) / np.float32(2**32)
        start = self.index
        self.index += len(rows)
        if self.index > 2048:
            raise ValueError("Tower context exhausted")
        if code is None:
            self.forward(t.from_numpy(rows).cuda(), self.steps[start:self.index], self.index)
            t.cuda.synchronize()
            return None
        size = 512 if start < 512 else 2048
        host = self.host.numpy()
        host[0], host[1], host[2] = start, code, int(previous is not None)
        for i in range(5):
            self.row_bits[i] = self.lookup[f"blk.{i}.embd"][code]
        self.row_bits[5] = self.lookup["out_embd"][code]
        if previous is not None:
            for i in range(2, 10):
                self.row_bits[i+4] = self.lookup["embd"][i, previous[i]]
        self.device_rows.copy_(self.host_rows, non_blocking=True)
        host[3:12] = self.random[start]
        host[12:] = rows[0]
        self.inputs.copy_(self.host, non_blocking=True)
        head, tail, first, codes = self.graphs[size]
        head.replay()
        row = first[-1].cpu().numpy()
        tail.replay()
        if publish is not None:
            publish(row)
        return codes.cpu().numpy(), row


def serve(pipe, root, shared, frame):
    rows = np.frombuffer(shared, np.float32).reshape(64, 2048)
    codes = np.frombuffer(frame, np.int32)

    def publish(row):
        rows[0] = row[0]
        pipe.send("row")

    try:
        import torch
        with torch.no_grad():
            tower = Tower(root)
            pipe.send(True)
            while True:
                args = pipe.recv()
                if args is None:
                    break
                count, seed, code, has_previous, early = args
                result = tower.request(rows[:count], seed, code, codes if has_previous else None,
                                       publish if early else None)
                if result is not None:
                    codes[:] = result[0]
                    if not early:
                        rows[0] = result[1][0]
                pipe.send(True)
    except EOFError:
        pass
    except Exception:
        pipe.send(traceback.format_exc())
    finally:
        pipe.close()


class TowerClient:
    def __init__(self, root):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        self.pipe, child = ctx.Pipe()
        shared = ctx.RawArray("f", 64*2048)
        frame = ctx.RawArray("i", 10)
        self.rows = np.frombuffer(shared, np.float32).reshape(64, 2048)
        self.codes = np.frombuffer(frame, np.int32)
        self.process = ctx.Process(target=serve, args=(child, root, shared, frame), daemon=True)
        self.process.start()
        child.close()
        try:
            self.receive(120)
        except BaseException:
            self.close()
            raise

    def receive(self, timeout=30):
        if not self.pipe.poll(timeout):
            self.process.terminate()
            raise TimeoutError("ROCm tower did not respond")
        result = self.pipe.recv()
        if isinstance(result, str) and result != "row":
            raise RuntimeError(result)
        return result

    def run(self, rows, seed=None, code=None, previous=None, decode=None):
        # Single producer/consumer. The previous codes stay in the shared
        # frame until consumed; the pipe only carries commands and fences.
        self.rows[:len(rows)] = rows
        self.pipe.send((len(rows), seed, code, previous is not None, decode is not None))
        if decode is not None:
            if self.receive() != "row":
                raise RuntimeError("Missing early backbone embedding")
            try:
                logits = decode(self.rows[:1])
            finally:
                self.receive()
            return self.codes.copy(), logits
        self.receive()
        if code is not None:
            return self.codes.copy(), self.rows[:1]

    def close(self):
        if self.process.is_alive():
            try:
                self.pipe.send(None)
            except (BrokenPipeError, EOFError, OSError):
                pass
            self.process.join(5)
            if self.process.is_alive():
                self.process.terminate()
        self.pipe.close()
