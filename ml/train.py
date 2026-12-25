"""Step 2. Tune on the validation actors, then train with five seeds. Never reads the test actors.

python -m ml.train
"""
import copy
import hashlib
import itertools
import json
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from torch import nn

from ml.features import CACHE, SPLITS, WORKERS
from ml.model import WEIGHTS, Head

SEEDS = [0, 1, 2, 3, 4]
GRID = {"hidden": [128, 256, 512], "dropout": [0.3, 0.5], "lr": [3e-4, 1e-3], "weight_decay": [0.01, 0.1]}
MAX_EPOCHS, PATIENCE, BATCH = 60, 10, 64


def load_split(name):
    clips = np.load(os.path.join(CACHE, "clips.npz"))
    with open(SPLITS) as f:
        rows = np.isin(clips["actor"], json.load(f)["actors"][name])
    return {key: clips[key][rows] for key in clips.files}


def macro_f1(labels, predicted):
    return float(f1_score(labels, predicted, average="macro", zero_division=0))


def probabilities(head, x):
    head.eval()
    with torch.inference_mode():
        return head(torch.from_numpy(x)).softmax(dim=1).numpy()


def start_worker():
    global train, validation
    torch.set_num_threads(1)  # four small trainings side by side finish sooner than one using four cores
    train, validation = load_split("train"), load_split("validation")


def fit(seed, hidden, dropout, lr, weight_decay):
    """Keeps the epoch with the best validation macro-F1."""
    torch.manual_seed(seed)
    head = Head(hidden, dropout)
    optimizer = torch.optim.AdamW(head.parameters(), lr=lr, weight_decay=weight_decay)
    x, y = torch.from_numpy(train["wavlm"]), torch.from_numpy(train["label"])
    best, best_weights, waited = -1, None, 0
    for _ in range(MAX_EPOCHS):
        head.train()
        for batch in torch.randperm(len(x)).split(BATCH):
            loss = nn.functional.cross_entropy(head(x[batch]), y[batch])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        score = macro_f1(validation["label"], probabilities(head, validation["wavlm"]).argmax(axis=1))
        if score > best:
            best, best_weights, waited = score, copy.deepcopy(head.state_dict()), 0
        else:
            waited += 1
            if waited == PATIENCE:
                break
    return best, best_weights


def try_settings(settings):
    return fit(seed=SEEDS[0], **settings)[0]


def tune_mfcc():
    def score(c):
        model = mfcc_model(c).fit(train["mfcc"], train["label"])
        return macro_f1(validation["label"], model.predict(validation["mfcc"]))
    return max([0.01, 0.1, 1, 10], key=score)


def mfcc_model(c):
    return make_pipeline(StandardScaler(), LogisticRegression(C=c, max_iter=5000))


if __name__ == "__main__":
    start_worker()
    choices = [dict(zip(GRID, values)) for values in itertools.product(*GRID.values())]
    with ProcessPoolExecutor(WORKERS, initializer=start_worker) as pool:
        tried = list(pool.map(try_settings, choices))
    for score, settings in zip(tried, choices):
        print(f"validation macro-F1 {score:.4f}  {settings}")
    settings = choices[int(np.argmax(tried))]
    print("chosen:", settings, flush=True)

    heads = []
    for seed in SEEDS:
        score, weights = fit(seed=seed, **settings)
        heads.append({"seed": seed, "validation_macro_f1": score, "weights": weights})
        print(f"seed {seed}: validation macro-F1 {score:.4f}", flush=True)
    mfcc_c = tune_mfcc()
    print("MFCC logistic regression C:", mfcc_c)

    shape = {"hidden": settings["hidden"], "dropout": settings["dropout"]}
    torch.save({"heads": heads, "settings": settings, "shape": shape, "mfcc_c": mfcc_c}, os.path.join(CACHE, "heads.pt"))

    # The API gets the seed that did best on validation, not on test.
    best = max(heads, key=lambda h: h["validation_macro_f1"])
    digest = hashlib.sha256(b"".join(v.numpy().tobytes() for v in best["weights"].values())).hexdigest()[:8]
    torch.save(
        {"version": f"wavlm-base-plus-crema-d-{digest}", "seed": best["seed"], "settings": shape, "weights": best["weights"]},
        WEIGHTS,
    )
