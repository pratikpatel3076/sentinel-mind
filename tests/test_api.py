"""Needs MongoDB on localhost:27017 and ffmpeg, like the app. Uses its own student id and removes it."""
import io
import os
import sys
import wave

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from api.main import app, results_col, students_col

SID = "test-student-records"
EMOTIONS = {"anger", "disgust", "fear", "happiness", "neutral", "sadness"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:  # "with" runs the startup that loads the model
        token = c.post("/login", json={"name": "asha", "password": "right"}).json()["token"]
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


@pytest.fixture(autouse=True)
def student():
    students_col.insert_one({"student_id": SID, "name": "Asha Rao"})
    yield
    students_col.delete_many({"student_id": SID})
    results_col.delete_many({"student_id": SID})


def recording(seconds=3, volume=1):
    """A pulsing tone, as a WAV file."""
    t = np.arange(int(seconds * 22050)) / 22050
    sound = np.sin(2 * np.pi * 220 * t) * (0.3 + 0.6 * (t % 0.5 < 0.25))
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(22050)
        f.writeframes((sound * volume * 20000).astype("<i2").tobytes())
    return out.getvalue()


def analyze(client, audio):
    return client.post(f"/analyze/{SID}", files={"audio": ("a.webm", audio)})


def test_a_result_has_the_top_emotion_all_six_probabilities_and_the_model_version(client):
    response = analyze(client, recording())
    assert response.status_code == 200
    result = response.json()
    assert set(result) == {"student_id", "emotion", "probabilities", "model_version", "timestamp"}
    assert set(result["probabilities"]) == EMOTIONS
    assert sum(result["probabilities"].values()) == pytest.approx(1)
    assert result["emotion"] == max(result["probabilities"], key=result["probabilities"].get)
    assert result["model_version"] == app.state.model.version


def test_history_returns_what_was_saved_with_a_time_zone(client):
    result = analyze(client, recording()).json()
    (saved,) = client.get(f"/history/{SID}").json()
    assert saved["probabilities"] == result["probabilities"]
    assert saved["timestamp"].endswith(("Z", "+00:00"))


@pytest.mark.parametrize(
    "audio",
    [b"", b"x" * 5000, recording(0.01), recording(volume=0.005)],
    ids=["empty", "junk", "too short", "muted microphone"],
)
def test_an_unreadable_clip_is_refused_and_nothing_is_saved(client, audio):
    students_col.delete_many({"student_id": SID})
    assert analyze(client, audio).status_code == 422
    assert results_col.count_documents({"student_id": SID}) == 0
    assert students_col.count_documents({"student_id": SID}) == 0


def test_a_broken_model_is_an_error_not_an_unreadable_clip(client, monkeypatch):
    def broken(recording):
        raise RuntimeError("out of memory")
    monkeypatch.setattr(app.state.model, "predict", broken)
    assert analyze(client, recording()).status_code == 500
    assert results_col.count_documents({"student_id": SID}) == 0


def test_an_analysis_keeps_the_students_name(client):
    assert analyze(client, recording()).status_code == 200
    assert students_col.find_one({"student_id": SID})["name"] == "Asha Rao"


def test_students_are_id_and_name_only_sorted_by_name(client):
    students = client.get("/students").json()
    assert {"student_id": SID, "name": "Asha Rao"} in students
    assert all(set(s) == {"student_id", "name"} for s in students)
    names = [s["name"] for s in students]
    assert names == sorted(names)


@pytest.mark.parametrize("origin, allowed", [("http://localhost:3000", True), ("https://evil.example", False)])
def test_only_the_dashboard_may_read_results(client, origin, allowed):
    headers = client.get("/health", headers={"Origin": origin}).headers
    assert (headers.get("access-control-allow-origin") in (origin, "*")) is allowed
