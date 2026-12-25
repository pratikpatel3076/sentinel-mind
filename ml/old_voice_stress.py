"""The voice score this project used before, copied unchanged so it can be measured next to the new model."""
import librosa
import numpy as np


def get_voice_stress(audio_path):
    try:
        y, sr = librosa.load(audio_path, sr=22050)
        rms = librosa.feature.rms(y=y)
        spectral_centroid = librosa.feature.spectral_centroid(y=y, sr=sr)
        zcr = librosa.feature.zero_crossing_rate(y=y)
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        energy_score = min(float(np.mean(rms)) * 200, 1.0)
        centroid_score = min(float(np.mean(spectral_centroid)) / 8000, 1.0)
        zcr_score = min(float(np.mean(zcr)) * 10, 1.0)
        tempo_deviation = abs(float(np.mean(tempo)) - 80) / 80
        tempo_score = min(tempo_deviation, 1.0)
        voice_stress = (energy_score * 0.4) + (centroid_score * 0.2) + (zcr_score * 0.2) + (tempo_score * 0.2)
        return max(0.0, min(1.0, voice_stress))
    except Exception as e:
        print(f"Recording not measured: {e!r}")
        return None
