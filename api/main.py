from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from api.routers import metrics

app = FastAPI(title="Creator Dashboard", version="1.0.0")

app.include_router(metrics.router)

frontend_dir = Path(__file__).parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(frontend_dir / "index.html"))
