"""Optional pinned web bigrams for local attestation. Install once with this script."""
import argparse
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

URL = "https://www.norvig.com/ngrams/count_2w.txt"
DIGEST = "781c0596c3eea532d30bef9f3dba1d5137d652f00376260822c761a7584dfb8c"
SCHEMA_VERSION = "v1"


def _default_cache_path() -> Path:
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "clarity-review" / "count_2w.txt"


CACHE = _default_cache_path()


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checked(data):
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected web bigram file. Reinstall the pinned reference with scripts/web_pairs.py.")
    return data


def _checked_file(path: Path):
    if _file_sha256(path) != DIGEST:
        raise ValueError("Unexpected web bigram file. Reinstall the pinned reference with scripts/web_pairs.py.")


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
        with _file_lock(directory / ".web_pairs.use.lock", exclusive=True, nonblocking=True):
            for old in directory.glob("web_pairs-*.sqlite*"):
                if old.name != keep_name:
                    try:
                        old.unlink()
                    except OSError:
                        pass
    except BlockingIOError:
        pass


def _build_db(source: Path, db_path: Path):
    raw = checked(source.read_bytes())
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with NamedTemporaryFile(dir=db_path.parent, prefix=".web_pairs-", suffix=".sqlite", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        conn = sqlite3.connect(tmp_path)
        try:
            conn.execute("PRAGMA journal_mode=OFF")
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT) WITHOUT ROWID")
            conn.execute("CREATE TABLE pairs (p TEXT PRIMARY KEY) WITHOUT ROWID")
            rows = ((line.partition(b"\t")[0].decode("utf-8").casefold(),) for line in raw.splitlines() if line)
            conn.executemany("INSERT OR IGNORE INTO pairs (p) VALUES (?)", rows)
            (count,) = conn.execute("SELECT COUNT(*) FROM pairs").fetchone()
            conn.executemany(
                "INSERT INTO meta (k, v) VALUES (?, ?)",
                [("digest", DIGEST), ("count", str(count))],
            )
            conn.commit()
        finally:
            conn.close()
        tmp_path.replace(db_path)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    _prune_stale(db_path.parent, db_path.name)


class WebPairsStore:
    def __init__(self, conn: sqlite3.Connection | None, count: int):
        self._conn = conn
        self._count = count
        self._seen: dict[str, bool] = {}

    def __bool__(self) -> bool:
        return self._count > 0

    def __len__(self) -> int:
        return self._count

    def __contains__(self, pair: object) -> bool:
        if self._conn is None or not isinstance(pair, str):
            return False
        hit = self._seen.get(pair)
        if hit is not None:
            return hit
        row = self._conn.execute("SELECT 1 FROM pairs WHERE p = ? LIMIT 1", (pair,)).fetchone()
        hit = row is not None
        self._seen[pair] = hit
        return hit

    def close(self):
        if self._conn is not None:
            self._conn.close()
            self._conn = None


def _try_open(db_path: Path) -> WebPairsStore | None:
    if not db_path.is_file():
        return None
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        meta = dict(conn.execute("SELECT k, v FROM meta").fetchall())
        if meta.get("digest") == DIGEST:
            return WebPairsStore(conn, int(meta["count"]))
    except (sqlite3.Error, KeyError, ValueError):
        pass
    conn.close()
    return None


def load_web_pairs() -> WebPairsStore:
    source = CACHE
    if not source.is_file():
        return WebPairsStore(None, 0)
    _checked_file(source)
    db_path = source.parent / f"web_pairs-{SCHEMA_VERSION}-{DIGEST[:16]}.sqlite"
    use_lock = source.parent / ".web_pairs.use.lock"
    with _file_lock(use_lock, exclusive=False):
        store = _try_open(db_path)
        if store is not None:
            return store
    with _file_lock(source.parent / ".web_pairs.build.lock", exclusive=True):
        with _file_lock(use_lock, exclusive=False):
            store = _try_open(db_path)
            if store is not None:
                return store
        _build_db(source, db_path)
        with _file_lock(use_lock, exclusive=False):
            store = _try_open(db_path)
            if store is not None:
                return store
    raise ValueError("Failed to open built web bigram cache.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--from-file", type=Path, help="Install an existing copy of count_2w.txt")
    args = cli.parse_args()
    if args.from_file:
        data = args.from_file.read_bytes()
    else:
        with urlopen(URL, timeout=120) as response:
            data = response.read()
    checked(data)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=CACHE.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(CACHE)
    store = load_web_pairs()
    store.close()
    print(CACHE)
