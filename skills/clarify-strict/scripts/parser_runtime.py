"""ONNX INT8 runtime for spaCy's en_core_web_trf without PyTorch."""
import collections
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import pickle
import shutil
import tempfile
from urllib.request import urlopen
import zipfile

MODEL = "en_core_web_trf"
MODEL_VERSION = "3.8.0"
WHEEL_URL = (
    "https://github.com/explosion/spacy-models/releases/download/"
    f"{MODEL}-{MODEL_VERSION}/{MODEL}-{MODEL_VERSION}-py3-none-any.whl"
)
WHEEL_SHA256 = "272a31e9d8530d1e075351d30a462d7e80e31da23574f1b274e200f3fff35bf5"
CACHE_FORMAT = "onnx-int8-v2"
BACKEND_NAME = "onnx-int8"

WINDOW = 144
STRIDE = 104
PAD_ID = 1
HIDDEN_WIDTH = 768
NUM_HEADS = 12
HEAD_DIM = HIDDEN_WIDTH // NUM_HEADS
NUM_LAYERS = 12
LAYER_NORM_EPS = 1e-5
MAX_INTRA_OP_THREADS = 4
# Keep the input and output encoder layers in FP32 to preserve downstream tagger/parser fidelity.
FP32_LAYERS = frozenset({0, NUM_LAYERS - 1})

_SPACY_KEEP_PREFIXES = (
    "config.cfg",
    "meta.json",
    "tokenizer",
    "vocab/",
    "tagger/",
    "parser/",
    "attribute_ruler/",
    "lemmatizer/",
)
_REQUIRED_MODEL_FILES = (
    ".ready",
    "attribute_ruler/patterns",
    "bbpe.msgpack",
    "config.cfg",
    "lemmatizer/lookups/lookups.bin",
    "meta.json",
    "parser/cfg",
    "parser/model",
    "parser/moves",
    "roberta.onnx",
    "roberta.onnx.data",
    "tagger/cfg",
    "tagger/model",
    "tokenizer",
    "vocab/key2row",
    "vocab/lookups.bin",
    "vocab/strings.json",
    "vocab/vectors",
    "vocab/vectors.cfg",
)


def _default_cache_root() -> Path:
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "clarity-review"


def model_cache_dir(cache_root: Path | None = None) -> Path:
    root = cache_root if cache_root is not None else _default_cache_root()
    return root / "models" / f"{MODEL}-{MODEL_VERSION}-{CACHE_FORMAT}"


def _is_model_cache_complete(target: Path) -> bool:
    return all((target / rel).is_file() for rel in _REQUIRED_MODEL_FILES)


@contextmanager
def _file_lock(path: Path, exclusive: bool = True, nonblocking: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        flags = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        if nonblocking:
            flags |= fcntl.LOCK_NB
        fcntl.flock(handle.fileno(), flags)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def model_read_lock(model_dir: Path):
    """Hold a shared lock while reading files from model_dir so concurrent pruning cannot remove them."""
    with _file_lock(model_dir.parent / ".models.use.lock", exclusive=False):
        yield


def _prune_stale_models(models_root: Path, keep_name: str):
    if not models_root.is_dir():
        return
    try:
        with _file_lock(models_root / ".models.use.lock", exclusive=True, nonblocking=True):
            for entry in models_root.iterdir():
                if entry.name == keep_name or not entry.name.startswith(f"{MODEL}-"):
                    continue
                if entry.is_dir():
                    shutil.rmtree(entry, ignore_errors=True)
                else:
                    entry.unlink(missing_ok=True)
    except BlockingIOError:
        pass


def _download_verified_wheel(dest: Path) -> Path:
    digest = sha256()
    with urlopen(WHEEL_URL, timeout=300) as response, dest.open("wb") as out:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != WHEEL_SHA256:
        raise ValueError(f"Unexpected SHA-256 for {MODEL} wheel: {digest.hexdigest()}")
    return dest


def _verify_file_sha256(path: Path, expected: str):
    digest = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"Unexpected SHA-256 for {path}: {digest.hexdigest()}")


