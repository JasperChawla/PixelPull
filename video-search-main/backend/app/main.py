from fastapi import FastAPI
from app.db.database import init_db
from app.api import videos

app = FastAPI(title="Semantic Video Search")

# Initialize database on startup
@app.on_event("startup")
def startup_event():
    init_db()

# Include routers
app.include_router(videos.router)

@app.get("/")
def health_check():
    return {"status": "ok"}