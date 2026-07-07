# NewsCrawler Web API Server
# Start: uvicorn api.main:app --host 127.0.0.1 --port 8080 --reload
import os
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .routers import crawler_router, websocket_router
from .services import crawler_manager

import config

app = FastAPI(
    title="NewsCrawler API",
    description="News crawling platform API",
    version="1.0.0",
)

WEBUI_DIR = os.path.join(os.path.dirname(__file__), "webui")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(crawler_router, prefix="/api")
app.include_router(websocket_router, prefix="/api")


@app.get("/")
async def serve_frontend():
    index_path = os.path.join(WEBUI_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "NewsCrawler API", "version": "1.0.0", "docs": "/docs"}


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/sources")
async def get_sources():
    sources = []
    for key, info in config.NEWS_SOURCES.items():
        sources.append({
            "key": key,
            "label": info["label"],
            "url": info["url"],
        })
    return {"sources": sources}


@app.on_event("startup")
async def startup():
    crawler_manager.load_latest_results()


if os.path.exists(WEBUI_DIR):
    app.mount("/static", StaticFiles(directory=WEBUI_DIR), name="static")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