def load_pytorch_zip_tensors(zip_bytes: bytes) -> dict:
    """Read float/int tensors from a PyTorch ZIP archive without importing torch."""
    import numpy as np

    dtype_map = {
        "FloatStorage": np.float32,
        "HalfStorage": np.float16,
        "DoubleStorage": np.float64,
        "LongStorage": np.int64,
        "IntStorage": np.int32,
        "ByteStorage": np.uint8,
        "BoolStorage": np.bool_,
    }
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    try:
        prefix = next(n[:-len("data.pkl")] for n in zf.namelist() if n.endswith("data.pkl"))
        storages: dict[tuple[str, str], np.ndarray] = {}

        def rebuild_tensor_v2(storage, storage_offset, size, stride, requires_grad, backward_hooks):
            shape = tuple(size)
            if len(shape) == 0:
                if not (0 <= storage_offset < len(storage)):
                    raise ValueError("Scalar tensor offset out of bounds")
                return storage[storage_offset].reshape(()).copy()
            if 0 in shape:
                return np.empty(shape, dtype=storage.dtype)
            if not stride:
                n = math.prod(shape)
                if storage_offset < 0 or storage_offset + n > len(storage):
                    raise ValueError("Tensor slice exceeds storage bounds")
                return storage[storage_offset:storage_offset + n].reshape(shape).copy()
            strides = tuple(stride)
            if len(strides) != len(shape) or any(s < 0 for s in strides):
                raise ValueError(f"Unsupported tensor stride {strides} for shape {shape}")
            max_elem = storage_offset + sum((d - 1) * s for d, s in zip(shape, strides))
            if storage_offset < 0 or max_elem >= len(storage):
                raise ValueError("Strided tensor exceeds storage bounds")
            byte_strides = tuple(s * storage.itemsize for s in strides)
            return np.lib.stride_tricks.as_strided(
                storage[storage_offset:], shape=shape, strides=byte_strides
            ).copy()

        class Unpickler(pickle.Unpickler):
            def find_class(self, module, name):
                if module == "torch._utils" and name == "_rebuild_tensor_v2":
                    return rebuild_tensor_v2
                if module == "torch" and name in dtype_map:
                    return name
                if module == "collections" and name == "OrderedDict":
                    return collections.OrderedDict
                raise pickle.UnpicklingError(f"Unsupported PyTorch state_dict symbol: {module}.{name}")

            def persistent_load(self, saved_id):
                typename, storage_type, key, _location, numel = saved_id
                if typename != "storage":
                    raise pickle.UnpicklingError(f"Unsupported persistent_load type: {typename}")
                cache_key = (storage_type, key)
                if cache_key not in storages:
                    raw = zf.read(f"{prefix}data/{key}")
                    storages[cache_key] = np.frombuffer(raw, dtype=dtype_map[storage_type], count=numel)
                return storages[cache_key]

        with zf.open(f"{prefix}data.pkl") as stream:
            return Unpickler(stream).load()
    finally:
        zf.close()


def _quantize_weight_per_col_i8(w_out_in):
    import numpy as np

    w = w_out_in.T.astype(np.float32, copy=False)
    amax = np.max(np.abs(w), axis=0)
    scale = np.where(amax == 0.0, 1.0, amax / 127.0).astype(np.float32)
    q = np.clip(np.round(w / scale), -127, 127).astype(np.int8)
    return q, scale


