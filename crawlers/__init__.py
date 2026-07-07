# -*- coding: utf-8 -*-
"""News crawler base class"""
import asyncio
import hashlib
import json
import os
import re
from abc import ABC, abstractmethod
from collections import Counter
from datetime import datetime
from typing import List, Optional

import httpx
from parsel import Selector

import config


class NewsItem:
    def __init__(self, title: str, url: str, source: str, publish_time: str = "",
                 summary: str = "", category: str = "", original_title: str = ""):
        self.title = title
        self.url = url
        self.source = source
        self.publish_time = publish_time
        self.summary = summary
        self.category = category
        self.original_title = original_title
        self.crawled_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.id = hashlib.md5(url.encode()).hexdigest()[:12]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "url": self.url,
            "source": self.source,
            "publish_time": self.publish_time,
            "summary": self.summary,
            "category": self.category,
            "original_title": self.original_title,
            "crawled_at": self.crawled_at,
        }


class BaseNewsCrawler(ABC):
    # Patterns to strip from extracted article text (CCTV/Chinese news UI noise)
    _NOISE_PATTERNS = [
        r"分享.*?(?:微信|微博|QQ|朋友圈|到|给|扫一扫|手机|客户端).*",
        r"扫一扫.*",
        r"手机看.*",
        r"手机继续看.*",
        r"A[-+]\s*A[-+]?",
        r"扫一扫.*分享到微信.*",
        r"分享到[：: ]*微信.*",
        r"分享到[：: ]*微博.*",
        r"分享到[：: ]*QQ.*",
        r"点击[：:].*",
        r"打开[：:].*",
        r"扫描[：:].*",
        r"二维码.*",
        r"客户端.*",
        r"APP.*下载.*",
        r"下载[：:]?.*客户端.*",
        r"央视网消息[：:]\s*",
        r"来源[：:].*?\n",
        r"责任编辑[：:].*",
        r"编辑[：:]\s*\S{2,4}(\s|$)",
        r"央视记者.*?\n",
        r"（央视新闻.*?）",
        r"（总台.*?）",
        r"\[.*?责编.*?\]",
        r"返回[：:].*",
        r"\|\s*[A-Z]+\s*\|",
        r"上一篇[：:].*",
        r"下一篇[：:].*",
        r"^\s*分享\s*$",
        r"^\s*扫一扫\s*$",
        r"^\s*手机看\s*$",
    ]

    def __init__(self, max_count: int = 20, today_only: bool = False):
        self.max_count = max_count
        self.today_only = today_only
        self.results: List[NewsItem] = []

    @property
    @abstractmethod
    def source_key(self) -> str:
        pass

    @property
    @abstractmethod
    def source_label(self) -> str:
        pass

    @abstractmethod
    async def crawl(self) -> List[NewsItem]:
        pass

    def log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}] [{self.source_label}] {message}", flush=True)

    async def _fetch(self, url: str, headers: dict = None) -> str:
        default_headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        if headers:
            default_headers.update(headers)
        async with httpx.AsyncClient(
            timeout=config.DEFAULT_TIMEOUT,
            follow_redirects=True,
            headers=default_headers,
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            content = resp.content
            ct = resp.headers.get("content-type", "")
            m = re.search(r"charset=([^\s;]+)", ct, re.IGNORECASE)
            if m:
                enc = m.group(1).strip(chr(39) + chr(34))
                try:
                    return content.decode(enc)
                except (LookupError, UnicodeDecodeError):
                    pass
            try:
                import charset_normalizer
                d = charset_normalizer.from_bytes(content).best()
                if d:
                    return str(d)
            except ImportError:
                pass
            for enc in ("utf-8", "gbk", "gb2312", "gb18030", "big5"):
                try:
                    return content.decode(enc)
                except UnicodeDecodeError:
                    continue
            return content.decode("utf-8", errors="replace")

    async def _fetch_article_text(self, url: str) -> str:
        try:
            html = await self._fetch(url)
            raw = self._extract_article_text(html)
            return self._clean_article_text(raw)
        except Exception:
            return ""

    def _extract_article_text(self, html: str) -> str:
        from parsel import Selector
        sel = Selector(html)
        for tag in ["script", "style", "nav", "header", "footer", "noscript", "iframe"]:
            for el in sel.css(tag):
                el.drop()
        for container in ["article", ".article", ".content", ".post-content",
                           ".news-content", ".text", "#content", ".main-content"]:
            text = "".join(sel.css(container + " *::text").getall()).strip()
            if len(text) > 200:
                return text
        text = "".join(sel.css("body *::text").getall()).strip()
        return text

    def _clean_article_text(self, text: str) -> str:
        """Remove CCTV/Chinese news site UI noise from extracted text."""
        if not text:
            return ""
        # Remove noise patterns
        for pat in self._NOISE_PATTERNS:
            text = re.sub(pat, "", text, flags=re.IGNORECASE)
        # Remove lines that are too short (UI labels)
        lines = text.split("\n")
        cleaned = []
        for line in lines:
            line = line.strip()
            # Skip very short lines (likely UI labels)
            if len(line) <= 3 and not any(c > "\u4e00" for c in line if ord(c) > 127):
                continue
            # Skip lines that are purely punctuation/symbols
            if re.match(r"^[\s\|/\-+=#@\*]+$", line):
                continue
            cleaned.append(line)
        text = "\n".join(cleaned)
        # Normalize whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return text.strip()

    # ---- TextRank-style extractive summarization ----

    @staticmethod
    def _tokenize_chinese(text: str) -> List[str]:
        text = re.sub(r"[^\u4e00-\u9fff\w]", " ", text)
        tokens = []
        for ch in text:
            if ch.strip() and ord(ch) > 127:
                tokens.append(ch)
        chars = [c for c in text if c.strip() and ord(c) > 127]
        for i in range(len(chars) - 1):
            tokens.append(chars[i] + chars[i + 1])
        eng_words = re.findall(r"[a-zA-Z]+", text.lower())
        tokens.extend(w for w in eng_words if len(w) > 1)
        return tokens

    @staticmethod
    def _sentence_similarity(tokens_a: Counter, tokens_b: Counter) -> float:
        if not tokens_a or not tokens_b:
            return 0.0
        intersection = set(tokens_a.keys()) & set(tokens_b.keys())
        if not intersection:
            return 0.0
        dot_product = sum(tokens_a[k] * tokens_b[k] for k in intersection)
        norm_a = sum(v * v for v in tokens_a.values()) ** 0.5
        norm_b = sum(v * v for v in tokens_b.values()) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot_product / (norm_a * norm_b)

    def _textrank_summarize(self, text: str, num_sentences: int = 3, max_len: int = 300) -> str:
        if not text:
            return ""
        text = re.sub(r"\s+", " ", text).strip()
        raw_sentences = re.split(r"(?<=[。！？；\n.!?;])\s*", text)
        sentences = [s.strip() for s in raw_sentences if len(s.strip()) > 5]
        if not sentences:
            return text[:max_len] + ("..." if len(text) > max_len else "")
        if len(sentences) <= num_sentences:
            return "".join(sentences)[:max_len]
        tokenized = [Counter(self._tokenize_chinese(s)) for s in sentences]
        n = len(sentences)
        sim_matrix = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                sim = self._sentence_similarity(tokenized[i], tokenized[j])
                sim_matrix[i][j] = sim
                sim_matrix[j][i] = sim
        damping = 0.85
        scores = [1.0] * n
        for _ in range(30):
            new_scores = [1.0 - damping] * n
            for i in range(n):
                total_weight = sum(sim_matrix[i][j] for j in range(n))
                if total_weight == 0:
                    continue
                for j in range(n):
                    if sim_matrix[i][j] > 0:
                        new_scores[i] += damping * scores[j] * sim_matrix[i][j] / total_weight
            diff = sum(abs(new_scores[i] - scores[i]) for i in range(n))
            scores = new_scores
            if diff < 0.0001:
                break
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        selected_indices = sorted(i for i, _ in ranked[:num_sentences])
        summary = ""
        for idx in selected_indices:
            if len(summary) + len(sentences[idx]) <= max_len:
                summary += sentences[idx]
            else:
                remaining = max_len - len(summary)
                if remaining > 15:
                    summary += sentences[idx][:remaining] + "..."
                else:
                    summary += "..."
                break
        return summary.strip()

    # ---- Batch summarization ----

    async def _summarize_items(self, items: List[NewsItem]) -> List[NewsItem]:
        if not items:
            return items
        self.log(f"\u6b63\u5728\u83b7\u53d6 {len(items)} \u7bc7\u6587\u7ae0\u5185\u5bb9\u5e76\u751f\u6210\u6458\u8981...")
        async def _process_one(item: NewsItem) -> NewsItem:
            try:
                content = await self._fetch_article_text(item.url)
                if content and len(content) > 50:
                    summary = self._textrank_summarize(content, num_sentences=3, max_len=300)
                    if summary and len(summary) > 10:
                        item.original_title = item.title
                        item.title = summary
                        item.summary = content[:500]
            except Exception:
                pass
            return item
        sem = asyncio.Semaphore(5)
        async def _limited_process(item):
            async with sem:
                return await _process_one(item)
        tasks = [_limited_process(item) for item in items]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        processed = [items[i] if isinstance(r, Exception) else r for i, r in enumerate(results)]
        success_count = sum(1 for item in processed if item.original_title)
        self.log(f"\u6458\u8981\u751f\u6210\u5b8c\u6210: {success_count}/{len(processed)} \u7bc7\u6210\u529f")
        return processed

    def _is_today(self, time_str: str) -> bool:
        if not time_str:
            return False
        today = datetime.now().strftime("%Y-%m-%d")
        return today in time_str or (
            datetime.now().strftime("%m-%d") in time_str and
            str(datetime.now().year) not in time_str
        )