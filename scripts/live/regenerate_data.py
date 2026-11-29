"""Approved live action: regenerate the data.

The script calls guard.require_ready() first and writes nothing when the guard
refuses. It then runs the local data generator with seed 42, the CLI's default
seed, and writes the data set to data/ at the repo root. It loads no
credentials and calls no live service.
"""

# Python puts this script's folder on sys.path, so guard imports by its bare
# name. Mypy's package bases name it scripts.live.guard instead.
import guard  # type: ignore[import-not-found]

from pharma_data.generate import generate

SEED = 42


def main() -> None:
    guard.require_ready()
    print("guard passed")
    out = guard.ROOT / "data"
    print(f"generating seed {SEED} data in {out}")
    manifest = generate(SEED, out)
    print(f"done: manifest_hash {manifest['manifest_hash']} in {out}")


if __name__ == "__main__":
    main()
