"""Step 1. Download CREMA-D, split the actors, and save each clip's features in ml/cache/ (not in git).

python -m ml.features
"""
import io
import json
import os
import random
from concurrent.futures import ProcessPoolExecutor

import librosa
import numpy as np
import pyarrow.parquet as pq
import torch
from huggingface_hub import snapshot_download

from ml.model import CODES, SAMPLE_RATE, Encoder, UnreadableAudio, decode_audio
from ml.old_voice_stress import get_voice_stress

DATASET = "cfahlgren1/crema-d"
DATASET_REVISION = "b7d5beded69285eb5eb6a1c6894a5b0ad17cab92"
HERE = os.path.dirname(__file__)
CACHE = os.path.join(HERE, "cache")
SPLITS = os.path.join(HERE, "splits.json")
WORKERS = 4
encoder = None


def split_actors(actors):
    """About 65% / 15% / 20% of the actors. Every clip follows its actor."""
    actors = sorted(actors)
    random.Random(0).shuffle(actors)
    test, validation = round(len(actors) * 0.20), round(len(actors) * 0.15)
    return {
        "train": sorted(actors[test + validation:]),
        "validation": sorted(actors[test:test + validation]),
        "test": sorted(actors[:test]),
    }


def start_worker():
    global encoder
    torch.set_num_threads(1)
    encoder = Encoder()


def mfcc_features(sound):
    mfcc = librosa.feature.mfcc(y=sound, sr=SAMPLE_RATE, n_mfcc=20)
    both = np.concatenate([mfcc, librosa.feature.delta(mfcc)])
    return np.concatenate([both.mean(axis=1), both.std(axis=1)])


def librosa_features(recording, sound):
    """(MFCC statistics, old stress score)"""
    old = get_voice_stress(io.BytesIO(recording))
    return mfcc_features(sound), np.nan if old is None else old


def measure(recording):
    """One clip -> (WavLM layer averages, MFCC statistics, old stress score), or None if unreadable or silent."""
    try:
        sound = decode_audio(recording)
    except UnreadableAudio:
        return None
    return encoder(sound).numpy(), *librosa_features(recording, sound)


def compile_librosa(recording):
    """librosa saves compiled code on first use. Workers saving it at the same time corrupt it and crash."""
    librosa_features(recording, decode_audio(recording))


if __name__ == "__main__":
    folder = snapshot_download(DATASET, repo_type="dataset", revision=DATASET_REVISION, allow_patterns="data/*.parquet")
    columns = ["audio", "actor_id", "emotion_code", "source_file"]
    clips = pq.read_table(os.path.join(folder, "data"), columns=columns).to_pylist()

    compile_librosa(clips[0]["audio"]["bytes"])
    with ProcessPoolExecutor(WORKERS, initializer=start_worker) as pool:
        measured = []
        for done, m in enumerate(pool.map(measure, (c["audio"]["bytes"] for c in clips), chunksize=16), start=1):
            measured.append(m)
            if done % 500 == 0:
                print(f"{done}/{len(clips)}", flush=True)

    left_out = [c["source_file"] for c, m in zip(clips, measured) if m is None]
    print("left out, unreadable or silent:", left_out)
    with open(SPLITS, "w") as f:
        actors = split_actors({c["actor_id"] for c in clips})
        json.dump({"dataset": DATASET, "left_out": left_out, "actors": actors}, f, indent=2)
        f.write("\n")

    kept = [(c, m) for c, m in zip(clips, measured) if m is not None]
    os.makedirs(CACHE, exist_ok=True)
    np.savez(
        os.path.join(CACHE, "clips.npz"),
        clip=[c["source_file"] for c, _ in kept],
        actor=[c["actor_id"] for c, _ in kept],
        label=[CODES.index(c["emotion_code"]) for c, _ in kept],
        wavlm=np.stack([m[0] for _, m in kept]),
        mfcc=np.stack([m[1] for _, m in kept]),
        old_voice_stress=np.array([m[2] for _, m in kept]),
    )
