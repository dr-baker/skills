"""Copy the buildable dashboard starter into a new directory."""
import argparse
from pathlib import Path
from shutil import copytree, ignore_patterns

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("destination", type=Path)
args = parser.parse_args()
if args.destination.exists():
    parser.error(f"Destination already exists: {args.destination}")
source = Path(__file__).resolve().parents[1] / "assets" / "starter"
copytree(source, args.destination, ignore=ignore_patterns("node_modules", "dist", ".DS_Store"))
print(f"Created {args.destination}. Run npm ci and npm run build there.")