def _build_roberta_onnx(state_dict: dict, out_onnx: Path):
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    nodes = []
    inits = []

    def add_init(name: str, arr):
        inits.append(numpy_helper.from_array(arr, name=name))

    word_emb = (
        state_dict["curated_encoder.embeddings.inner.word_embeddings.weight"]
        + state_dict["curated_encoder.embeddings.inner.token_type_embeddings.weight"][0]
    ).astype(np.float16)
    add_init("word_emb", word_emb)
    add_init("pos_emb", state_dict["curated_encoder.embeddings.inner.position_embeddings.weight"].astype(np.float32))
    add_init("emb_ln_w", state_dict["curated_encoder.embeddings.inner.layer_norm.weight"])
    add_init("emb_ln_b", state_dict["curated_encoder.embeddings.inner.layer_norm.bias"])
    add_init("inv_sqrt_d", np.array(1.0 / math.sqrt(HEAD_DIM), dtype=np.float32))
    add_init("sqrt_half", np.array(math.sqrt(0.5), dtype=np.float32))
    add_init("one", np.array(1.0, dtype=np.float32))
    add_init("half", np.array(0.5, dtype=np.float32))
    add_init("bzp_i8", np.array(0, dtype=np.int8))
    add_init("shape_heads", np.array([0, 0, NUM_HEADS, HEAD_DIM], dtype=np.int64))
    add_init("shape_merge", np.array([0, 0, HIDDEN_WIDTH], dtype=np.int64))
    add_init("split_qkv", np.array([HIDDEN_WIDTH, HIDDEN_WIDTH, HIDDEN_WIDTH], dtype=np.int64))

    nodes.extend([
        helper.make_node("Gather", ["word_emb", "input_ids"], ["we_f16"], axis=0),
        helper.make_node("Cast", ["we_f16"], ["we"], to=TensorProto.FLOAT),
        helper.make_node("Gather", ["pos_emb", "position_ids"], ["pe"], axis=0),
        helper.make_node("Add", ["we", "pe"], ["emb_sum"]),
        helper.make_node("LayerNormalization", ["emb_sum", "emb_ln_w", "emb_ln_b"], ["h0"], axis=-1, epsilon=LAYER_NORM_EPS),
    ])

    def add_linear(prefix: str, layer_idx: int, x_name: str, w_key: str, b_key: str, out_name: str):
        add_init(f"{prefix}_b", state_dict[b_key])
        if layer_idx in FP32_LAYERS:
            add_init(f"{prefix}_w", state_dict[w_key].T.astype(np.float32, copy=False))
            nodes.extend([
                helper.make_node("MatMul", [x_name, f"{prefix}_w"], [f"{prefix}_mm"]),
                helper.make_node("Add", [f"{prefix}_mm", f"{prefix}_b"], [out_name]),
            ])
            return
        q, w_scale = _quantize_weight_per_col_i8(state_dict[w_key])
        add_init(f"{prefix}_wq", q)
        add_init(f"{prefix}_ws", w_scale)
        nodes.extend([
            helper.make_node("DynamicQuantizeLinear", [x_name], [f"{prefix}_xq", f"{prefix}_xs", f"{prefix}_xz"]),
            helper.make_node("MatMulInteger", [f"{prefix}_xq", f"{prefix}_wq", f"{prefix}_xz", "bzp_i8"], [f"{prefix}_mi"]),
            helper.make_node("Cast", [f"{prefix}_mi"], [f"{prefix}_mf"], to=TensorProto.FLOAT),
            helper.make_node("Mul", [f"{prefix}_xs", f"{prefix}_ws"], [f"{prefix}_sc"]),
            helper.make_node("Mul", [f"{prefix}_mf", f"{prefix}_sc"], [f"{prefix}_mm"]),
            helper.make_node("Add", [f"{prefix}_mm", f"{prefix}_b"], [out_name]),
        ])

    h = "h0"
    for i in range(NUM_LAYERS):
        p = f"l{i}"
        lp = f"curated_encoder.layers.{i}"
        add_linear(f"{p}_qkv", i, h, f"{lp}.mha.input.weight", f"{lp}.mha.input.bias", f"{p}_qkv")
        nodes.append(helper.make_node("Split", [f"{p}_qkv", "split_qkv"], [f"{p}_q0", f"{p}_k0", f"{p}_v0"], axis=-1))
        for name in ("q", "k", "v"):
            nodes.append(helper.make_node("Reshape", [f"{p}_{name}0", "shape_heads"], [f"{p}_{name}1"]))
            perm = [0, 2, 3, 1] if name == "k" else [0, 2, 1, 3]
            nodes.append(helper.make_node("Transpose", [f"{p}_{name}1"], [f"{p}_{name}"], perm=perm))
        nodes.extend([
            helper.make_node("MatMul", [f"{p}_q", f"{p}_k"], [f"{p}_sc0"]),
            helper.make_node("Mul", [f"{p}_sc0", "inv_sqrt_d"], [f"{p}_sc1"]),
            helper.make_node("Add", [f"{p}_sc1", "attn_mask"], [f"{p}_sc2"]),
            helper.make_node("Softmax", [f"{p}_sc2"], [f"{p}_aw"], axis=-1),
            helper.make_node("MatMul", [f"{p}_aw", f"{p}_v"], [f"{p}_av0"]),
            helper.make_node("Transpose", [f"{p}_av0"], [f"{p}_av1"], perm=[0, 2, 1, 3]),
            helper.make_node("Reshape", [f"{p}_av1", "shape_merge"], [f"{p}_av"]),
        ])
        add_linear(f"{p}_ao", i, f"{p}_av", f"{lp}.mha.output.weight", f"{lp}.mha.output.bias", f"{p}_ao")
        nodes.append(helper.make_node("Add", [h, f"{p}_ao"], [f"{p}_ar"]))
        add_init(f"{p}_ln1_w", state_dict[f"{lp}.attn_output_layernorm.weight"])
        add_init(f"{p}_ln1_b", state_dict[f"{lp}.attn_output_layernorm.bias"])
        nodes.append(
            helper.make_node("LayerNormalization", [f"{p}_ar", f"{p}_ln1_w", f"{p}_ln1_b"], [f"{p}_h1"], axis=-1, epsilon=LAYER_NORM_EPS)
        )
        add_linear(f"{p}_ff1", i, f"{p}_h1", f"{lp}.ffn.intermediate.weight", f"{lp}.ffn.intermediate.bias", f"{p}_ff1")
        nodes.extend([
            helper.make_node("Mul", [f"{p}_ff1", "sqrt_half"], [f"{p}_g0"]),
            helper.make_node("Erf", [f"{p}_g0"], [f"{p}_g1"]),
            helper.make_node("Add", [f"{p}_g1", "one"], [f"{p}_g2"]),
            helper.make_node("Mul", [f"{p}_ff1", f"{p}_g2"], [f"{p}_g3"]),
            helper.make_node("Mul", [f"{p}_g3", "half"], [f"{p}_g"]),
        ])
        add_linear(f"{p}_ff2", i, f"{p}_g", f"{lp}.ffn.output.weight", f"{lp}.ffn.output.bias", f"{p}_ff2")
        nodes.append(helper.make_node("Add", [f"{p}_h1", f"{p}_ff2"], [f"{p}_fr"]))
        add_init(f"{p}_ln2_w", state_dict[f"{lp}.ffn_output_layernorm.weight"])
        add_init(f"{p}_ln2_b", state_dict[f"{lp}.ffn_output_layernorm.bias"])
        nxt = "last_hidden_state" if i == NUM_LAYERS - 1 else f"h{i + 1}"
        nodes.append(
            helper.make_node("LayerNormalization", [f"{p}_fr", f"{p}_ln2_w", f"{p}_ln2_b"], [nxt], axis=-1, epsilon=LAYER_NORM_EPS)
        )
        h = nxt

    graph = helper.make_graph(
        nodes,
        "roberta_base_int8",
        [
            helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["batch", "seq"]),
            helper.make_tensor_value_info("position_ids", TensorProto.INT64, ["batch", "seq"]),
            helper.make_tensor_value_info("attn_mask", TensorProto.FLOAT, ["batch", 1, 1, "seq"]),
        ],
        [helper.make_tensor_value_info("last_hidden_state", TensorProto.FLOAT, ["batch", "seq", HIDDEN_WIDTH])],
        initializer=inits,
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    onnx.save_model(
        model,
        str(out_onnx),
        save_as_external_data=True,
        all_tensors_to_one_file=True,
        location=out_onnx.name + ".data",
        size_threshold=1024,
    )


