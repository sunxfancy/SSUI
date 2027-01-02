"""Direct Python orchestration of Drama 3 backbone, codebook tower and DAC."""
import ctypes as c
from contextlib import ExitStack
import json

import gguf
import numpy as np

from ._speech_abi import Runtime, Embedding, Output


def checked(ptr):
    if not ptr:
        raise RuntimeError("Drama 3 runtime operation failed")
    return ptr


def floats(ptr, count):
    return np.ctypeslib.as_array((c.c_float * count).from_address(checked(ptr))).copy()


class Speech:
    _ready = None
    _prefix = None

    def __init__(self, directory, root, pack, *, full=False, torch_tower=False, release_pages=None):
        self.tower = None
        self.resources = ExitStack()
        self.lib = lib = Runtime(directory)
        self.meta = info = json.loads((pack / "speech.json").read_text())
        source = root / "drama-3-Q4_K_M.gguf"
        if (source.stat().st_size, source.stat().st_mtime_ns) != (info["size"], info["mtime"]):
            raise ValueError("Speech pack does not match local Q4")
        self.table = np.memmap(source, mode="r", dtype=np.uint8, offset=info["offset"],
                               shape=(info["rows"], info["stride"]))
        self.full = full
        with ExitStack() as stack:
            def own(ptr, release):
                stack.callback(release, checked(ptr))
                return ptr

            params = lib.model_default_params()
            params.vocab = True
            tokenizer = own(lib.model_load_from_file(bytes(source), params), lib.model_free)
            self.vocab = checked(lib.model_get_vocab(tokenizer))
            if lib.vocab_n_tokens(self.vocab) != info["rows"]:
                raise ValueError("Tokenizer and input embeddings disagree")
            params.vocab = False
            params.layers = 99
            params.extra = False
            if release_pages:
                # Trim only during the initial upload, at coarse intervals.
                milestone = 1

                @c.CFUNCTYPE(c.c_bool, c.c_float, c.c_void_p)
                def progress(fraction, _):
                    nonlocal milestone
                    if milestone < 10 and fraction >= milestone/10:
                        milestone += 1
                        release_pages()
                    return True

                params.progress = c.cast(progress, c.c_void_p)
            model = own(lib.model_load_from_file(bytes(source if full else pack / "speech.gguf"), params),
                        lib.model_free)
            if release_pages:
                release_pages()
            if lib.model_n_embd_out(model) != 2048 or lib.vocab_n_tokens(
                    checked(lib.model_get_vocab(model))) != (info["rows"] if full else 4097):
                raise ValueError("Invalid speech backbone dimensions")
            ctx = lib.context_default_params()
            ctx.ctx, ctx.batch, ctx.ubatch = 2048, 128, 128
            ctx.embeddings, ctx.pool = True, 0
            ctx.no_perf = False
            self.ctx = own(lib.init_from_model(model, ctx), lib.free)
            self.batch = own(lib.batch_ext_init(self.ctx), lib.batch_ext_free)
            self.step_batch = own(lib.batch_ext_init(self.ctx), lib.batch_ext_free)
            self.step_input = np.empty((1, 2048), np.float32)
            self.step_emb = Embedding(self.step_input.ctypes.data, 1, 2048)
            self.step_pos = (c.c_int32*4)()
            if not full:
                media = lib.context_params_default()
                media.gpu = True
                projector = root / "mmproj-drama-3-BF16.gguf"
                if torch_tower:
                    from ._speech_pack import codec_pack
                    projector = codec_pack(projector, pack)
                    media.warmup = False
                self.media = own(lib.init_from_file(bytes(projector), model, media),
                                 lib.media_free)
            if torch_tower:
                from ._torch_tower import TowerClient
                self.tower = TowerClient(root)
                stack.callback(self.tower.close)
            self.resources = stack.pop_all()

    def close(self):
        if self._ready is not None:
            self.lib.gen_state_free(self._ready[0])
            self._ready = None
        self.resources.close()

    def prepare_prefix(self, seed, interrupted):
        """Use idle time only. Never carry generated codes or RNG across requests."""
        if self.tower is not None or self._prefix is None or self._ready is not None or interrupted():
            return
        state = checked(self.lib.gen_state_init(self.media, seed))
        try:
            n = 0
            for row in self._prefix:
                if interrupted():
                    break
                self.media_step(state, None, row.ctypes.data)
                n += 1
            self._ready = state, seed, self._prefix[:n]
        except BaseException:
            self.lib.gen_state_free(state)
            raise

    def prompt(self, text):
        rows = []
        segments = ("<|im_start|>system\n", "convert the provided text to speech", "<|im_end|>\n",
                    "<|im_start|>user\n", text, "<|im_end|>\n", "<|im_start|>assistant\n<|voice|>")
        for index, segment in enumerate(segments):
            raw = segment.encode()
            ids = np.empty(len(raw)+8, dtype=np.int32)
            n = self.lib.tokenize(self.vocab, raw, len(raw), ids.ctypes.data, len(ids), False, True)
            if n < 0:
                raise ValueError("Drama 3 tokenization failed")
            rows.extend(ids[:n])
            if index == 3:
                self.system_rows = len(rows)
        if len(rows) >= 2048:
            raise ValueError("Drama 3 prompt exceeds context")
        return np.ascontiguousarray(gguf.dequantize(self.table[rows],
                                    gguf.GGMLQuantizationType(self.meta["quant"])), dtype=np.float32)

    def decode(self, rows, start):
        if rows.shape[1:] != (2048,) or rows.dtype != np.float32 or not rows.flags.c_contiguous:
            raise ValueError("Expected contiguous 2048-wide float32 embeddings")
        lib, batch = self.lib, self.batch
        # Keep the entire backbone decode input layout stable across prompts.
        # The ABI only permits setting an embedding once per batch entry.
        if len(rows) == 1:
            self.step_input[:] = rows
            self.step_pos[0] = self.step_pos[1] = self.step_pos[2] = start
            lib.batch_ext_clear(self.step_batch)
            if lib.batch_ext_add_embd(self.step_batch, 0, self.step_emb) != 0:
                raise RuntimeError("Single-frame embedding rejected")
            checked(lib.batch_ext_set_output_logits(self.step_batch, 0, True))
            checked(lib.batch_ext_set_pos(self.step_batch, 0, self.step_pos))
            return self._process(self.step_batch)
        lib.batch_ext_clear(batch)
        for i, row in enumerate(rows):
            emb = Embedding(row.ctypes.data, 1, 2048)
            if lib.batch_ext_add_embd(batch, 0, emb) != i:
                raise RuntimeError("Embedding rejected")
            pos = start+i
            checked(lib.batch_ext_set_pos(batch, i, (c.c_int32*4)(pos, pos, pos, 0)))
            checked(lib.batch_ext_set_output_logits(batch, i, True))
        return self._process(batch)

    def _process(self, batch):
        lib = self.lib
        if lib.process(self.ctx, 1, batch):
            raise RuntimeError("Backbone decode failed")
        ptr = checked(lib.get_logits_ith(self.ctx, -1))
        if self.full:
            raw = floats(ptr, self.meta["rows"])
            k = self.meta["first"]
            return np.r_[raw[self.meta["eos"]], raw[k:k+4096]]
        # Borrow until the next process() call. Sampling consumes this synchronously.
        return np.ctypeslib.as_array((c.c_float * 4097).from_address(ptr))

    def media_step(self, state, codes, hidden=None, code=-1):
        inp = self.lib.gen_inp_default(self.media)
        out = Output()
        inp.kind = int(hidden is None)
        inp.embedding = hidden
        inp.code = code
        if codes is not None:
            inp.codes, inp.count = codes.ctypes.data, codes.size
        if self.lib.gen_audio_process(self.media, state, c.byref(inp), c.byref(out)):
            raise RuntimeError("Drama 3 media step failed")
        if hidden is None:
            audio = floats(out.audio, out.samples)
            if not np.isfinite(audio).all():
                raise RuntimeError("Invalid codec output")
            return np.rint(np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
        if code < 0:
            return
        if out.count != 10:
            raise RuntimeError("Incomplete codebook frame")
        frame = np.ctypeslib.as_array((c.c_int32 * 10).from_address(checked(out.codes))).copy()
        return frame, floats(out.embedding, 2048).reshape(1, -1)

    def synthesize(self, text, seed, limit, sample, emit, overlap=True, *, parallel_tower=True):
        from concurrent.futures import ThreadPoolExecutor
        lib = self.lib
        lib.memory_clear(checked(lib.get_memory(self.ctx)), True)
        rows = self.prompt(text)
        ready, self._ready = self._ready, None
        if ready is not None and (ready[1] != seed or not overlap):
            lib.gen_state_free(ready[0])
            ready = None
        state = ready[0] if ready else checked(lib.gen_state_init(self.media, seed))
        pending = []
        previous = None
        history = []
        rng = Draws(seed, limit)

        def prefill(hidden, first_block):
            if self.tower is not None:
                if hidden:
                    self.tower.run(np.stack(hidden), seed if first_block else None)
                return
            for row in hidden:
                self.media_step(state, None, row.ctypes.data)

        try:
            # Only the native tower shares mtmd state with the DAC.
            with ThreadPoolExecutor(max_workers=1) as worker:
                # Changing the backbone batch boundaries changes quantized
                # results. Validate the precomputed system prefix instead.
                chunk = 64
                prefix = ready[2] if ready else []
                n = len(prefix)
                job = None
                for start in range(0, len(rows), chunk):
                    group = rows[start:start+chunk]
                    logits = self.decode(group, start)
                    if job is not None:
                        job.result()
                    count = min(len(group), len(rows)-start-1)
                    hidden = [floats(lib.get_embeddings_ith(self.ctx, j), 2048)
                              for j in range(count)]
                    if start == 0:
                        # Validate the actual hidden bytes, not just token IDs.
                        if n > count or any(a.tobytes() != b.tobytes()
                                            for a, b in zip(hidden, prefix)):
                            replacement = checked(lib.gen_state_init(self.media, seed))
                            lib.gen_state_free(state)
                            state, n = replacement, 0
                        self.prepared_rows = n
                        self._prefix = hidden[:self.system_rows]
                        hidden = hidden[n:]
                    if overlap and start+len(group) < len(rows):
                        job = worker.submit(prefill, hidden, start == 0)
                    else:
                        prefill(hidden, start == 0)
                parallel = self.tower is not None and overlap and parallel_tower
                dac = None
                for i in range(min(limit, 2048-len(rows))):
                    code = sample(logits, history[-16:], rng)
                    if code == 0:
                        break
                    history.append(code)
                    hidden = checked(lib.get_embeddings_ith(self.ctx, -1))
                    if self.tower is None:
                        previous, emb = self.media_step(state, previous, hidden, code)
                    else:
                        row = np.ctypeslib.as_array((c.c_float * 2048).from_address(hidden))
                        decode = (lambda data: self.decode(data, len(rows)+i)) if parallel else None
                        previous, result = self.tower.run(row[None], code=code, previous=previous,
                                                          decode=decode)
                        if parallel:
                            logits = result
                        else:
                            emb = result
                        if dac is not None:
                            emit(dac.result())
                            dac = None
                    pending.append(previous)
                    if i == 0 or len(pending) == 7:
                        codes = np.concatenate(pending)
                        pending.clear()
                        if overlap and (self.tower is None or i > 0):
                            dac = worker.submit(self.media_step, state, codes)
                        else:
                            emit(self.media_step(state, codes))
                    if not parallel:
                        logits = self.decode(emb, len(rows)+i)
                    if dac is not None and self.tower is None:
                        emit(dac.result())
                        dac = None
                if dac is not None:
                    emit(dac.result())
                if pending:
                    emit(self.media_step(state, np.concatenate(pending)))
            if not history:
                raise RuntimeError("No speech frames generated")
            return history
        finally:
            lib.gen_state_free(state)


def cpu_sample(logits, history, rng):
    # Index zero is EOS, semantic token zero is excluded by Drama 3.
    scores = logits[1:].copy()
    scores[0] = logits[0]
    order = np.argsort(-scores, kind="stable")
    cdf = np.exp((scores[order] - scores[order[0]]).astype(np.float64)).cumsum()

    def draw(p, k):
        last = min(k-1, np.searchsorted(cdf, p*cdf[-1], side="right"))
        return int(order[np.searchsorted(cdf, rng.random_sample()*cdf[last])])

    code = draw(0.9, len(order))
    return draw(0.95, 30) if code in history else code


class GraphSampler:
    """Replay the fixed-shape main-code nucleus sampler on ROCm/CUDA."""
    def __init__(self):
        import torch
        self.torch = torch
        if not torch.cuda.is_available():
            raise RuntimeError("GPU sampling requires GPU-enabled PyTorch")
        self.scores = torch.zeros(4096, device="cuda")
        self.recent = torch.full((16,), -1, dtype=torch.int64, device="cuda")
        self.draws = torch.zeros(2, dtype=torch.float64, device="cuda")

        self.graph = torch.cuda.CUDAGraph()
        stream = torch.cuda.Stream()
        stream.wait_stream(torch.cuda.current_stream())
        with torch.cuda.stream(stream):
            for _ in range(3):
                self._compute()
        stream.synchronize()
        with torch.cuda.graph(self.graph, stream=stream):
            self.output = self._compute()

    def _compute(self):
        torch = self.torch
        values, order = torch.sort(self.scores, descending=True, stable=True)
        weights = (values - values[0]).double().exp()
        cdf = weights.cumsum(0)

        def draw(p, k, u):
            last = (cdf <= p*cdf[-1]).sum().clamp(max=k-1).view(1)
            target = cdf.gather(0, last) * u
            return order.gather(0, (cdf < target).sum().clamp(max=4095).view(1))

        first = draw(0.9, 4096, self.draws[0])
        second = draw(0.95, 30, self.draws[1])
        repeat = (self.recent == first).any()
        return torch.cat((torch.where(repeat, second, first), repeat.long().view(1)))

    def __call__(self, logits, history, rng):
        torch = self.torch
        scores = logits[1:].copy()
        scores[0] = logits[0]
        self.scores.copy_(torch.from_numpy(scores))
        self.recent.copy_(torch.tensor(history + [-1]*(16-len(history)), dtype=torch.int64))
        self.draws.copy_(torch.from_numpy(rng.peek()))
        self.graph.replay()
        code, repeated = self.output.tolist()
        rng.index += 1 + repeated
        return code


class Draws:
    def __init__(self, seed, limit):
        self.values = np.random.RandomState(seed).random_sample(limit*2)
        self.index = 0

    def peek(self):
        return self.values[self.index:self.index+2]

    def random_sample(self):
        self.index += 1
        return self.values[self.index-1]


def _sample_loop(pipe):
    # HIP and Vulkan can contend inside a single Windows process. Keep the
    # captured HIP graph in its own process for the lifetime of the model.
    with pipe:
        sampler = GraphSampler()
        pipe.send(True)
        draws = Draws(0, 1)
        while True:
            try:
                logits, history, values = pipe.recv()
            except EOFError:
                return
            draws.values, draws.index = values, 0
            code = sampler(logits, history, draws)
            pipe.send((code, draws.index))


class IsolatedSampler:
    def __init__(self):
        import multiprocessing
        ctx = multiprocessing.get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.process = ctx.Process(target=_sample_loop, args=(child,), daemon=True)
        self.process.start()
        child.close()
        self._result(60)

    def _result(self, seconds):
        if not self.pipe.poll(seconds):
            self.process.terminate()
            raise TimeoutError("Timed out waiting for the GPU sampler")
        return self.pipe.recv()

    def __call__(self, logits, history, rng):
        self.pipe.send((logits, history, rng.peek()))
        code, consumed = self._result(10)
        rng.index += consumed
        return code
