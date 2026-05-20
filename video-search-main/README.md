# PixelPull

Search your video library with natural language. PixelPull uses CLIP to encode every frame of your uploaded videos as a semantic vector, then lets you find exact moments by typing what you're looking for — no manual tagging required.

---

## How it works

```
Upload MP4
    │
    ▼
FFmpeg extracts keyframes (scene detection + 5s fallback)
    │
    ▼
CLIP (ViT-B/32) encodes each frame → 512-dim vector
    │
    ▼
Vectors stored in FAISS index, metadata in SQLite
    │
    ▼
User types a query → CLIP encodes query text → FAISS nearest-neighbour search
    │
    ▼
Results: ranked frames with thumbnails, timestamps, similarity scores
    │
    ▼
Click a result → video player opens at that exact timestamp
```

---

## Tech stack

| Layer | Technology |
|---|---|
| API | FastAPI + Uvicorn |
| ML model | CLIP ViT-B/32 (HuggingFace Transformers + PyTorch) |
| Vector search | FAISS (`IndexFlatIP`, cosine similarity) |
| Video processing | FFmpeg (scene detection), OpenCV |
| Database | SQLite via SQLAlchemy ORM |
| Frontend | Next.js 16, React 19, TypeScript |
| Styling | Tailwind CSS v4, shadcn/ui (Radix UI) |

---

## Features

- **Semantic search** — query with plain English, not keywords. "person writing on whiteboard" finds those frames even without any tags.
- **Frame thumbnails** — results show the actual extracted frame so you can visually confirm before clicking.
- **Seek-to-timestamp player** — clicking a result opens the video and jumps to that exact moment.
- **Drag-and-drop upload** — drop an MP4, watch the progress bar, get notified when CLIP finishes processing.
- **Real-time processing status** — the upload page polls the backend every 3 seconds and switches to a success state the moment the video is searchable.

---

## Running locally

**Prerequisites:** Python 3.10+, Node.js 18+, FFmpeg on your PATH.

### Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The first run downloads the CLIP model weights (~350 MB). Subsequent starts are instant.
SQLite database and FAISS index are created automatically under `backend/data/`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

The frontend expects the backend at `http://127.0.0.1:8000`. That value lives in [`frontend/src/lib/api.ts`](frontend/src/lib/api.ts) as `API_BASE_URL` if you need to change it.

---

## Project structure

```
video-search-main/
├── backend/
│   ├── app/
│   │   ├── api/videos.py          # Upload, search, stream, thumbnail endpoints
│   │   ├── db/                    # SQLAlchemy models + session
│   │   └── services/
│   │       ├── embedding_generator.py   # CLIP wrapper (singleton)
│   │       ├── vector_store.py          # FAISS wrapper (singleton)
│   │       └── video_processor.py       # FFmpeg frame extraction pipeline
│   └── requirements.txt
└── frontend/
    └── src/
        ├── app/
        │   ├── page.tsx           # Home — video grid + search
        │   └── upload/page.tsx    # Upload flow with progress + polling
        ├── components/
        │   ├── video-player-modal.tsx   # Seek-to-timestamp modal player
        │   ├── video-card.tsx           # Video thumbnail card
        │   └── file-upload.tsx          # Drag-and-drop zone
        └── lib/api.ts             # All backend API calls + TypeScript types
```

---

Built by [Jasper Chawla](https://github.com/JasperChawla).
