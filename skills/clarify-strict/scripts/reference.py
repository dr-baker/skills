"""Deterministic English corpus and dictionary lookups for the clarity inventory."""
from contextlib import contextmanager
import fcntl
import gzip
from hashlib import sha256
import json
from math import log2
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from web_pairs import load_web_pairs

INDEX = Path(__file__).resolve().parents[1] / "references" / "english.json.gz"
SCHEMA_VERSION = "v1"
# Examples from the paper/rubric supplement omissions in the reference lexicons.
DENOMINAL_EXAMPLES = {"calendar", "email", "footnote"}
ANIMATE_EXAMPLES = {"bite", "eat", "swallow"}
TRIGRAM_BITS = 12
UNSEEN_PAIR = "Pair unseen in the general reference."

_FLAG_LISTED = 1
_FLAG_GLOSS = 2


def flag(kind, first, last, evidence):
    return kind, min(first.idx, last.idx), max(first.idx + len(first), last.idx + len(last)), evidence


def _cache_dir() -> Path:
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "clarity-review"


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def _prune_stale(directory: Path, keep_name: str):
    try:
        with _file_lock(directory / ".reference.use.lock", exclusive=True, nonblocking=True):
            for old in directory.glob("reference-*.sqlite*"):
                if old.name != keep_name:
                    try:
                        old.unlink()
                    except OSError:
                        pass
    except BlockingIOError:
        pass