def _extract_model_from_wheel(wheel_path: Path, staging: Path):
    import srsly

    inner_prefix = f"{MODEL}/{MODEL}-{MODEL_VERSION}/"
    trf_member = inner_prefix + "transformer/model"
    with zipfile.ZipFile(wheel_path) as zf:
        for name in zf.namelist():
            if not name.startswith(inner_prefix) or name.endswith("/"):
                continue
            rel = name[len(inner_prefix):]
            if not any(rel == p or rel.startswith(p) for p in _SPACY_KEEP_PREFIXES):
                continue
            dest = staging / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as src, dest.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        raw_trf = zf.read(trf_member)

    packed = srsly.msgpack_loads(raw_trf)
    del raw_trf
    bbpe_bytes = next(
        a["byte_bpe_processor"] for a in packed["attrs"] if isinstance(a, dict) and "byte_bpe_processor" in a
    )
    (staging / "bbpe.msgpack").write_bytes(bbpe_bytes)
    shim = srsly.msgpack_loads(packed["shims"][6][0])
    del packed
    state_dict = load_pytorch_zip_tensors(shim["state"])
    del shim
    _build_roberta_onnx(state_dict, staging / "roberta.onnx")
    (staging / ".ready").write_text(f"{WHEEL_SHA256}\n", encoding="utf-8")


