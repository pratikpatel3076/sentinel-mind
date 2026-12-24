"""Needs MongoDB on localhost:27017, like the app. Uses its own student id and removes it."""
import io
import os
import sys
import tempfile
import wave

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from api.main import app, scores_col, students_col
from detection.pipeline import _get_face_cascade, fuse_scores, get_voice_stress

client = TestClient(app)
SID = "test-student-records"


@pytest.fixture(autouse=True)
def student():
    students_col.insert_one({"student_id": SID, "name": "Asha Rao", "latest_score": 80, "alert": True})
    yield
    students_col.delete_many({"student_id": SID})
    scores_col.delete_many({"student_id": SID})


def recording():
    """Three seconds of a pulsing tone, as a WAV file."""
    t = np.arange(3 * 22050) / 22050
    sound = np.sin(2 * np.pi * 220 * t) * (0.3 + 0.6 * (t % 0.5 < 0.25))
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(22050)
        f.writeframes((sound * 20000).astype("<i2").tobytes())
    return out.getvalue()


def test_an_analysis_keeps_the_students_name():
    files = {"frame": ("f.jpg", b"x"), "audio": ("a.wav", recording())}
    assert client.post(f"/analyze/{SID}", files=files).status_code == 200
    assert students_col.find_one({"student_id": SID})["name"] == "Asha Rao"


def test_junk_files_are_refused_and_do_not_clear_an_alert():
    files = {"frame": ("f.jpg", b"x"), "audio": ("a.wav", b"x")}
    assert client.post(f"/analyze/{SID}", files=files).status_code == 422
    student = students_col.find_one({"student_id": SID})
    assert (student["latest_score"], student["alert"]) == (80, True)
    assert scores_col.count_documents({"student_id": SID}) == 0


def test_the_installed_opencv_still_has_the_face_detector():
    assert not _get_face_cascade().empty()


def test_a_broken_install_is_an_error_not_a_photo_without_a_face(monkeypatch):
    def broken():
        raise AttributeError("module 'cv2' has no attribute 'CascadeClassifier'")
    monkeypatch.setattr("detection.pipeline._get_face_cascade", broken)
    files = {"frame": ("f.jpg", b"x"), "audio": ("a.wav", recording())}
    assert client.post(f"/analyze/{SID}", files=files).status_code == 500


def test_a_good_recording_is_really_measured():
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        f.write(recording())
        f.flush()
        assert get_voice_stress(f.name) != 0.5


def test_a_missing_part_is_left_out_instead_of_counting_as_calm():
    assert fuse_scores(1.0, None) > fuse_scores(1.0, 0.5)
    assert fuse_scores(0.9, 0.7) == round(0.9 * 55 + 0.7 * 30 + 0.5 * 15)


@pytest.mark.parametrize("origin, allowed", [("http://localhost:3000", True), ("https://evil.example", False)])
def test_only_the_dashboard_may_read_scores(origin, allowed):
    headers = client.get("/health", headers={"Origin": origin}).headers
    assert (headers.get("access-control-allow-origin") in (origin, "*")) is allowed
