import sys
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from api import auth
from detection.pipeline import EmotionModel
from ml.model import UnreadableAudio

client = MongoClient("mongodb://localhost:27017", tz_aware=True)
db = client["sentinelmind"]
results_col = db["results"]
students_col = db["students"]


@asynccontextmanager
async def lifespan(app):
    app.state.model = EmotionModel()
    yield


app = FastAPI(title="SentinelMind API", lifespan=lifespan)
app.include_router(auth.router)

# Added before CORS, so that the dashboard can read a refusal.
app.middleware("http")(auth.require_login)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Not async: the model takes a moment, and this way other requests are still answered meanwhile.
@app.post("/analyze/{student_id}")
def analyze_student(student_id: str, audio: UploadFile = File(...)):
    try:
        probabilities = app.state.model.predict(audio.file.read())
        result = {
            "student_id": student_id,
            "emotion": max(probabilities, key=probabilities.get),
            "probabilities": probabilities,
            "model_version": app.state.model.version,
            "timestamp": datetime.now(timezone.utc),
        }
        results_col.insert_one(dict(result))
        students_col.update_one(
            {"student_id": student_id},
            {"$setOnInsert": {"name": f"Student {student_id}"}},
            upsert=True,
        )
        return result
    except UnreadableAudio as e:
        raise HTTPException(status_code=422, detail=f"{e} Nothing was saved.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/students")
async def get_students():
    try:
        return list(students_col.find({}, {"_id": 0, "student_id": 1, "name": 1}).sort("name", 1))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/history/{student_id}")
async def get_history(student_id: str):
    try:
        return list(results_col.find({"student_id": student_id}, {"_id": 0}).sort("timestamp", -1).limit(20))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc)}
