# Crawler control routes
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
import io

from ..schemas import CrawlRequest, CrawlStatus, SchedulerConfig, ExportRequest
from ..services import crawler_manager, scheduler

router = APIRouter(prefix="/crawler", tags=["crawler"])


@router.post("/start")
async def start_crawl(request: CrawlRequest):
    ok = await crawler_manager.start(request)
    if not ok:
        raise HTTPException(status_code=400, detail="Crawler is already running")
    return {"status": "ok", "message": "Crawler started"}


@router.post("/stop")
async def stop_crawl():
    ok = crawler_manager.stop()
    if not ok:
        raise HTTPException(status_code=400, detail="No crawler is running")
    return {"status": "ok", "message": "Crawler stopped"}


@router.get("/status")
async def get_status():
    return crawler_manager.get_status()


@router.get("/logs")
async def get_logs(limit: int = 100):
    logs = crawler_manager.logs[-limit:] if limit > 0 else crawler_manager.logs
    return {"logs": [log.model_dump() for log in logs]}


@router.get("/results")
async def get_results(source: str = None, limit: int = 200, offset: int = 0):
    return crawler_manager.get_results(source=source, limit=limit, offset=offset)


@router.post("/export")
async def export_data(request: ExportRequest):
    try:
        content, mime_type, filename = crawler_manager.export_data(
            format=request.format,
            source=request.source,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return StreamingResponse(
        io.BytesIO(content.encode() if isinstance(content, str) else content),
        media_type=mime_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/scheduler")
async def configure_scheduler(config: SchedulerConfig):
    await scheduler.start(config)
    return {
        "status": "ok",
        "enabled": config.enabled,
        "interval_hours": config.interval_hours,
    }


@router.get("/scheduler")
async def get_scheduler_status():
    sched_config = scheduler.config
    return {
        "enabled": sched_config is not None and sched_config.enabled,
        "config": sched_config.model_dump() if sched_config else None,
    }