def _build_model_cache(target: Path, wheel_path: Path | None = None):
    models_root = target.parent
    staging: Path | None = Path(tempfile.mkdtemp(prefix=f".{target.name}-", dir=models_root))
    downloaded: Path | None = None
    try:
        override = wheel_path or (Path(p) if (p := os.environ.get("CLARITY_TRF_WHEEL")) else None)
        if override is not None:
            _verify_file_sha256(override, WHEEL_SHA256)
            src_wheel = override
        else:
            with tempfile.NamedTemporaryFile(dir=models_root, prefix=".wheel-", suffix=".whl", delete=False) as tmp:
                downloaded = Path(tmp.name)
            src_wheel = _download_verified_wheel(downloaded)
        _extract_model_from_wheel(src_wheel, staging)
        if target.exists():
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        staging.replace(target)
        staging = None
    finally:
        if staging is not None and staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if downloaded is not None:
            downloaded.unlink(missing_ok=True)
    _prune_stale_models(models_root, target.name)


def ensure_model_cache(cache_root: Path | None = None, wheel_path: Path | None = None) -> Path:
    target = model_cache_dir(cache_root)
    if _is_model_cache_complete(target):
        return target
    models_root = target.parent
    models_root.mkdir(parents=True, exist_ok=True)
    with _file_lock(models_root / ".models.build.lock", exclusive=True):
        if not _is_model_cache_complete(target):
            _build_model_cache(target, wheel_path)
    return target


@contextmanager
def locked_model_dir(cache_root: Path | None = None, wheel_path: Path | None = None):
    """Ensure the model cache exists and hold a shared read lock across its entire load window."""
    target = model_cache_dir(cache_root)
    models_root = target.parent
    models_root.mkdir(parents=True, exist_ok=True)
    use_lock = models_root / ".models.use.lock"
    with _file_lock(use_lock, exclusive=False):
        if _is_model_cache_complete(target):
            yield target
            return
    with _file_lock(models_root / ".models.build.lock", exclusive=True):
        if not _is_model_cache_complete(target):
            _build_model_cache(target, wheel_path)
        with _file_lock(use_lock, exclusive=False):
            yield target


@dataclass
class TransformerRuntime:
    session: object
    bbp: object
    bos_id: int
    eos_id: int


def preload_runtime_imports():
    """Import numpy/onnxruntime/tokenizers on the main thread before worker threads run."""
    import onnxruntime  # noqa: F401
    import curated_tokenizers  # noqa: F401
    import srsly  # noqa: F401


