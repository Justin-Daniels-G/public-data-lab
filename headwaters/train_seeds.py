"""Reproduce the five fixed research encoders without changing the v1.5 file."""
import sys
import pooled

SEEDS = (1, 2, 3, 4, 5)


def train(seed):
    if seed not in SEEDS:
        raise ValueError("Use seeds 1 through 5")
    old = pooled.SEED, pooled.WEIGHTS
    try:
        pooled.SEED = seed
        pooled.WEIGHTS = pooled.ROOT / "seeds" / f"{seed}.json"
        pooled.train()
    finally:
        pooled.SEED, pooled.WEIGHTS = old


if __name__ == "__main__":
    for seed in map(int, sys.argv[1:] or SEEDS):
        train(seed)
