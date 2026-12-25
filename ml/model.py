"""The voice-emotion model: frozen WavLM features plus a small trained head."""
import os
import subprocess
import tempfile

import numpy as np
import torch
from torch import nn

ENCODER = "microsoft/wavlm-base-plus"
ENCODER_REVISION = "4c66d4806a428f2e922ccfa1a962776e232d487b"
SAMPLE_RATE = 16000
MIN_SAMPLES = 1600  # 0.1 s
MIN_PEAK = 0.01  # full scale is 1. Every CREMA-D clip with a voice in it peaks above 0.02; a muted microphone gives 0.
CODES = ["ANG", "DIS", "FEA", "HAP", "NEU", "SAD"]  # CREMA-D's emotion_code
EMOTIONS = ["anger", "disgust", "fear", "happiness", "neutral", "sadness"]  # same order
WEIGHTS = os.path.join(os.path.dirname(__file__), "head.pt")


class UnreadableAudio(ValueError):
    pass


def decode_audio(data):
    """Any format ffmpeg reads -> 16 kHz mono. Training and the API both use this."""
    # A real file, not a pipe: ffmpeg must seek to read some MP4 recordings (Safari).
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "recording")
        with open(path, "wb") as f:
            f.write(data)
        done = subprocess.run(
            ["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"],
            capture_output=True,
        )
    sound = np.frombuffer(done.stdout, dtype="<f4")
    if done.returncode != 0 or len(sound) < MIN_SAMPLES:
        raise UnreadableAudio("The recording could not be read.")
    if np.abs(sound).max() < MIN_PEAK:
        raise UnreadableAudio("The recording is silent. Check the microphone.")
    return sound


class Encoder:
    """Frozen WavLM. Gives one 768-number average over time for each of its 13 hidden layers."""

    def __init__(self):
        from transformers import WavLMModel

        self.wavlm = WavLMModel.from_pretrained(ENCODER, revision=ENCODER_REVISION).eval()

    @torch.inference_mode()
    def __call__(self, sound):
        # One clip at a time, so no padding can leak into the averages.
        out = self.wavlm(torch.from_numpy(sound.copy())[None], output_hidden_states=True)
        return torch.stack(out.hidden_states)[:, 0].mean(dim=1)


class Head(nn.Module):
    """Learned weighted average of the layers, then an MLP with six outputs.

    The time average is already taken in Encoder. Both averages are linear, so
    doing time first gives the same numbers and keeps the cache small.
    """

    def __init__(self, hidden=256, dropout=0.3, layers=13, width=768):
        super().__init__()
        self.layer_weights = nn.Parameter(torch.zeros(layers))
        self.mlp = nn.Sequential(
            nn.LayerNorm(width), nn.Linear(width, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, len(CODES))
        )

    def forward(self, x):  # (clips, layers, width)
        return self.mlp(torch.einsum("l,blw->bw", self.layer_weights.softmax(0), x))
