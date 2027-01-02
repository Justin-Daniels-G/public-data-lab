"""Fixed issue-morning challenger. All snow and daily history still stop at D−2."""
from hashlib import sha256

import numpy as np
from flow_log import log_flow as stable_log

from contenders import fingerprint as trial_hash, tree_flow
from frozen_fresh import load_fresh
from melt import ROOT, SITES

DIRECTORY = ROOT / 'morning'


def fingerprint():
    digest = sha256(b'morning/1.0|02,08,14UTC|log14,14-cutoff,14-08,14-02|anchor14|fallback:fresh')
    digest.update(trial_hash().encode())
    for site in SITES:
        digest.update((DIRECTORY / (site + '.b64')).read_bytes())
    return digest.hexdigest()


def augment(x, q, samples):
    if (q.shape != (len(x),) or samples.shape != (len(x), 3)
            or not np.isfinite(samples).all() or not ((samples > 0) & (samples <= 100000)).all()
            or not np.isfinite(q).all() or (q < 0).any() or not np.isfinite(x).all()):
        raise ValueError('Incomplete morning inputs')
    night, dawn, morning = stable_log(samples).T
    return np.column_stack((x, morning, morning - stable_log(q), morning - dawn, morning - night))


def predict(site, x, q, samples):
    return tree_flow(load_fresh(site, DIRECTORY), augment(x, q, samples), samples[:, -1])
