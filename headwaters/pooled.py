"""One temporal encoder shared across four gauges. Rebuild offline with python pooled.py."""

from datetime import date
import numpy as np
import torch
from torch import nn
from daily import read, write
from melt import ROOT, SITES, STOP, START, DAYS, archive, features, Library

LAGS = [28, 14, 7, 4, 2, 1, 0]
WEIGHTS = ROOT / "pooled_weights.json"
REPORT = ROOT / "pooled.json"
SEED = 137
VERSION = "1.5"


def tokens(x, ids):
    if min(ids) < max(LAGS) or not np.isfinite(x[ids]).all():
        raise ValueError("Incomplete current inputs")
    past = x[ids[:, None] - np.array(LAGS)]
    present = np.isfinite(past).all(2)
    return np.concatenate(
        [np.where(present[:, :, None], past, 0), present[:, :, None]], 2
    )


def dataset(site):
    x, q, y = features(archive(site))
    ids = np.flatnonzero(np.isfinite(x[: len(y)]).all(1) & np.isfinite(y).all(1))
    return ids, x, q, y


class Shared(nn.Module):
    def __init__(self):
        super().__init__()
        self.project = nn.Linear(14, 24)
        self.site = nn.Embedding(len(SITES), 24)
        self.position = nn.Parameter(torch.randn(len(LAGS), 24) * 0.1)
        self.encoder = nn.TransformerEncoderLayer(
            24, 4, 48, dropout=0.05, batch_first=True, activation="gelu"
        )
        self.output = nn.Linear(24, DAYS)
        self.register_buffer("center", torch.zeros(13))
        self.register_buffer("scale", torch.ones(13))

    def encode(self, z, g):
        valid = z[:, :, 13:]
        a = torch.cat(
            [((z[:, :, :13] - self.center) / self.scale).clamp(-6, 6) * valid, valid], 2
        )
        h = self.project(a) + self.site(g)[:, None, :] * 0.15 + self.position
        return self.encoder(h, src_key_padding_mask=valid[:, :, 0] == 0)[:, -1]

    def forward(self, z, g):
        return self.output(self.encode(z, g))


def batch(x, ids, site):
    return torch.tensor(tokens(x, ids), dtype=torch.float32), torch.full(
        (len(ids),), list(SITES).index(site)
    )


def train():
    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    parts = []
    for site in SITES:
        ids, x, q, y = dataset(site)
        use = ids[ids + 2 + DAYS <= STOP]
        delta = np.log1p(y[use]) - np.log1p(q[use, None])
        parts.append((*batch(x, use, site), torch.tensor(delta, dtype=torch.float32)))
    z, g, t = map(torch.cat, zip(*parts))
    net = Shared()
    net.center.copy_(z[:, -1, :13].mean(0))
    net.scale.copy_(z[:, -1, :13].std(0).clamp_min(1e-5))
    opt = torch.optim.AdamW(net.parameters(), lr=0.003)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, 16, eta_min=0.0001)
    for epoch in range(16):
        for idx in torch.randperm(len(g)).split(256):
            opt.zero_grad()
            loss = nn.functional.l1_loss(net(z[idx], g[idx]), t[idx])
            loss.backward()
            opt.step()
        schedule.step()
    write(
        WEIGHTS,
        dict(
            sites=list(SITES),
            lags=LAGS,
            examples=len(g),
            state={k: v.tolist() for k, v in net.state_dict().items()},
        ),
    )


def load(path=None):
    data = read(path or WEIGHTS)
    if data["sites"] != list(SITES) or data["lags"] != LAGS:
        raise ValueError("Incompatible encoder")
    net = Shared()
    net.load_state_dict({k: torch.tensor(v) for k, v in data["state"].items()})
    return net.eval()


@torch.no_grad()
def predict(net, site, x, q, ids):
    changes = net(*batch(x, ids, site)).numpy()
    flow = np.maximum(0, np.expm1(np.log1p(q[ids, None]) + changes))
    if not np.isfinite(flow).all():
        raise ValueError("Invalid forecast")
    return flow


def evaluate(net, site):
    ids, x, q, y = dataset(site)
    lib = Library(archive(site))
    runs = {}
    for start, end in [(2024, 2026), (2026, 2027)]:
        use = ids[
            (ids + 3 >= (date(start, 1, 1) - START).days)
            & (ids + 2 + DAYS < (date(end, 1, 1) - START).days)
        ]
        trees = lib.forecast_batch(x[use], q[use])[:, 2]
        shared = predict(net, site, x, q, use)

        def metrics(p):
            errors = abs(p - y[use])
            return dict(
                mae=round(float(errors.mean()), 4),
                leads=errors.mean(0).round(4).tolist(),
            )

        runs[start] = dict(n=len(use), trees=metrics(trees), shared=metrics(shared))
    return runs


if __name__ == "__main__":
    train()
    net = load()
    results = {s: evaluate(net, s) for s in SITES}
    print(results)
    write(REPORT, results)
