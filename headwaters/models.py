"""Seven direct lead times. Each issue uses records ending two days earlier."""
from datetime import date
from pathlib import Path

import numpy as np
import torch
from torch import nn

from feeds import DAY, START, read_csv
from forecast_calendar import GAP, select

ROOT = Path(__file__).resolve().parent
WINDOW, H = 56, 7
NAMES = ("Persistence", "Ridge", "Transformer")
VERSION = "1.0"
torch.set_num_threads(1)


def reference():
    return [r for p in sorted((ROOT / "reference").glob("*.csv")) for r in read_csv(p)]


def inputs(rows):
    data = []
    for i, (d, q, swe, temp, precip, _) in enumerate(rows):
        if d != str(START + i * DAY):
            raise ValueError("Missing or unordered calendar day")
        if q is None or swe is None or precip is None:
            raise ValueError(f"Missing discharge, snow or precipitation on {d}")
        # PREC is cumulative since October 1. Suppress negative gauge corrections.
        before = 0 if d.endswith("10-01") else (rows[i-1][4] if i else precip)
        phase = 2 * np.pi * (date.fromisoformat(d).timetuple().tm_yday - 1) / 365.25
        data.append([(np.log1p(q)-4.5)/1.5, swe/25,
                     0 if temp is None else (temp-32)/20, float(temp is None),
                     max(0, precip-before), np.sin(phase), np.cos(phase)])
    return np.array(data, dtype=np.float32)


def samples(rows):
    x = inputs(rows)
    windows = np.lib.stride_tricks.sliding_window_view(x, WINDOW, axis=0).transpose(0, 2, 1)
    y = np.array([r[1] for r in rows], dtype=float)
    targets = np.lib.stride_tricks.sliding_window_view(y[WINDOW + GAP:], H)
    # The final input has no labels yet. Keep it for forecasting.
    return windows.copy(), targets


class WeeklyEncoder(nn.Module):
    """Eight multivariate week tokens, learned positions, joint seven-day head."""
    def __init__(self):
        super().__init__()
        self.project = nn.Linear(7 * 7, 32)
        self.position = nn.Parameter(torch.randn(1, WINDOW // 7, 32) * 0.1)
        self.attention = nn.TransformerEncoderLayer(
            d_model=32, nhead=4, dim_feedforward=64, dropout=0.1,
            activation="gelu", batch_first=True)
        self.head = nn.Linear(32, H)

    def forward(self, x):
        weeks = x.reshape(len(x), WINDOW // 7, -1)
        tokens = self.project(weeks) + self.position
        return self.head(self.attention(tokens)[:, -1])


def features(x):
    return np.column_stack([np.ones(len(x)), x[:, -1], x[:, -7:].mean(1),
                            x[:, -28:].mean(1), x[:, -1, 0] - x[:, -3, 0]])


def origin(x):
    return x[:, -1, 0].astype(float) * 1.5 + 4.5


def fit(x, y):
    if len(x) != len(y):
        raise ValueError("Unequal sample counts")
    target = np.log1p(y) - origin(x)[:, None]
    a = features(x)
    ridge = np.linalg.solve(a.T @ a + 5 * np.eye(a.shape[1]), a.T @ target)
    torch.manual_seed(41)
    net = WeeklyEncoder()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.002)
    X, Y = torch.from_numpy(x), torch.tensor(target, dtype=torch.float32)
    for _ in range(20):
        for idx in torch.randperm(len(X)).split(128):
            optimizer.zero_grad()
            loss = nn.functional.smooth_l1_loss(net(X[idx]), Y[idx], beta=0.25)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            optimizer.step()
    return ridge, net.eval()


@torch.inference_mode()
def predict(model, x):
    ridge, net = model
    base = origin(x)[:, None]
    changes = [np.zeros((len(x), H)), features(x) @ ridge, net(torch.from_numpy(x)).numpy()]
    result = np.maximum(0, np.expm1(np.array(changes) + base))
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite forecast")
    return result


def interval(pred, width):
    center = np.log1p(pred)
    return np.maximum(0, np.expm1(center-width)), np.expm1(center+width)


def benchmark(rows, *, frozen=None, legacy=False):
    x, y = samples(rows)
    first = START + DAY * (WINDOW + GAP)
    def index(year):
        return (date(year, 1, 1) - first).days
    stop = index(2023) - H + 1
    calibration = slice(index(2023), index(2024) - H + 1)
    test = slice(index(2024), index(2026) - H + 1)
    if not legacy:
        calibration, cal_range = select(range(len(y)), 2023, 2024, H, WINDOW - 1)
        test, test_range = select(range(len(y)), 2024, 2026, H, WINDOW - 1)
    model = fit(x[:stop], y[:stop]) if frozen is None else frozen
    cal = predict(model, x[calibration])
    mae = abs(cal - y[calibration]).mean((1, 2))
    winner = int(mae.argmin())
    widths = np.quantile(abs(np.log1p(cal) - np.log1p(y[calibration])), .8, axis=1)
    pred = predict(model, x[test])
    low, high = interval(pred, widths[:, None, :])
    errors = abs(pred - y[test])
    covered = (low <= y[test]) & (y[test] <= high)
    report = dict(version=VERSION, champion=NAMES[winner], origins=len(y[test]),
                  train=stop, calibration=len(y[calibration]), models={})
    for i, name in enumerate(NAMES):
        report["models"][name] = {
            "validation": round(float(mae[i]), 3),
            "mae": round(float(errors[i].mean()), 3),
            "leads": errors[i].mean(0).round(3).tolist(),
            "coverage": round(float(covered[i].mean()), 4)}
    if not legacy:
        report.update(calendar="as-of-v1", periods=dict(calibration=cal_range, test=test_range))
        for i, name in enumerate(NAMES):
            miss = np.maximum(low[i]-y[test], 0) + np.maximum(y[test]-high[i], 0)
            width = high[i]-low[i]
            report["models"][name].update(
                width=round(float(width.mean()), 4),
                intervalScore=round(float((width + 10 * miss).mean()), 4),
                logHalfWidths=widths[i].round(8).tolist())
    return report, model, widths


if __name__ == "__main__":
    import json
    report, _, _ = benchmark(reference())
    print(json.dumps(report, indent=2))
