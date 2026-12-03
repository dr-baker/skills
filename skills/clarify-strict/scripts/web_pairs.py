"""Optional pinned web bigrams for local attestation. Install once with this script."""
import argparse
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

URL = "https://www.norvig.com/ngrams/count_2w.txt"
DIGEST = "781c0596c3eea532d30bef9f3dba1d5137d652f00376260822c761a7584dfb8c"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "clarity-review" / "count_2w.txt"


def checked(data):
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected web bigram file. Reinstall the pinned reference with scripts/web_pairs.py.")
    return data


def load_web_pairs():
    if not CACHE.is_file():
        return set()
    rows = BytesIO(checked(CACHE.read_bytes()))
    return {row.partition(b"\t")[0].decode("utf-8").casefold() for row in rows}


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
    print(CACHE)
