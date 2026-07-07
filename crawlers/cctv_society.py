# 社会新闻_央视网 crawler
import asyncio
import json
import re
from datetime import datetime
from typing import List

from . import BaseNewsCrawler, NewsItem


class CCTVSocietyCrawler(BaseNewsCrawler):
    @property
    def source_key(self) -> str:
        return "cctv_society"

    @property
    def source_label(self) -> str:
        return "社会新闻_央视网"

    async def crawl(self) -> List[NewsItem]:
        self.log("开始爬取央视网社会新闻...")
        self.results = []

        try:
            # Use CCTV society news API
            url = "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/society_1.jsonp"
            text = await self._fetch(url)
            self.log("API数据获取成功")
            items = self._parse_jsonp(text)
            self.results = items[:self.max_count]
        except Exception as e:
            self.log(f"API方式失败({e})，尝试HTML解析...")
            try:
                items = await self._parse_html()
                self.results = items[:self.max_count]
            except Exception as e2:
                self.log(f"HTML解析也失败: {e2}")

        self.log(f"列表抓取完成，共获取{len(self.results)}条新闻")
        # Fetch article content and generate summaries
        self.results = await self._summarize_items(self.results)
        self.log(f"完成，共获取{len(self.results)}条新闻")
        return self.results

    def _parse_jsonp(self, text: str) -> List[NewsItem]:
        match = re.search(r"\(({.*})\)", text, re.DOTALL)
        if not match:
            return []
        data = json.loads(match.group(1))
        items = []
        for item in data.get("data", {}).get("list", []):
            title = item.get("title", "")
            url = item.get("url", "")
            if not title or not url:
                continue
            if not url.startswith("http"):
                url = "https:" + url if url.startswith("//") else "https://news.cctv.com" + url
            time_str = item.get("focus_date", "") or item.get("pubDate", "") or ""
            if self.today_only and not self._is_today(time_str):
                continue
            items.append(NewsItem(
                title=title.strip(),
                url=url,
                source=self.source_label,
                publish_time=time_str,
                summary=item.get("brief", ""),
                original_title=title.strip(),
            ))
            if len(items) >= self.max_count * 2:
                break
        return items

    async def _parse_html(self) -> List[NewsItem]:
        html = await self._fetch("https://news.cctv.com/society/")
        from parsel import Selector
        sel = Selector(html)
        items = []
        for a in sel.css("a"):
            href = a.attrib.get("href", "")
            title = "".join(a.css("::text").getall()).strip()
            if not title or not href or len(title) < 6:
                continue
            if not href.startswith("http"):
                href = "https:" + href if href.startswith("//") else "https://news.cctv.com" + href
            time_el = a.xpath("ancestor::li//span[contains(@class,'time')]/text()").get()
            time_str = (time_el or "").strip()
            if self.today_only and not self._is_today(time_str):
                continue
            items.append(NewsItem(
                title=title, url=href, source=self.source_label,
                publish_time=time_str, original_title=title,
            ))
            if len(items) >= self.max_count * 2:
                break
        return items
