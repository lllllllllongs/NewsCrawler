# -*- coding: utf-8 -*-
"""人物频道_央视网 crawler - people.cctv.com"""
import json
import re
from datetime import datetime
from typing import List

from . import BaseNewsCrawler, NewsItem


class CCTVPeopleCrawler(BaseNewsCrawler):

    @property
    def source_key(self) -> str:
        return "cctv_people"

    @property
    def source_label(self) -> str:
        return "人物频道_央视网"

    API_URL = "https://api.cntv.cn/NewArticle/getArticleListByPageId"
    PAGE_ID = "PAGEEbwoCRG76wMgJefnNvVh170118"

    async def crawl(self) -> List[NewsItem]:
        self.log("开始爬取央视网人物频道...")
        self.results = []

        try:
            url = f"{self.API_URL}?serviceId=pcnews&id={self.PAGE_ID}&p=1&n={self.max_count * 2}&cb=cb"
            text = await self._fetch(url)
            self.log(f"API数据获取成功, {len(text)} chars")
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
        self.results = await self._summarize_items(self.results)
        self.log(f"完成，共获取{len(self.results)}条新闻")
        return self.results

    @staticmethod
    def _normalize_time(raw: str) -> str:
        if not raw:
            return ""
        raw = str(raw).strip()
        if raw.isdigit() and len(raw) == 13:
            try:
                return datetime.fromtimestamp(int(raw) / 1000).strftime("%Y-%m-%d %H:%M:%S")
            except (ValueError, OSError):
                return raw
        if raw.isdigit() and len(raw) == 10:
            try:
                return datetime.fromtimestamp(int(raw)).strftime("%Y-%m-%d %H:%M:%S")
            except (ValueError, OSError):
                return raw
        return raw

    def _parse_jsonp(self, text: str) -> List[NewsItem]:
        match = re.search(r'\w+\(({.*})\)', text, re.DOTALL)
        if not match:
            return []

        data = json.loads(match.group(1))
        items = []

        lst = data.get("data", {}).get("list", [])
        if not lst and isinstance(data.get("data"), list):
            lst = data["data"]

        for item in lst:
            title = item.get("title", "")
            url = item.get("url", "")
            if not title or not url:
                continue
            if not url.startswith("http"):
                url = "https:" + url if url.startswith("//") else "https://people.cctv.com" + url
            time_str = self._normalize_time(
                item.get("focus_date", "") or item.get("pubDate", "") or ""
            )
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
        html = await self._fetch("https://people.cctv.com/")
        from parsel import Selector
        sel = Selector(html)
        items = []
        for a in sel.css("a"):
            href = a.attrib.get("href", "")
            title = "".join(a.css("::text").getall()).strip()
            if not title or not href or len(title) < 6:
                continue
            if not href.startswith("http"):
                href = "https:" + href if href.startswith("//") else "https://people.cctv.com" + href
            items.append(NewsItem(
                title=title, url=href, source=self.source_label,
                original_title=title,
            ))
            if len(items) >= self.max_count * 2:
                break
        return items
