"""Rebuild the reference experiment. Store numerical parameters without pickle."""
import base64
import json
import numpy as np
import torch

from models import ROOT, WeeklyEncoder, benchmark, reference


def encode(a):
    return base64.b64encode(a.tobytes()).decode("ascii")


def load():
    weights = json.loads((ROOT / "parameters.json").read_text())
    net = WeeklyEncoder()
    for k, v in net.state_dict().items():
        array = np.frombuffer(base64.b64decode(weights["encoder"][k]), dtype="<f4")
        v.copy_(torch.from_numpy(array.copy().reshape(v.shape)))
    ridge = np.asarray(weights["ridge"])
    return (ridge, net.eval()), np.asarray(weights["width"])


if __name__ == "__main__":
    report, (ridge, net), width = benchmark(reference(), legacy=True)
    values = {"ridge": ridge.tolist(), "width": width.tolist(),
              "encoder": {k: encode(v.numpy().astype("<f4")) for k, v in net.state_dict().items()}}
    for file, data in [("benchmark", report), ("parameters", values)]:
        (ROOT / (file + ".json")).write_text(json.dumps(data, indent=2) + "\n")