def _build_reference_db(index_path: Path, db_path: Path, digest: str):
    with gzip.open(index_path, "rt", encoding="utf-8") as file:
        data = json.load(file)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with NamedTemporaryFile(dir=db_path.parent, prefix=".reference-", suffix=".sqlite", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        conn = sqlite3.connect(tmp_path)
        try:
            conn.execute("PRAGMA journal_mode=OFF")
            conn.execute("PRAGMA synchronous=OFF")
            conn.executescript(
                """
                CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT) WITHOUT ROWID;
                CREATE TABLE uni (w TEXT PRIMARY KEY, n INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE bi (p TEXT PRIMARY KEY, n INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE tri (t TEXT PRIMARY KEY, n INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE contexts (p TEXT PRIMARY KEY, n INTEGER NOT NULL, types INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE continuations (w TEXT PRIMARY KEY, n INTEGER NOT NULL, types INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE technical (p TEXT PRIMARY KEY, n INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE noun_types (w TEXT PRIMARY KEY, kind TEXT NOT NULL) WITHOUT ROWID;
                CREATE TABLE verb_frames (w TEXT PRIMARY KEY, person INTEGER NOT NULL, total INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE noun_dominant (w TEXT PRIMARY KEY, nouns INTEGER NOT NULL, verbs INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE word_flags (w TEXT PRIMARY KEY, mask INTEGER NOT NULL) WITHOUT ROWID;
                """
            )
            conn.executemany(
                "INSERT INTO meta (k, v) VALUES (?, ?)",
                [
                    ("digest", digest),
                    ("corpus_tokens", json.dumps(data["corpus_tokens"], ensure_ascii=False)),
                    ("minimum_history", str(data["minimum_history"])),
                    ("technical_tokens", str(data["technical_tokens"])),
                ],
            )
            conn.executemany("INSERT INTO uni (w, n) VALUES (?, ?)", data["uni"].items())
            conn.executemany("INSERT INTO bi (p, n) VALUES (?, ?)", data["bi"].items())
            conn.executemany("INSERT INTO tri (t, n) VALUES (?, ?)", data["tri"].items())
            conn.executemany(
                "INSERT INTO contexts (p, n, types) VALUES (?, ?, ?)",
                ((k, v[0], v[1]) for k, v in data["contexts"].items()),
            )
            conn.executemany(
                "INSERT INTO continuations (w, n, types) VALUES (?, ?, ?)",
                ((k, v[0], v[1]) for k, v in data["continuations"].items()),
            )
            conn.executemany("INSERT INTO technical (p, n) VALUES (?, ?)", data["technical"].items())
            conn.executemany("INSERT INTO noun_types (w, kind) VALUES (?, ?)", data["noun_types"].items())
            conn.executemany(
                "INSERT INTO verb_frames (w, person, total) VALUES (?, ?, ?)",
                ((k, v[0], v[1]) for k, v in data["verb_frames"].items()),
            )
            conn.executemany(
                "INSERT INTO noun_dominant (w, nouns, verbs) VALUES (?, ?, ?)",
                ((k, v[0], v[1]) for k, v in data["noun_dominant"].items()),
            )
            masks: dict[str, int] = {}
            for w in data["listed"]:
                masks[w] = masks.get(w, 0) | _FLAG_LISTED
            for w in data["noun_in_gloss"]:
                masks[w] = masks.get(w, 0) | _FLAG_GLOSS
            conn.executemany("INSERT INTO word_flags (w, mask) VALUES (?, ?)", masks.items())
            conn.commit()
        finally:
            conn.close()
        tmp_path.replace(db_path)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    _prune_stale(db_path.parent, db_path.name)


def _open_reference_conn(index_path: Path, cache_dir: Path | None = None) -> sqlite3.Connection:
    digest = _file_sha256(index_path)
    target_dir = cache_dir if cache_dir is not None else _cache_dir()
    db_path = target_dir / f"reference-{SCHEMA_VERSION}-{digest[:16]}.sqlite"
    use_lock = target_dir / ".reference.use.lock"

    def try_open() -> sqlite3.Connection | None:
        if not db_path.is_file():
            return None
        uri = f"{db_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            row = conn.execute("SELECT v FROM meta WHERE k = 'digest'").fetchone()
            if row and row[0] == digest:
                return conn
        except sqlite3.Error:
            pass
        conn.close()
        return None

    with _file_lock(use_lock, exclusive=False):
        conn = try_open()
        if conn is not None:
            return conn
    with _file_lock(target_dir / ".reference.build.lock", exclusive=True):
        with _file_lock(use_lock, exclusive=False):
            conn = try_open()
            if conn is not None:
                return conn
        _build_reference_db(index_path, db_path, digest)
        with _file_lock(use_lock, exclusive=False):
            conn = try_open()
            if conn is not None:
                return conn
    raise ValueError("Failed to open built English reference cache.")


class Reference:
    def __init__(self, index_path: Path = INDEX, cache_dir: Path | None = None):
        self._conn = None
        self.web_attested = None
        try:
            self._conn = _open_reference_conn(index_path, cache_dir)
            meta = dict(self._conn.execute("SELECT k, v FROM meta").fetchall())
            corpus_tokens = json.loads(meta["corpus_tokens"])
            minimum_history = int(meta["minimum_history"])
            technical_tokens = int(meta["technical_tokens"])
            self.web_attested = load_web_pairs()
        except BaseException:
            self.close()
            raise
        self.total = sum(corpus_tokens.values())
        self._uni: dict[str, int] = {}
        self._bi: dict[str, int] = {}
        self._tri: dict[str, int] = {}
        self._contexts: dict[str, tuple[int, int] | None] = {}
        self._continuations: dict[str, tuple[int, int] | None] = {}
        self._technical: dict[str, int] = {}
        self._noun_types: dict[str, str] = {}
        self._verb_frames: dict[str, tuple[int, int] | None] = {}
        self._noun_dominant: dict[str, tuple[int, int] | None] = {}
        self._word_flags: dict[str, int] = {}
        self.description = {
            "corpus_tokens": corpus_tokens,
            "bigram": "All adjacent alphabetic pairs with zero observations, including out-of-vocabulary words.",
            "trigram": f"At least {TRIGRAM_BITS} bits (interpolated counts), "
                       f"at least {minimum_history} observed continuations of the two-word history.",
            "technical_attestation": f"Python 3.12.10 docs ({technical_tokens:,} alphabetic tokens).",
            "web_attestation": "Norvig frequent web bigrams (pinned)" if self.web_attested else "not installed",
            "pair_priority": "Background if attested in a secondary source or either component is absent from the general sample.",
            "lexicons": "Princeton WordNet 3.0 and Noun2Verb adult English (2020).",
        }

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        if self.web_attested is not None and hasattr(self.web_attested, "close"):
            self.web_attested.close()
            self.web_attested = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _get_uni(self, word: str) -> int:
        val = self._uni.get(word)
        if val is None:
            row = self._conn.execute("SELECT n FROM uni WHERE w = ?", (word,)).fetchone()
            val = row[0] if row else 0
            self._uni[word] = val
        return val

    def _get_bi(self, pair: str) -> int:
        val = self._bi.get(pair)
        if val is None:
            row = self._conn.execute("SELECT n FROM bi WHERE p = ?", (pair,)).fetchone()
            val = row[0] if row else 0
            self._bi[pair] = val
        return val

    def _get_tri(self, triple: str) -> int:
        val = self._tri.get(triple)
        if val is None:
            row = self._conn.execute("SELECT n FROM tri WHERE t = ?", (triple,)).fetchone()
            val = row[0] if row else 0
            self._tri[triple] = val
        return val

    def _get_context(self, prefix: str) -> tuple[int, int] | None:
        if prefix not in self._contexts:
            row = self._conn.execute("SELECT n, types FROM contexts WHERE p = ?", (prefix,)).fetchone()
            self._contexts[prefix] = (row[0], row[1]) if row else None
        return self._contexts[prefix]

    def _get_continuation(self, word: str) -> tuple[int, int] | None:
        if word not in self._continuations:
            row = self._conn.execute("SELECT n, types FROM continuations WHERE w = ?", (word,)).fetchone()
            self._continuations[word] = (row[0], row[1]) if row else None
        return self._continuations[word]

    def _get_technical(self, pair: str) -> int:
        val = self._technical.get(pair)
        if val is None:
            row = self._conn.execute("SELECT n FROM technical WHERE p = ?", (pair,)).fetchone()
            val = row[0] if row else 0
            self._technical[pair] = val
        return val

    def _get_noun_type(self, word: str) -> str:
        val = self._noun_types.get(word)
        if val is None:
            row = self._conn.execute("SELECT kind FROM noun_types WHERE w = ?", (word,)).fetchone()
            val = row[0] if row else ""
            self._noun_types[word] = val
        return val

    def _get_verb_frames(self, word: str) -> tuple[int, int] | None:
        if word not in self._verb_frames:
            row = self._conn.execute("SELECT person, total FROM verb_frames WHERE w = ?", (word,)).fetchone()
            self._verb_frames[word] = (row[0], row[1]) if row else None
        return self._verb_frames[word]

    def _get_noun_dominant(self, word: str) -> tuple[int, int] | None:
        if word not in self._noun_dominant:
            row = self._conn.execute("SELECT nouns, verbs FROM noun_dominant WHERE w = ?", (word,)).fetchone()
            self._noun_dominant[word] = (row[0], row[1]) if row else None
        return self._noun_dominant[word]

    def _get_word_flags(self, word: str) -> int:
        val = self._word_flags.get(word)
        if val is None:
            row = self._conn.execute("SELECT mask FROM word_flags WHERE w = ?", (word,)).fetchone()
            val = row[0] if row else 0
            self._word_flags[word] = val
        return val

    def pair_background(self, words):
        if len(words) != 2:
            return ""
        words = [w.casefold() for w in words]
        pair = " ".join(words)
        sources = []
        if self._get_technical(pair):
            sources.append("Python documentation")
        if pair in self.web_attested:
            sources.append("Norvig’s frequent web bigrams")
        if sources:
            return "Attested in " + " and ".join(sources) + "."
        if any(not self._get_uni(w) for w in words):
            return "A word is absent from the general reference, so the pair could never have appeared."
        return ""

    def scan(self, sentence):
        history = []
        for token in sentence:
            if token.is_space:
                continue
            if token.is_alpha:
                history.append(token)
                if len(history) >= 2:
                    yield from self.phrases(history)
                history = history[-2:]
            else:
                history.clear()
            if token.pos_ == "VERB":
                lemma = self.verb_lemma(token)
                yield from self.denominal(token, lemma)
                yield from self.animacy(token, lemma)

    def phrases(self, tokens):
        a, b = tokens[-2:]
        x, y = a.text.casefold(), b.text.casefold()
        pair = f"{x} {y}"
        count = self._get_bi(pair)
        uni_y = self._get_uni(y)
        if not count:
            uni_x = self._get_uni(x)
            counts = f"Individual counts: {a.text!r} {uni_x:,}, {b.text!r} {uni_y:,}."
            caveat = " At least one word is absent from the general reference." if not uni_x or not uni_y else ""
            technical = self._get_technical(pair)
            corroboration = f" Python 3.12.10 docs contain this pair {technical:,} time(s)." if technical else ""
            yield flag("phrase", a, b, f"{UNSEEN_PAIR} {counts}{caveat}{corroboration}")
        if len(tokens) < 3 or not uni_y:
            return
        first = tokens[-3]
        prefix = f"{first.text.casefold()} {x}"
        stats = self._get_context(prefix)
        if not stats:
            return
        # Witten–Bell interpolation backs an unsupported continuation off to a shorter context.
        pairs, pair_types = self._get_continuation(x)
        p2 = (count + pair_types * uni_y / self.total) / (pairs + pair_types)
        n, types = stats
        c = self._get_tri(f"{prefix} {y}")
        probability = (c + types * p2) / (n + types)
        bits = -log2(probability)
        if bits >= TRIGRAM_BITS:
            yield flag("phrase", first, b, f"Low-probability next word in the reference: {b.text!r} "
                       f"followed {prefix!r} {c:,} of {n:,} times; interpolated surprisal {bits:.1f} bits.")

    def verb_lemma(self, token):
        lemma = token.lemma_.casefold()
        if self._get_verb_frames(lemma) is not None or lemma != token.lower_:
            return lemma
        # A parser can leave an inflected verb unchanged ("sawed").
        for suffix in ("ed", "ing"):
            if lemma.endswith(suffix):
                stem = lemma.removesuffix(suffix)
                choices = {stem, stem + "e"}
                if len(stem) >= 3 and stem[-1] == stem[-2]:
                    choices.add(stem[:-1])
                known = {s for s in choices if self._get_noun_type(s) or self._get_verb_frames(s) is not None}
                if len(known) == 1:
                    return known.pop()
        return lemma

    def denominal(self, token, lemma):
        word_flags = self._get_word_flags(lemma)
        if word_flags & _FLAG_LISTED:
            reason = "Noun2Verb lists this lemma as a candidate noun base. Check its sense here."
        elif lemma in DENOMINAL_EXAMPLES:
            reason = "Conventional or innovative denominal use is documented in the paper or review rubric."
        elif word_flags & _FLAG_GLOSS:
            reason = "A WordNet verb definition uses the same noun to explain a sense. Derivation requires review."
        elif self._get_noun_type(lemma) and self._get_verb_frames(lemma) is None:
            reason = "WordNet lists this lemma as a noun only, while the parser tags it as a verb."
        elif counts := self._get_noun_dominant(lemma):
            reason = f"EWT has {counts[0]} noun and {counts[1]} verb uses. Derivation is uncertain."
        else:
            return
        yield flag("denominal", token, token, f"{lemma!r}: {reason}")

    def animacy(self, verb, lemma):
        frames = self._get_verb_frames(lemma)
        if lemma in ANIMATE_EXAMPLES:
            basis = "The paper uses this verb as an example of a typically animate action."
        elif frames and 3 * frames[0] >= 2 * frames[1]:
            basis = (f"{frames[0]}/{frames[1]} WordNet verb senses have only "
                     "person-subject frames; usage frequencies and sense are unknown.")
        else:
            return
        governing = verb
        while governing.dep_ == "conj" and governing.head.pos_ == "VERB" and not any(
                c.dep_ in {"nsubj", "nsubjpass", "auxpass"} for c in governing.children):
            governing = governing.head
        if any(c.dep_ in {"nsubjpass", "auxpass"} for c in governing.children):
            return
        for subj in governing.children:
            if subj.dep_ != "nsubj":
                continue
            for noun in (subj, *subj.conjuncts):
                subject = noun.lemma_.casefold()
                kind = self._get_noun_type(subject)
                if noun.lower_ in {"it", "this", "that"}:
                    basis_noun = "The pronoun may refer to an inanimate subject."
                elif "_" in noun.text or (noun.i + 1 < len(noun.doc) and noun.nbor().text == "("):
                    basis_noun = "The subject looks like a code identifier."
                elif noun.pos_ == "NOUN" and "i" in kind:
                    basis_noun = ("WordNet has both inanimate and potentially animate senses."
                                  if kind != "i" else "WordNet lists an inanimate noun sense.")
                else:
                    continue
                first = noun
                if noun.i > 0 and noun.idx < verb.idx and set(noun.nbor(-1).text) == {"`"}:
                    first = noun.nbor(-1)
                yield flag("animacy", first, verb, f"Subject {noun.text!r}, verb {verb.text!r}. {basis_noun} {basis}")