def load_transformer_runtime(model_dir: Path) -> TransformerRuntime:
    import onnxruntime as ort
    from curated_tokenizers import ByteBPEProcessor
    import srsly

    with model_read_lock(model_dir):
        bbpe_data = srsly.msgpack_loads((model_dir / "bbpe.msgpack").read_bytes())
        bbp = ByteBPEProcessor(bbpe_data["vocab"], bbpe_data["merges"])
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        opts.intra_op_num_threads = min(MAX_INTRA_OP_THREADS, os.cpu_count() or 1)
        opts.inter_op_num_threads = 1
        opts.enable_cpu_mem_arena = False
        session = ort.InferenceSession(
            str(model_dir / "roberta.onnx"),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
    return TransformerRuntime(
        session=session,
        bbp=bbp,
        bos_id=bbp.piece_to_id("<s>"),
        eos_id=bbp.piece_to_id("</s>"),
    )


def strided_piece_spans(pieces: list[int], window: int = WINDOW, stride: int = STRIDE) -> list[list[int]]:
    if not pieces:
        return []
    return [pieces[i:i + window] for i in range(0, len(pieces), stride)]


def merge_strided_outputs(span_outs: list, total_pieces: int, window: int = WINDOW, stride: int = STRIDE):
    import numpy as np

    if not span_outs:
        return np.zeros((0, HIDDEN_WIDTH), dtype=np.float32)
    overlap = window - stride
    if overlap > 0:
        for i in range(1, len(span_outs)):
            ov = min(overlap, span_outs[i].shape[0], span_outs[i - 1].shape[0])
            avg = (span_outs[i - 1][-ov:] + span_outs[i][:ov]) * 0.5
            span_outs[i - 1][-ov:] = avg
            span_outs[i][:ov] = avg
    chunks = []
    rem = total_pieces
    for arr in span_outs:
        take = min(stride, rem)
        chunks.append(arr[:take])
        rem -= take
    return np.concatenate(chunks, axis=0)


class _DocTransformerOutput:
    __slots__ = ("all_outputs", "last_layer_only")

    def __init__(self, ragged):
        self.all_outputs = [ragged]
        self.last_layer_only = True

    @property
    def last_hidden_layer_state(self):
        return self.all_outputs[-1]


class _DummyListenerState:
    pass


class _OnnxTransformerPipe:
    def __init__(self):
        self.runtime: TransformerRuntime | None = None

    def bind(self, runtime: TransformerRuntime):
        self.runtime = runtime

    def _run_spans(self, all_spans: list[list[int]]):
        import numpy as np

        rt = self.runtime
        assert rt is not None
        outputs = []
        # Run one unpadded span at a time so DynamicQuantizeLinear scales never vary with batch padding.
        for span in all_spans:
            batch = np.asarray([span], dtype=np.int64)
            pos_ids = np.arange(PAD_ID + 1, PAD_ID + 1 + len(span), dtype=np.int64)[None, :]
            attn_mask = np.zeros((1, 1, 1, len(span)), dtype=np.float32)
            hidden = rt.session.run(
                None,
                {"input_ids": batch, "position_ids": pos_ids, "attn_mask": attn_mask},
            )[0]
            outputs.append(hidden[0].copy())
        return outputs

    def _annotate_batch(self, docs):
        import numpy as np
        from thinc.api import Ragged

        rt = self.runtime
        assert rt is not None
        bbp, bos_id, eos_id = rt.bbp, rt.bos_id, rt.eos_id
        all_spans: list[list[int]] = []
        meta = []
        for doc in docs:
            pieces = [bos_id]
            lens = [1]
            for idx, token in enumerate(doc):
                if token.is_space:
                    ids = []
                else:
                    text = (doc[idx - 1].whitespace_ + token.text) if idx > 0 else token.text
                    ids = bbp.encode_as_ids(text)
                pieces.extend(ids)
                lens.append(len(ids))
            pieces.append(eos_id)
            lens.append(1)
            spans = strided_piece_spans(pieces)
            span_start = len(all_spans)
            all_spans.extend(spans)
            meta.append((doc, len(pieces), lens, span_start, len(spans)))

        span_outs = self._run_spans(all_spans) if all_spans else []
        for doc, total_pieces, lens, span_start, n_spans in meta:
            full = merge_strided_outputs(span_outs[span_start:span_start + n_spans], total_pieces)
            doc._.trf_data = _DocTransformerOutput(Ragged(full[1:-1], np.asarray(lens[1:-1], dtype="i")))

    def __call__(self, doc):
        self._annotate_batch([doc])
        return doc

    def pipe(self, stream, *, batch_size=8):
        batch = []
        for doc in stream:
            batch.append(doc)
            if len(batch) >= batch_size:
                self._annotate_batch(batch)
                yield from batch
                batch = []
        if batch:
            self._annotate_batch(batch)
            yield from batch


def _register_spacy_components():
    import spacy
    from spacy.language import Language
    from spacy.tokens import Doc
    from thinc.api import Model, deserialize_attr

    if not Doc.has_extension("trf_data"):
        Doc.set_extension("trf_data", default=None)

    if _DummyListenerState not in deserialize_attr.registry:
        @deserialize_attr.register(_DummyListenerState)
        def _deser_state(_, value, name, model):
            return _DummyListenerState()

    listener_name = "spacy-curated-transformers.LastTransformerLayerListener.v1"
    if listener_name not in spacy.registry.architectures:
        @spacy.registry.architectures.register(listener_name)
        def _listener(width, pooling, upstream="*", grad_factor=1.0):
            def ragged_fwd(model, docs, is_train):
                pool = model.layers[0]
                out = []
                for d in docs:
                    ragged = d._.trf_data.last_hidden_layer_state
                    if ragged.dataXd.shape[0] == 0:
                        out.append(model.ops.alloc2f(len(d), width))
                    else:
                        out.append(pool.predict(ragged))
                return out, lambda dY: []

            wrapper = Model("with_ragged_last_layer", forward=ragged_fwd, layers=[pooling])

            def fwd(model, docs, is_train):
                return model.layers[0].predict(docs), lambda dY: []

            return Model(
                "last_transformer_layer_listener",
                forward=fwd,
                dims={"nO": width},
                layers=[wrapper],
                attrs={"_state": _DummyListenerState()},
            )

    if not Language.has_factory("onnx_transformer"):
        @Language.factory("onnx_transformer")
        def _make_onnx_trf(nlp, name):
            return _OnnxTransformerPipe()


def _load_spacy_from_dir(model_dir: Path):
    import spacy

    _register_spacy_components()
    cfg = spacy.util.load_config(model_dir / "config.cfg", interpolate=True)
    cfg["nlp"]["pipeline"] = ["onnx_transformer", "tagger", "parser", "attribute_ruler", "lemmatizer"]
    cfg["components"] = {
        k: v for k, v in cfg["components"].items() if k in {"tagger", "parser", "attribute_ruler", "lemmatizer"}
    }
    cfg["components"]["onnx_transformer"] = {"factory": "onnx_transformer"}
    cfg["initialize"]["components"] = {}
    nlp = spacy.util.load_model_from_config(cfg)
    nlp.from_disk(model_dir, exclude=["transformer", "ner"])
    nlp.meta = json.loads((model_dir / "meta.json").read_text(encoding="utf-8"))
    return nlp


def load_parser(
    cache_root: Path | None = None,
    runtime: TransformerRuntime | None = None,
    runtime_future=None,
    model_dir: Path | None = None,
):
    if model_dir is not None:
        nlp = _load_spacy_from_dir(model_dir)
        trf_runtime = (
            runtime if runtime is not None
            else runtime_future.result() if runtime_future is not None
            else load_transformer_runtime(model_dir)
        )
        nlp.get_pipe("onnx_transformer").bind(trf_runtime)
        return nlp
    with locked_model_dir(cache_root) as locked_dir:
        nlp = _load_spacy_from_dir(locked_dir)
        trf_runtime = (
            runtime if runtime is not None
            else runtime_future.result() if runtime_future is not None
            else load_transformer_runtime(locked_dir)
        )
    nlp.get_pipe("onnx_transformer").bind(trf_runtime)
    return nlp
