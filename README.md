# Detecto

Detecto is a person-detection app that uses a pretrained AI model to detect people in images, show bounding boxes and confidence scores, and save detection history.

## Features

- Upload an image and detect people.
- View bounding boxes, detection count, and confidence scores.
- Save and review previous detections.
- Reset detection history.
- Track processing time.

## Tech Stack

- **Frontend:** React, Vite
- **Backend:** FastAPI, Python
- **Detection:** YOLO or another pretrained model
- **Storage:** SQLite

## Run Locally

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

On Windows PowerShell, activate the environment with:

```powershell
.\.venv\Scripts\Activate.ps1
```

Backend API: `http://127.0.0.1:8000`

API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite.

> Check the actual project files for the correct entry point and commands. The commands above assume the structure shown in this README.

## API Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/detect` | Detect people in an uploaded image |
| `GET` | `/history` | View past detections |
| `DELETE` | `/reset` | Clear detection history |

## Tests and Evaluation

Run the available backend tests:

```bash
pytest
```

Evaluate the detector using at least 10 sample images. Record detection accuracy/recall, false-positive rate, average confidence, and processing time. Add real results here after testing.

## Project Structure

```text
detecto/
├── backend/
├── frontend/
├── evaluation/
├── screenshots/
└── README.md
```

## Notes

- Place at least 10 sample images in `frontend/public/samples/`.
- Add screenshots and actual evaluation results before submitting.
- Confirm the commands, endpoints, and folders match the implementation.
