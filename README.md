# SentinelMind

Guesses which of six emotions is expressed in a short voice clip: anger, disgust, fear, happiness, neutral or sadness. A small web app records three seconds of speech and shows the probability of each.

Know its limits before you use it:

- **It doesn't measure stress**, mood or mental health. It guesses how a voice sounds, not how the person feels.
- **It was trained on acted English speech**: actors reading fixed sentences with an emotion they were asked to show. Everyday speech is different, and the speech model underneath (WavLM) also learned from English only.
- **It hasn't been tested on Indian speakers**, or on anyone speaking into a real microphone.
- **It always picks one of the six emotions**, even for background noise with nobody speaking. Only near-silent recordings are refused.
- **It isn't for monitoring students.**

## Results

Measured on 18 actors (1,463 clips) whose voices were not used for training or tuning. The model's figures are the mean ± standard deviation of five training runs.

| | Accuracy | Macro-F1 | AUC, anger or fear against the rest |
| --- | --- | --- | --- |
| **This model** | 72.8% ± 0.3 | 0.729 ± 0.003 | 0.926 ± 0.001 |
| Logistic regression on MFCCs | 52.2% | 0.519 | not measured |
| Always guessing the most common class | 17.1% | 0.049 | not measured |
| The voice stress score this project used before | gives no emotion | gives no emotion | 0.557 |

An AUC of 0.5 is a coin flip.

| | Anger | Disgust | Fear | Happiness | Neutral | Sadness |
| --- | --- | --- | --- | --- | --- | --- |
| Share of clips recognised (recall) | 84.0% | 65.9% | 61.6% | 76.6% | 84.0% | 66.3% |

- It varies a lot from person to person: from 51.0% accuracy for the hardest test actor to 87.6% for the easiest.
- The ± covers training randomness only. With a different set of test actors, accuracy would likely fall between 67.5% and 77.9% (95% interval).
- The API uses the run that did best on the validation actors. On the test actors, that run gets 72.5% accuracy.
- Every actor reads the same 12 sentences, so this measures new voices, not new words.
- For context, human listeners picked the intended emotion 40.9% of the time from voice alone ([Cao et al., 2014](https://doi.org/10.1109/TAFFC.2014.2336244)). That is not a like-for-like comparison: the model was trained on this dataset's labels, and the listeners were not.

The confusion matrix, every seed's result and the exact dataset and model versions are in [`ml/metrics.json`](ml/metrics.json).

## How it works

A frozen [WavLM base+](https://huggingface.co/microsoft/wavlm-base-plus) turns the recording into features. A small PyTorch network trained in this repo (`ml/head.pt`) takes a learned weighted average of WavLM's layers, averages it over time, and gives the six probabilities.

## Prerequisites

- Python 3.10+
- Node.js 20.19+ or 22.12+
- MongoDB running on localhost:27017
- [ffmpeg](https://ffmpeg.org/download.html), which the server uses to read recordings

## Backend Setup

```bash
pip install -r detection/requirements.txt
uvicorn api.main:app --reload --port 8000
```

The first start downloads WavLM from Hugging Face. On Linux, pip installs PyTorch with several GB of GPU libraries; to skip those, run `pip install torch --index-url https://download.pytorch.org/whl/cpu` first.

The server prints the login for the dashboard: user `staff` and a random password that changes at every start.

To choose your own logins, set `STAFF_LOGINS` before you start the server, for example `STAFF_LOGINS=asha:password1,ravi:password2`. Passwords cannot contain a comma.

A session ends after 8 hours, when you log out, or when the server restarts. Run a single server process, because each one keeps its own sessions. Online, serve the app over HTTPS only; otherwise passwords and recordings can be read on the way.

## Frontend Setup

```bash
cd dashboard
npm install
npm start
```

## Seed Mock Data

```bash
python mock-data/seed.py
```

This deletes everything stored, including stress scores from older versions, and adds eight made-up student names. It adds no results: those only come from the model.

## Usage

1. Open http://localhost:3000 and log in
2. Select a student from the sidebar
3. Click **Record 3 seconds** and speak. Each click makes one recording.
4. See the six probabilities and the student's past results

## API Endpoints

Every endpoint except `/login` and `/health` needs the header `Authorization: Bearer <token>`.

| Method | Endpoint | Description |
| --- | --- | --- |
| POST | `/login` | Send `{"name": "...", "password": "..."}`; returns the token. 10 wrong tries block an address for 15 minutes. |
| POST | `/logout` | End this session |
| POST | `/analyze/{student_id}` | Upload a recording as `audio`; returns the top emotion, all six probabilities and the model version. An unreadable or silent recording returns 422 and nothing is saved. |
| GET | `/students` | Student ids and names, sorted by name |
| GET | `/history/{student_id}` | A student's last 20 results |
| GET | `/health` | Health check |

## Privacy

Recordings are not kept: each one is written to a temporary file while it is read, then deleted. The database does store each student's **id and name**, and with that id every result: the emotion, the six probabilities, the model version and the time. So the results are personal data about a named person. Everyone who logs in can read all of them.

## Train and measure the model again

```bash
pip install -r detection/requirements.txt -r ml/requirements.txt
python -m ml.features   # downloads CREMA-D, splits the actors, saves features in ml/cache/ (slow)
python -m ml.train      # tunes on the validation actors, trains five seeds, writes ml/head.pt
python -m ml.evaluate   # measures on the test actors, writes ml/metrics.json
```

`ml/splits.json` lists the actors in each split, and the one clip left out because it is silent.

## Tests

With MongoDB running:

```bash
pip install pytest
pytest
```

## Credits

- **CREMA-D**, the training and test recordings: Cao, Cooper, Keutmann, Gur, Nenkova and Verma, "CREMA-D: Crowd-sourced Emotional Multimodal Actors Dataset", IEEE Transactions on Affective Computing, 2014. The [database](https://github.com/CheyneyComputerScience/CREMA-D) is under the [Open Database License 1.0](http://opendatacommons.org/licenses/odbl/1.0/) and its contents under the [Database Contents License 1.0](http://opendatacommons.org/licenses/dbcl/1.0/). Downloaded from the mirror [cfahlgren1/crema-d](https://huggingface.co/datasets/cfahlgren1/crema-d).
- **WavLM**, the speech model: Chen et al., Microsoft, ["WavLM: Large-Scale Self-Supervised Pre-Training for Full Stack Speech Processing"](https://arxiv.org/abs/2110.13900). [Creative Commons Attribution-ShareAlike 3.0 Unported](https://github.com/microsoft/UniSpeech/blob/main/LICENSE).
