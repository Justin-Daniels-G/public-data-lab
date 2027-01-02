"""Portable numeric splits and leaves for the flow challengers."""
import base64
import json
import zlib

import numpy as np

from melt import ROOT, DAYS

DIRECTORY = ROOT / 'fresh'


class FrozenLead:
    def __init__(self, bias, trees):
        self.bias = bias
        self.trees = trees

    def predict(self, x):
        if not np.isfinite(x).all():
            raise ValueError('Tree features must be finite')
        out = np.full(len(x), self.bias, dtype=float)
        rows = np.arange(len(x))
        for tree in self.trees:
            stack = [(0, rows)]
            while stack:
                index, subset = stack.pop()
                node = tree[index]
                if len(node) == 1:
                    out[subset] += node[0]
                else:
                    feature, threshold, left, right = node
                    low = x[subset, feature] <= threshold
                    stack.extend([(left, subset[low]), (right, subset[~low])])
        return out


def load_fresh(site, directory=DIRECTORY):
    encoded = (directory / (site + '.b64')).read_bytes()
    obj = json.loads(zlib.decompress(base64.b64decode(encoded)))
    if obj['site'] != site or len(obj['leads']) != DAYS:
        raise ValueError('Wrong tree model')
    return [FrozenLead(*lead) for lead in obj['leads']]


def export(site, models, directory=DIRECTORY):
    """Offline export only. Refuse to replace published artifacts."""
    def node(n):
        if n['is_leaf']:
            return [float(n['value'])]
        if n['is_categorical']:
            raise ValueError('Only numeric splits supported')
        return [int(n['feature_idx']), float(n['num_threshold']), int(n['left']), int(n['right'])]

    leads = [[float(m._baseline_prediction.item()),
              [[node(n) for n in stage[0].nodes] for stage in m._predictors]] for m in models]
    raw = json.dumps(dict(site=site, leads=leads), allow_nan=False, separators=(',', ':'))
    directory.mkdir(exist_ok=True)
    with (directory / (site + '.b64')).open('xb') as f:
        f.write(base64.encodebytes(zlib.compress(raw.encode(), 9)))
