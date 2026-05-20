from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.database import init_db
from app.api import videos

app = FastAPI(title="Semantic Video Search")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://172.24.194.52:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize database on startup
@app.on_event("startup")
def startup_event():
    init_db()

# Include routers
app.include_router(videos.router)

@app.get("/")
def health_check():
    return {"status": "ok"}