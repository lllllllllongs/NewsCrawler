# Crawler manager - manages crawling tasks, logs, and state
import asyncio
import json
import os
import traceback
from datetime import datetime
from typing import List, Optional, Dict, Union

from api.schemas import CrawlRequest, LogEntry, NewsResult

import config


class CrawlerManager:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._status = "idle"
        self._started_at: Optional[datetime] = None
        self._sources: List[str] = []
        self._log_id = 0
        self._logs: List[LogEntry] = []
        self._log_queue: Optional[asyncio.Queue] = None
        self._results: List[dict] = []
        self._progress: Dict[str, str] = {}
        self._scheduler_task: Optional[asyncio.Task] = None
        self._scheduler_config = None
        self._results_file = os.path.join(config.DATA_DIR, "latest_results.json")

    @property
    def status(self) -> str:
        return self._status

    @property
    def logs(self) -> List[LogEntry]:
        return self._logs

    @property
    def results(self) -> List[dict]:
        return self._results

    def get_log_queue(self) -> asyncio.Queue:
        if self._log_queue is None:
            self._log_queue = asyncio.Queue()
        return self._log_queue

    def _add_log(self, message: str, level: str = "info"):
        self._log_id += 1
        entry = LogEntry(
            id=self._log_id,
            timestamp=datetime.now().strftime("%H:%M:%S"),
            level=level,
            message=message,
        )
        self._logs.append(entry)
        if len(self._logs) > 500:
            self._logs = self._logs[-500:]
        if self._log_queue:
            try:
                self._log_queue.put_nowait(entry)
            except asyncio.QueueFull:
                pass
        return entry

    def _get_count_for_source(self, max_count: Union[int, Dict[str, int]], source_key: str) -> int:
        """Resolve per-source max count. If max_count is int, use it for all sources."""
        if isinstance(max_count, dict):
            return max_count.get(source_key, 20)
        return max_count

    async def start(self, request: CrawlRequest) -> bool:
        if self._status == "running":
            return False

        async with self._lock:
            self._status = "running"
            self._started_at = datetime.now()
            self._sources = list(request.sources)
            self._results = []
            self._logs = []
            self._log_id = 0
            self._progress = {s: "pending" for s in request.sources}

            if not self._log_queue:
                self._log_queue = asyncio.Queue()
            else:
                while not self._log_queue.empty():
                    try:
                        self._log_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break

            self._add_log(f"开始爬取任务，新闻源: {', '.join(request.sources)}", "info")

            # Log per-source counts
            if isinstance(request.max_count, dict):
                for src in request.sources:
                    cnt = request.max_count.get(src, 20)
                    self._add_log(f"  {src}: 最多 {cnt} 条", "info")
            else:
                self._add_log(f"每个源最多 {request.max_count} 条", "info")

            if request.today_only:
                self._add_log("仅今日新闻", "info")

            # Start crawling in background
            asyncio.create_task(self._run_crawl(request))

        return True

    async def _run_crawl(self, request: CrawlRequest):
        try:
            from crawlers.cctv_society import CCTVSocietyCrawler
            from crawlers.cctv_people import CCTVPeopleCrawler

            crawler_map = {
                "cctv_society": CCTVSocietyCrawler,
                "cctv_people": CCTVPeopleCrawler,
            }

            all_results = []
            for source_key in request.sources:
                if source_key not in crawler_map:
                    self._add_log(f"未知新闻源: {source_key}", "warning")
                    self._progress[source_key] = "skipped"
                    continue

                self._progress[source_key] = "running"
                source_label = config.NEWS_SOURCES[source_key]["label"]
                source_count = self._get_count_for_source(request.max_count, source_key)
                self._add_log(f"[{source_label}] 开始爬取，最多 {source_count} 条...", "info")

                try:
                    crawler = crawler_map[source_key](
                        max_count=source_count,
                        today_only=request.today_only,
                    )
                    items = await crawler.crawl()
                    for item in items:
                        all_results.append(item.to_dict())
                    self._progress[source_key] = f"done ({len(items)}条)"
                    self._add_log(f"[{source_label}] 完成，获取 {len(items)} 条新闻", "success")
                except Exception as e:
                    self._add_log(f"[{source_label}] 爬取出错: {str(e)}", "error")
                    self._progress[source_key] = "error"

            self._results = all_results
            # Save to file
            self._save_results()
            self._add_log(f"全部完成！共获取 {len(all_results)} 条新闻", "success")
            self._status = "idle"
        except Exception as e:
            self._add_log(f"爬取过程出错: {traceback.format_exc()}", "error")
            self._status = "error"

    def _save_results(self):
        try:
            with open(self._results_file, "w", encoding="utf-8") as f:
                json.dump(self._results, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def stop(self) -> bool:
        if self._status != "running":
            return False
        self._status = "idle"
        self._add_log("任务已手动停止", "warning")
        return True

    def get_status(self) -> dict:
        return {
            "status": self._status,
            "sources": self._sources,
            "started_at": self._started_at.isoformat() if self._started_at else None,
            "progress": self._progress,
        }

    def get_results(self, source: Optional[str] = None, limit: int = 200, offset: int = 0) -> dict:
        items = self._results
        sources_seen = set()

        if source:
            items = [r for r in items if r.get("source") == source]
        for r in items:
            sources_seen.add(r.get("source", ""))

        total = len(items)
        items = items[offset:offset + limit]

        return {
            "total": total,
            "items": items,
            "sources": sorted(sources_seen),
        }

    def export_data(self, format: str, source: Optional[str] = None) -> tuple:
        items = self._results
        if source:
            items = [r for r in items if r.get("source") == source]

        if format == "json":
            content = json.dumps(items, ensure_ascii=False, indent=2)
            return content, "application/json", "news_export.json"

        elif format == "csv":
            import io, csv
            output = io.StringIO()
            if items:
                writer = csv.DictWriter(output, fieldnames=items[0].keys())
                writer.writeheader()
                writer.writerows(items)
            content = output.getvalue()
            return content, "text/csv", "news_export.csv"

        elif format == "excel":
            import io
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = "新闻数据"
            if items:
                headers = list(items[0].keys())
                ws.append(headers)
                for item in items:
                    ws.append([item.get(h, "") for h in headers])
            output = io.BytesIO()
            wb.save(output)
            output.seek(0)
            return output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "news_export.xlsx"

        raise ValueError(f"Unsupported format: {format}")

    def load_latest_results(self) -> List[dict]:
        if not self._results and os.path.exists(self._results_file):
            try:
                with open(self._results_file, "r", encoding="utf-8") as f:
                    self._results = json.load(f)
            except Exception:
                pass
        return self._results


crawler_manager = CrawlerManager()
