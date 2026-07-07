from enum import Enum
from typing import Dict, List, Optional, Literal, Union
from pydantic import BaseModel, Field


class CrawlRequest(BaseModel):
    sources: List[str] = Field(..., min_length=1, description="News sources to crawl")
    max_count: Union[int, Dict[str, int]] = Field(default=20, description="Max items per source (int for all, or dict of source->count)")
    today_only: bool = Field(default=False, description="Only crawl today's news")


class SchedulerConfig(BaseModel):
    enabled: bool = False
    interval_hours: int = Field(default=6, ge=1, le=72)
    sources: List[str] = Field(default_factory=list)
    max_count: Union[int, Dict[str, int]] = Field(default=20, description="Max items per source")
    today_only: bool = False


class CrawlStatus(BaseModel):
    status: Literal["idle", "running", "error"]
    sources: List[str] = []
    started_at: Optional[str] = None
    progress: dict = Field(default_factory=dict)
    error_message: Optional[str] = None


class LogEntry(BaseModel):
    id: int
    timestamp: str
    level: Literal["info", "warning", "error", "success"]
    message: str


class NewsResult(BaseModel):
    id: str
    title: str
    url: str
    source: str
    publish_time: str
    summary: str
    category: str
    original_title: str = ""
    crawled_at: str


class ExportRequest(BaseModel):
    format: Literal["json", "csv", "excel"]
    source: Optional[str] = None


class ResultsResponse(BaseModel):
    total: int
    items: List[NewsResult]
    sources: List[str]
