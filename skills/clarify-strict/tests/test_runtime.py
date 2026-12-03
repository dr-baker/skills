import collections
import gzip
import io
import json
import os
from pathlib import Path
import pickle
import sys
import tempfile
import unittest
import zipfile

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from parser_runtime import (
    BACKEND_NAME,
    HIDDEN_WIDTH,
    STRIDE,
    WINDOW,
    _default_cache_root,
    _is_model_cache_complete,
    _prune_stale_models,
    load_parser,
    load_pytorch_zip_tensors,
    merge_strided_outputs,
    model_read_lock,
    strided_piece_spans,
)
from reference import INDEX, Reference, _cache_dir
import web_pairs


def _make_fake_pytorch_zip(tensors: dict[str, tuple[np.ndarray, tuple[int, ...], tuple[int, ...]] | np.ndarray]) -> bytes:
    """Build a minimal PyTorch ZIP archive for testing the zero-torch reader."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        records = collections.OrderedDict()
        for idx, (name, item) in enumerate(tensors.items()):
            if isinstance(item, tuple):
                arr, shape, stride = item
            else:
                arr = item
                shape, stride = arr.shape, ()
            arr = np.ascontiguousarray(arr)
            key = str(idx)
            zf.writestr(f"archive/data/{key}", arr.tobytes())
            storage_type = "FloatStorage" if arr.dtype == np.float32 else "LongStorage"
            records[name] = (storage_type, key, arr.size, shape, stride)

        class _Pickler(pickle._Pickler):
            def persistent_id(self, obj):
                if isinstance(obj, tuple) and len(obj) == 4 and obj[0] == "__storage__":
                    return ("storage", obj[1], obj[2], "cpu", obj[3])
                return None

            def save_global(self, obj, name=None):
                if obj is _FakeTorchRebuild:
                    self.write(b"ctorch._utils\n_rebuild_tensor_v2\n")
                    return
                super().save_global(obj, name)

        class _Rebuild:
            def __init__(self, storage_type, key, numel, shape, stride):
                self._args = (("__storage__", storage_type, key, numel), 0, shape, stride, False, collections.OrderedDict())

            def __reduce__(self):
                return (_FakeTorchRebuild, self._args)

        class _FakeTorchRebuild:
            pass

        pkl_buf = io.BytesIO()
        payload = collections.OrderedDict(
            (name, _Rebuild(stype, key, numel, shape, stride))
            for name, (stype, key, numel, shape, stride) in records.items()
        )
        _Pickler(pkl_buf, protocol=2).dump(payload)
        zf.writestr("archive/data.pkl", pkl_buf.getvalue())
    return buf.getvalue()


class ReferenceSqliteCache(unittest.TestCase):
    def test_sqlite_cache_matches_gzip_json_and_prunes_stale_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp)
            stale = cache_dir / "reference-v0-deadbeef.sqlite"
            stale.write_text("stale", encoding="utf-8")
            with Reference(cache_dir=cache_dir) as ref:
                self.assertFalse(stale.exists())
                dbs = list(cache_dir.glob("reference-*.sqlite"))
                self.assertEqual(len(dbs), 1)
                with gzip.open(INDEX, "rt", encoding="utf-8") as f:
                    raw = json.load(f)
                self.assertEqual(ref.total, sum(raw["corpus_tokens"].values()))
                for word in ("the", "engineer", "coroutine", "nonexistentwordxyz"):
                    self.assertEqual(ref._get_uni(word), raw["uni"].get(word, 0))
                    self.assertEqual(ref._get_noun_type(word), raw["noun_types"].get(word, ""))
                    expected_vf = tuple(raw["verb_frames"][word]) if word in raw["verb_frames"] else None
                    self.assertEqual(ref._get_verb_frames(word), expected_vf)
                for pair in ("the engineer", "coroutine object", "of the", "zzz yyy"):
                    self.assertEqual(ref._get_bi(pair), raw["bi"].get(pair, 0))
                    self.assertEqual(ref._get_technical(pair), raw["technical"].get(pair, 0))
                sample_ctx = next(iter(raw["contexts"]))
                self.assertEqual(ref._get_context(sample_ctx), tuple(raw["contexts"][sample_ctx]))
                sample_tri = next(iter(raw["tri"]))
                self.assertEqual(ref._get_tri(sample_tri), raw["tri"][sample_tri])

    def test_web_pairs_missing_file_returns_empty_store(self):
        orig = web_pairs.CACHE
        try:
            with tempfile.TemporaryDirectory() as tmp:
                web_pairs.CACHE = Path(tmp) / "missing.txt"
                store = web_pairs.load_web_pairs()
                self.assertFalse(store)
                self.assertEqual(len(store), 0)
                self.assertNotIn("of the", store)
                store.close()
        finally:
            web_pairs.CACHE = orig

    def test_cache_paths_with_uri_special_chars_and_empty_xdg(self):
        with tempfile.TemporaryDirectory() as tmp:
            tricky = Path(tmp) / "cache?mode=rw#frag"
            with Reference(cache_dir=tricky) as ref:
                self.assertGreater(ref._get_uni("the"), 0)
        orig_xdg = os.environ.get("XDG_CACHE_HOME")
        try:
            os.environ["XDG_CACHE_HOME"] = ""
            expected = Path.home() / ".cache" / "clarity-review"
            self.assertEqual(_default_cache_root(), expected)
            self.assertEqual(_cache_dir(), expected)
            self.assertEqual(web_pairs._default_cache_path(), expected / "count_2w.txt")
        finally:
            if orig_xdg is None:
                os.environ.pop("XDG_CACHE_HOME", None)
            else:
                os.environ["XDG_CACHE_HOME"] = orig_xdg

    def test_web_pairs_rejects_tampered_file_even_with_preserved_size_and_mtime(self):
        orig_cache, orig_digest = web_pairs.CACHE, web_pairs.DIGEST
        try:
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp) / "count_2w.txt"
                good = b"of the\t100\nin the\t50\n"
                src.write_bytes(good)
                from hashlib import sha256
                web_pairs.CACHE = src
                web_pairs.DIGEST = sha256(good).hexdigest()
                store = web_pairs.load_web_pairs()
                self.assertIn("of the", store)
                store.close()
                st = src.stat()
                tampered = b"xx the\t100\nin the\t50\n"
                self.assertEqual(len(tampered), len(good))
                src.write_bytes(tampered)
                os.utime(src, ns=(st.st_atime_ns, st.st_mtime_ns))
                with self.assertRaisesRegex(ValueError, "Unexpected web bigram file"):
                    web_pairs.load_web_pairs()
        finally:
            web_pairs.CACHE, web_pairs.DIGEST = orig_cache, orig_digest

    def test_reference_closes_sqlite_when_web_pairs_fails_during_init(self):
        import sqlite3
        import reference as ref_mod

        orig_cache = web_pairs.CACHE
        orig_open = ref_mod._open_reference_conn
        opened = []

        def tracked_open(index_path, cache_dir=None):
            conn = orig_open(index_path, cache_dir)
            opened.append(conn)
            return conn

        try:
            with tempfile.TemporaryDirectory() as tmp:
                bad = Path(tmp) / "count_2w.txt"
                bad.write_bytes(b"corrupted")
                web_pairs.CACHE = bad
                ref_mod._open_reference_conn = tracked_open
                with self.assertRaises(ValueError):
                    Reference(cache_dir=Path(tmp))
                self.assertEqual(len(opened), 1)
                with self.assertRaises(sqlite3.ProgrammingError):
                    opened[0].execute("SELECT 1")
        finally:
            web_pairs.CACHE = orig_cache
            ref_mod._open_reference_conn = orig_open


class OnnxParserRuntime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nlp = load_parser()

    def test_torch_is_never_imported(self):
        self.assertNotIn("torch", sys.modules)

    def test_strided_span_overlap_averaging_edge_lengths(self):
        for n in (0, 10, STRIDE, STRIDE + 16, WINDOW, WINDOW + 6, 260):
            with self.subTest(n=n):
                pieces = list(range(n))
                spans = strided_piece_spans(pieces)
                # Fill span i with constant value (i + 1) to verify 50/50 overlap averaging.
                span_outs = [np.full((len(s), HIDDEN_WIDTH), float(i + 1), dtype=np.float32)
                             for i, s in enumerate(spans)]
                merged = merge_strided_outputs(span_outs, n)
                self.assertEqual(merged.shape, (n, HIDDEN_WIDTH))
                if n > STRIDE:
                    ov = min(WINDOW - STRIDE, n - STRIDE)
                    # Region [STRIDE - ov : STRIDE] was overlapped between span 0 (1.0) and span 1 (2.0).
                    # Wait: span 1 starts at STRIDE, so positions [STRIDE : STRIDE + ov] are averaged!
                    np.testing.assert_allclose(merged[STRIDE:STRIDE + ov], 1.5)

    def test_pure_python_pytorch_zip_reader_contiguous_and_strided(self):
        w = np.arange(12, dtype=np.float32).reshape(3, 4)
        ids = np.array([1, 2, 3], dtype=np.int64)
        # Transposed view of (3, 4) has shape (4, 3) and element strides (1, 4).
        blob = _make_fake_pytorch_zip({"w": w, "ids": ids, "w_t": (w, (4, 3), (1, 4))})
        loaded = load_pytorch_zip_tensors(blob)
        np.testing.assert_array_equal(loaded["w"], w)
        np.testing.assert_array_equal(loaded["ids"], ids)
        np.testing.assert_array_equal(loaded["w_t"], w.T)

    def test_model_cache_completeness_and_prune_respects_active_reader(self):
        from parser_runtime import _REQUIRED_MODEL_FILES

        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp) / "models"
            old_dir = models / "en_core_web_trf-3.8.0-onnx-int8-v1"
            new_dir = models / "en_core_web_trf-3.8.0-onnx-int8-v2"
            for rel in _REQUIRED_MODEL_FILES:
                p = old_dir / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("ok", encoding="utf-8")
            new_dir.mkdir(parents=True)
            self.assertTrue(_is_model_cache_complete(old_dir))
            (old_dir / "tokenizer").unlink()
            self.assertFalse(_is_model_cache_complete(old_dir))
            with model_read_lock(old_dir):
                _prune_stale_models(models, new_dir.name)
                self.assertTrue(old_dir.exists())
            _prune_stale_models(models, new_dir.name)
            self.assertFalse(old_dir.exists())

    def test_empty_and_whitespace_docs_and_pipe_parity(self):
        for text in ("", "   ", "\n\t  "):
            doc = self.nlp(text)
            self.assertEqual(doc.text, text)
        blocks = [
            "The key the clerk the agency hired misplaced may open unit 4.",
            "The data retention policy expires May 4.",
            "I saw the engineer with the telescope.",
        ]
        single = [self.nlp(b) for b in blocks]
        piped = list(self.nlp.pipe(blocks))
        for a, b in zip(single, piped):
            self.assertEqual([(t.text, t.pos_, t.dep_, t.head.i, t.lemma_) for t in a],
                             [(t.text, t.pos_, t.dep_, t.head.i, t.lemma_) for t in b])

    def test_scan_reports_onnx_backend(self):
        from scan import scan

        result = scan("I saw the engineer with the telescope.", use_links=False)
        self.assertEqual(result["method"]["backend"], BACKEND_NAME)

    def test_launcher_handles_stale_lock_directory(self):
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            stale_dir = Path(tmp) / "clarity-review" / ".venv-sync.lock"
            stale_dir.mkdir(parents=True)
            env = {**os.environ, "XDG_CACHE_HOME": tmp}
            res = subprocess.run(
                [str(SCRIPTS / "review"), "--help"],
                env=env, capture_output=True, text=True, timeout=60, check=True,
            )
            self.assertIn("Scan English prose locally", res.stdout)
            self.assertFalse(stale_dir.exists())


if __name__ == "__main__":
    unittest.main()
