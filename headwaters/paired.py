"""One shared encoder. Two inference passes on the same issued dates."""

import base64
import hashlib
import json
from datetime import date
import numpy as np
import torch
from torch import nn
from feeds import START, DAY, read_csv
from models import ROOT, reference
from regional import DAYS, history, estimate

VERSION = "1.2"
STOP = (date(2022, 12, 31) - START).days
WEIGHTS = ROOT / "paired_weights.json"
SEASONS = ("Winter", "Spring", "Summer", "Fall")


def records():
    return dict(
        poudre=reference(),
        clear=[
            row for p in sorted((ROOT / "golden").glob("*.csv")) for row in read_csv(p)
        ],
    )


def windows(rows, site):
    # The same ten trailing days as the analogue experiment. Each daily token is causal.
    q, s, t, p = np.asarray([r[1:5] for r in rows], float).T
    rain = np.maximum(0, np.diff(p, prepend=p[0]))
    for i, r in enumerate(rows):
        if r[0].endswith("10-01"):
            rain[i] = p[i]
    phase = np.arange(len(q)) * 2 * np.pi / 365.2425
    raw = np.column_stack(
        [
            (np.log1p(q) - 4) / 1.5,
            s / 20,
            (t - 32) / 20,
            np.sqrt(rain) * 2,
            np.sin(phase),
            np.cos(phase),
            np.full(len(q), int(site == "clear")),
        ]
    )
    x = (
        np.lib.stride_tricks.sliding_window_view(raw, 10, axis=0)
        .transpose(0, 2, 1)
        .copy()
    )
    return x.astype("float32")


def weather_features(temp, rain):
    return np.stack(
        [(temp - 32) / 20, 2 * np.sqrt(rain), np.ones_like(temp)], axis=-1
    ).astype("float32")


class Paired(nn.Module):
    def __init__(self):
        super().__init__()
        self.past = nn.Linear(7, 16)
        self.outlook = nn.Linear(3, 16)
        self.pos = nn.Parameter(torch.randn(1, 10 + DAYS, 16) * 0.15)
        self.encoder = nn.TransformerEncoderLayer(
            16, 4, 32, dropout=0.08, batch_first=True, activation="gelu"
        )
        self.delta = nn.Linear(16, 1)

    def forward(self, x, w):
        tokens = torch.cat([self.past(x), self.outlook(w)], dim=1)
        return self.delta(self.encoder(tokens + self.pos)[:, -DAYS:]).squeeze(-1)


def examples(rows, site):
    _, q, y, t, r, valid = history(rows)
    at = np.flatnonzero(valid & (np.arange(len(y)) + DAYS + 2 <= STOP))
    x = windows(rows, site)[at - 9]
    ok = np.isfinite(x).all((1, 2))
    at = at[ok]
    return (
        x[ok],
        weather_features(t[at], r[at]),
        np.log1p(y[at]) - np.log1p(q[at, None]),
    )


def train(datasets):
    torch.manual_seed(551)
    net = Paired()
    parts = [examples(rows, site) for site, rows in datasets.items()]
    x, w, y = [
        torch.tensor(np.concatenate(a), dtype=torch.float32) for a in zip(*parts)
    ]
    opt = torch.optim.AdamW(net.parameters(), lr=0.002)
    for epoch in range(20):
        for idx in torch.randperm(len(x)).split(192):
            # Proxy weather during training only. Missing outlook is explicitly marked.
            keep = (torch.rand(len(idx), 1, 1) > 0.5).float()
            opt.zero_grad()
            loss = nn.functional.smooth_l1_loss(
                net(x[idx], w[idx] * keep), y[idx], beta=0.20
            )
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
    return net.eval(), len(x)


def save(net):
    data = {
        k: base64.b64encode(v.numpy().astype("<f4").tobytes()).decode()
        for k, v in net.state_dict().items()
    }
    WEIGHTS.write_text(json.dumps(data, indent=2) + "\n")


def digest():
    return hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()


def restore():
    registry = json.loads((ROOT / "registry.json").read_text())
    if registry["version"] != VERSION or digest() != registry["sha256"]:
        raise ValueError("Candidate differs from the registered artifact")
    net = Paired()
    data = json.loads(WEIGHTS.read_text())
    for k, v in net.state_dict().items():
        arr = np.frombuffer(base64.b64decode(data[k]), dtype="<f4")
        v.copy_(torch.from_numpy(arr.copy().reshape(v.shape)))
    return net.eval()


@torch.inference_mode()
def infer(net, x, wx=None):
    if wx is None:
        wx = np.zeros((len(x), DAYS, 3), dtype="float32")
    change = net(torch.from_numpy(x), torch.from_numpy(wx)).numpy()
    values = np.maximum(0, np.expm1(change + 1.5 * x[:, -1, 0, None] + 4))
    if not np.isfinite(values).all():
        raise ValueError("Missing or nonfinite model input")
    return values


def study(net, rows, site):
    data = history(rows)
    _, q, y, _, _, _ = data
    xx = windows(rows, site)
    result = {}
    for period, end in [(2024, 2026), (2026, 2027)]:
        start = (date(period, 1, 1) - START).days
        last = (date(end, 1, 1) - START).days
        at = np.arange(start - 3, min(len(y), last - DAYS - 2))
        at = at[np.isfinite(xx[at - 9]).all((1, 2)) & np.isfinite(y[at]).all(1)]
        pred = infer(net, xx[at - 9])
        analogue = np.stack([estimate(data, STOP, i) for i in at])
        # Season by first forecast target. Keep every lead of a given issue together.
        season = np.array([((START + int(i + 3) * DAY).month % 12) // 3 for i in at])
        errors = {
            "Last flow": abs(q[at, None] - y[at]),
            "Analogues": abs(analogue - y[at]),
            "Shared encoder": abs(pred - y[at]),
        }
        result[period] = {}
        for s, name in enumerate((*SEASONS, "All")):
            mask = season == s if s < 4 else np.ones(len(at), bool)
            result[period][name] = {
                "n": int(mask.sum()),
                "mae": {k: round(float(v[mask].mean()), 3) for k, v in errors.items()},
            }
    return result


if __name__ == "__main__":
    datasets = records()
    net, n = train(datasets)
    save(net)
    result = {k: study(net, rows, k) for k, rows in datasets.items()}
    registry = dict(
        version=VERSION,
        stage="shadow",
        sha256=digest(),
        trainThrough=str(START + STOP * DAY),
        examples=n,
        torch=str(torch.__version__),
        sites=list(datasets),
        horizon=DAYS,
        evaluation="Outlook masked. Same issue dates per site and period.",
        results=result,
    )
    (ROOT / "registry.json").write_text(json.dumps(registry, indent=2) + "\n")
    print(json.dumps(result))
