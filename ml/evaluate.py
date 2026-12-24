"""Step 3. Measure everything once on the test actors and write ml/metrics.json.

python -m ml.evaluate
"""
import json
import os

import numpy as np
import torch
from sklearn.metrics import accuracy_score, confusion_matrix, recall_score, roc_auc_score

from ml.features import CACHE, DATASET, DATASET_REVISION, SPLITS
from ml.model import CODES, EMOTIONS, ENCODER, ENCODER_REVISION, WEIGHTS, Head
from ml.train import load_split, macro_f1, mfcc_model, probabilities

ANGER_FEAR = [CODES.index("ANG"), CODES.index("FEA")]


def scores(labels, predicted):
    recalls = recall_score(labels, predicted, average=None, labels=range(len(CODES)), zero_division=0)
    return {
        "accuracy": accuracy_score(labels, predicted),
        "macro_f1": macro_f1(labels, predicted),
        "recall": dict(zip(EMOTIONS, recalls.tolist())),
    }


def sentences(split):
    """Clip names look like 1001_DFA_ANG_XX.wav: actor, sentence, emotion, intensity."""
    return {name.split("_")[1] for name in split["clip"]}


def spread(values):
    return {"mean": float(np.mean(values)), "std": float(np.std(values, ddof=1)), "per_seed": [float(v) for v in values]}


def actor_interval(by_actor, rounds=2000):
    """95% interval for accuracy if other actors had been drawn for the test."""
    rng = np.random.default_rng(0)
    draws = [np.concatenate([by_actor[i] for i in rng.integers(len(by_actor), size=len(by_actor))]).mean() for _ in range(rounds)]
    return np.percentile(draws, [2.5, 97.5]).tolist()


if __name__ == "__main__":
    splits = {name: load_split(name) for name in ("train", "validation", "test")}
    train, test = splits["train"], splits["test"]
    labels = test["label"]
    anger_or_fear = np.isin(labels, ANGER_FEAR)
    trained = torch.load(os.path.join(CACHE, "heads.pt"), weights_only=True)
    shipped = torch.load(WEIGHTS, weights_only=True)

    runs, aucs, correct, confusion = [], [], [], np.zeros((6, 6), dtype=int)
    for saved in trained["heads"]:
        head = Head(**trained["shape"])
        head.load_state_dict(saved["weights"])
        p = probabilities(head, test["wavlm"])
        predicted = p.argmax(axis=1)
        runs.append(scores(labels, predicted))
        aucs.append(roc_auc_score(anger_or_fear, p[:, ANGER_FEAR].sum(axis=1)))
        correct.append(predicted == labels)
        confusion += confusion_matrix(labels, predicted, labels=range(len(CODES)))
    correct = np.mean(correct, axis=0)
    by_actor = [correct[test["actor"] == a] for a in np.unique(test["actor"])]
    shipped_run = [h["seed"] for h in trained["heads"]].index(shipped["seed"])

    most_common = np.bincount(train["label"]).argmax()
    mfcc = mfcc_model(trained["mfcc_c"]).fit(train["mfcc"], train["label"])
    old = test["old_voice_stress"]
    read = ~np.isnan(old)
    with open(SPLITS) as f:
        left_out = json.load(f)["left_out"]

    metrics = {
        "dataset": {
            "name": DATASET,
            "revision": DATASET_REVISION,
            "actors": {name: len(np.unique(s["actor"])) for name, s in splits.items()},
            "clips": {name: len(s["label"]) for name, s in splits.items()},
            "left_out": left_out,
            "sentences_in_both_train_and_test": len(sentences(train) & sentences(test)),
        },
        "encoder": {"name": ENCODER, "revision": ENCODER_REVISION},
        "chosen_on_validation": {**trained["settings"], "mfcc_logistic_regression_c": trained["mfcc_c"]},
        "seeds": [h["seed"] for h in trained["heads"]],
        "test": {
            "model": {
                "accuracy": spread([r["accuracy"] for r in runs]),
                "accuracy_95_interval_over_actors": actor_interval(by_actor),
                "accuracy_by_actor": {"lowest": min(a.mean() for a in by_actor), "highest": max(a.mean() for a in by_actor)},
                "macro_f1": spread([r["macro_f1"] for r in runs]),
                "recall": {e: spread([r["recall"][e] for r in runs]) for e in EMOTIONS},
                "anger_or_fear_auc": spread(aucs),
                "confusion_matrix": {
                    "note": "rows are the true emotion, columns the guess, added up over the five seeds",
                    "labels": EMOTIONS,
                    "counts": confusion.tolist(),
                },
            },
            "model_in_the_api": {"version": shipped["version"], "seed": shipped["seed"], **runs[shipped_run], "anger_or_fear_auc": aucs[shipped_run]},
            "always_most_common_class": {"class": EMOTIONS[most_common], **scores(labels, np.full(len(labels), most_common))},
            "mfcc_logistic_regression": scores(labels, mfcc.predict(test["mfcc"])),
            "old_voice_stress": {"anger_or_fear_auc": roc_auc_score(anger_or_fear[read], old[read]), "clips_scored": int(read.sum())},
        },
        "human_listeners_voice_only": {"accuracy": 0.409, "source": "Cao et al., 2014, all of CREMA-D, not this test split"},
    }
    with open(os.path.join(os.path.dirname(__file__), "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)
        f.write("\n")
    print(json.dumps(metrics["test"], indent=2))
