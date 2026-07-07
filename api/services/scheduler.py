# Scheduler for periodic news crawling (pure asyncio, no external deps)
import asyncio
from datetime import datetime

from api.schemas import SchedulerConfig, CrawlRequest
from api.services.crawler_manager import crawler_manager


class NewsScheduler:
    def __init__(self):
        self._task: asyncio.Task = None
        self._config: SchedulerConfig = None

    @property
    def config(self) -> SchedulerConfig:
        return self._config

    async def start(self, config: SchedulerConfig):
        self.stop()
        if not config.enabled or not config.sources:
            return

        self._config = config
        self._task = asyncio.create_task(self._run_loop())
        crawler_manager._add_log(
            f"定时任务已启动，每{config.interval_hours} 小时刷新",
            "info"
        )

    def stop(self):
        if self._task:
            self._task.cancel()
            self._task = None
            crawler_manager._add_log("定时任务已停止", "info")

    async def _run_loop(self):
        while True:
            try:
                interval = self._config.interval_hours * 3600
                await asyncio.sleep(interval)

                request = CrawlRequest(
                    sources=self._config.sources,
                    max_count=self._config.max_count,
                    today_only=self._config.today_only,
                )
                crawler_manager._add_log(
                    f"定时任务触发: {datetime.now().strftime('%H:%M:%S')}",
                    "info"
                )
                await crawler_manager.start(request)

            except asyncio.CancelledError:
                break
            except Exception as e:
                crawler_manager._add_log(f"定时任务出错: {str(e)}", "error")
                await asyncio.sleep(60)


scheduler = NewsScheduler()
