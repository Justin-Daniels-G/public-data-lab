"""TimeXer-inspired variable cross-attention on a frozen streamflow encoder."""
from datetime import date
import hashlib
import numpy as np
import torch
from torch import nn
from daily import read, write
from melt import SITES, STOP, START, DAYS, archive, Library
from pooled import batch, dataset, WEIGHTS, REPORT
from regional import history

VERSION = "1.6"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class WeatherHead(nn.Module):
    """One token per weather variable, queried by the encoded basin history."""

    def __init__(self):
        super().__init__()
        self.paths = nn.ModuleList([nn.Linear(DAYS, 24) for _ in range(2)])
        self.attention = nn.MultiheadAttention(24, 4, batch_first=True)
        self.delta = nn.Sequential(nn.Linear(48, 32), nn.GELU(), nn.Linear(32, DAYS))

    def forward(self, state, weather=None):
        if weather is None:
            return state.new_zeros(len(state), DAYS)
        memory = torch.stack([path(weather[:, i]) for i, path in enumerate(self.paths)], 1)
        wx, _ = self.attention(state[:, None], memory, memory, need_weights=False)
        return self.delta(torch.cat([state, wx[:, 0]], 1))


def inputs(temp, precip):
    data = np.stack([(temp - 32) / 25, np.sqrt(precip / 0.1)], axis=1)
    if data.shape[1:] != (2, DAYS) or not np.isfinite(data).all():
        raise ValueError("Incomplete weather trajectory")
    return torch.tensor(data, dtype=torch.float32)


@torch.no_grad()
def states(net, site, x, ids):
    return net.encode(*batch(x, ids, site))


def training_ids(ids, temp, rain):
    complete = np.isfinite(temp[ids] + rain[ids]).all(1)
    return ids[complete & (ids + DAYS + 2 <= STOP)]


def fit(net, path):
    """Observed weather is a training proxy only. Never score it as a forecast."""
    torch.manual_seed(162)
    parts = []
    for site in SITES:
        ids, x, q, y = dataset(site)
        _, _, _, temp, rain, _ = history(archive(site))
        use = training_ids(ids, temp, rain)
        h = states(net, site, x, use)
        delta = np.log1p(y[use]) - np.log1p(q[use, None])
        residual = torch.tensor(delta, dtype=torch.float32) - net.output(h).detach()
        parts.append((h, inputs(temp[use], rain[use]), residual))
    h, w, target = map(torch.cat, zip(*parts))
    head = WeatherHead()
    opt = torch.optim.AdamW(head.parameters(), lr=0.002)
    for _ in range(12):
        for idx in torch.randperm(len(h)).split(256):
            loss = nn.functional.l1_loss(head(h[idx], w[idx]), target[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
    write(path, dict(base=digest(WEIGHTS), examples=len(h),
                     state={k: v.tolist() for k, v in head.state_dict().items()}), True)


def restore(path):
    data = read(path)
    if data["base"] != digest(WEIGHTS):
        raise ValueError("Base model changed")
    head = WeatherHead()
    head.load_state_dict({k: torch.tensor(v) for k, v in data["state"].items()})
    return head.eval()


@torch.no_grad()
def breakdown(net):
    """Partition prior results by flow at the cutoff, using a training-only threshold."""
    results = {}
    for site in SITES:
        ids, x, q, y = dataset(site)
        threshold = np.nanquantile(q[:STOP + 1], 0.9)
        lib = Library(archive(site))
        runs = {}
        for start, end in [(2024, 2026), (2026, 2027)]:
            use = ids[(ids + 3 >= (date(start, 1, 1) - START).days)
                      & (ids + 2 + DAYS < (date(end, 1, 1) - START).days)]
            trees = lib.forecast_batch(x[use], q[use])[:, 2]
            change = net(*batch(x, use, site)).numpy()
            base = np.maximum(0, np.expm1(np.log1p(q[use, None]) + change))
            prior = read(REPORT)[site][str(start)]
            for key, values in [("shared", base), ("trees", trees)]:
                if len(use) != prior["n"] or abs(abs(values-y[use]).mean()-prior[key]["mae"]) > 0.01:
                    raise ValueError("Unmatched prior benchmark")
            high = q[use] >= threshold
            gain = (abs(trees-y[use])-abs(base-y[use])).mean(1)
            runs[str(start)] = {
                key: dict(n=int(mask.sum()), contribution=round(float(gain[mask].sum()/len(use)), 4))
                for key, mask in [("high", high), ("other", ~high)]
            }
        results[site] = dict(threshold=round(float(threshold), 2), runs=runs)
    return results
