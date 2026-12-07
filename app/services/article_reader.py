from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx
from bs4 import BeautifulSoup

from app.services.ai_summarizer import (
    _batch_translate_to_ko,
    _clean_clip,
    _is_mostly_korean,
    _polish_korean_finance,
)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

_ARTICLE_CACHE: dict[str, dict[str, Any]] = {}

_NOISE_PATTERNS = (
    "cookie", "privacy policy", "terms of service", "subscribe", "sign in",
    "create an account", "all rights reserved", "javascript", "advertisement",
    "loading...", "무단 전재", "재배포 금지", "저작권자", "기자 =", "구독",
)


def _clean_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _is_noise_paragraph(text: str) -> bool:
    if len(text) < 28:
        return True
    low = text.lower()
    if any(p in low for p in _NOISE_PATTERNS) and len(text) < 120:
        return True
    return False


async def _fetch_naver_worldnews_body(client: httpx.AsyncClient, url: str) -> list[str]:
    """Fetch full Korean body for Naver WorldStock Reuters articles when possible."""
    # Pattern: .../news/worldnews/{aid}/{oid}
    m = re.search(r"/worldnews/([^/]+)/([^/?#]+)", url)
    if not m:
        return []
    aid, oid = m.group(1), m.group(2)
    api_urls = [
        f"https://api.stock.naver.com/news/worldNews/{oid}/{aid}",
        f"https://m.stock.naver.com/api/news/worldStock/detail?oid={oid}&aid={aid}",
    ]
    for api_u in api_urls:
        try:
            resp = await client.get(api_u, timeout=5.0)
            if resp.status_code == 200:
                data = resp.json()
                body_html = data.get("content") or data.get("body") or data.get("subcontent") or ""
                if body_html:
                    soup = BeautifulSoup(body_html, "html.parser")
                    text = soup.get_text("\n", strip=True)
                    paras = [_clean_text(p) for p in text.splitlines() if len(_clean_text(p)) >= 20]
                    if paras:
                        return paras[:14]
        except Exception:
            continue
    return []


async def _fetch_reddit_post_body(client: httpx.AsyncClient, url: str) -> list[str]:
    clean_u = url.split("?")[0].rstrip("/")
    if "/comments/" not in clean_u:
        return []
    try:
        resp = await client.get(
            f"{clean_u}.json",
            headers={"User-Agent": "python:us-stock-pulse:v1.0"},
            timeout=6.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list) and data:
                post = data[0]["data"]["children"][0]["data"]
                body = _clean_text(post.get("selftext") or "")
                paras = [p.strip() for p in re.split(r"\n+", post.get("selftext") or "") if len(p.strip()) >= 15]
                if not paras and body:
                    paras = [body]
                # Also grab top 2 comments for community context
                if len(data) > 1:
                    comments = data[1].get("data", {}).get("children", [])
                    for c in comments[:3]:
                        cbody = _clean_text((c.get("data") or {}).get("body") or "")
                        if len(cbody) >= 20 and cbody not in ("[deleted]", "[removed]"):
                            paras.append(f"[베스트 댓글] {cbody[:360]}")
                return paras[:10]
    except Exception:
        pass
    return []


def _extract_paragraphs_from_html(html_text: str, url: str) -> tuple[str, list[str]]:
    soup = BeautifulSoup(html_text, "html.parser")

    # Remove unwanted tags
    for tag in soup.select("script, style, nav, header, footer, aside, form, noscript, iframe, svg"):
        tag.decompose()

    page_title = ""
    og_t = soup.select_one('meta[property="og:title"]')
    if og_t and og_t.get("content"):
        page_title = _clean_text(og_t.get("content"))
    elif soup.title:
        page_title = _clean_text(soup.title.get_text())

    host = urlparse(url).netloc.lower()
    paragraphs: list[str] = []

    # 1. Naver News Korean articles (#dic_area or #newsct_article)
    if "news.naver.com" in host:
        body_el = soup.select_one("#dic_area") or soup.select_one("#newsct_article")
        if body_el:
            for br in body_el.find_all("br"):
                br.replace_with("\n")
            raw_lines = body_el.get_text("\n", strip=True).splitlines()
            for ln in raw_lines:
                c = _clean_text(ln)
                if not _is_noise_paragraph(c):
                    paragraphs.append(c)
            if paragraphs:
                return page_title, paragraphs[:16]

    # 2. General articles (Yahoo Finance, Stocktwits, Motley Fool, CNBC, Reuters, etc.)
    selectors = [
        "article p",
        ".caas-body p",
        ".body-content p",
        ".article-body p",
        '[data-testid="article-body"] p',
        "main p",
        "p",
    ]
    for sel in selectors:
        found = soup.select(sel)
        if not found:
            continue
        temp: list[str] = []
        seen: set[str] = set()
        for p in found:
            c = _clean_text(p.get_text(" ", strip=True))
            if _is_noise_paragraph(c):
                continue
            key = c[:60].lower()
            if key in seen:
                continue
            seen.add(key)
            temp.append(c)
            if len(temp) >= 14:
                break
        if len(temp) >= 2:
            paragraphs = temp
            break

    # 3. Fallback to og:description / meta description if body is paywalled/JS-only
    if not paragraphs:
        for sel in ('meta[property="og:description"]', 'meta[name="description"]'):
            m = soup.select_one(sel)
            if m and m.get("content"):
                c = _clean_text(m.get("content"))
                if len(c) >= 30:
                    paragraphs.append(c)
                    break

    return page_title, paragraphs[:14]


async def _translate_article_with_gemini(
    api_key: str,
    title: str,
    paragraphs: list[str],
) -> tuple[str, list[str]] | None:
    joined = "\n\n".join(paragraphs[:10])[:4500]
    prompt = f"""다음 미국 주식 기사를 자연스럽고 정확한 한국어 금융 기사체로 번역·정리해 주세요.
원문의 핵심 수치와 사실은 빠뜨리지 말고, 문단 구분을 유지하세요.
반드시 아래 JSON 형식으로만 답하세요:
{{"ko_title": "자연스러운 한국어 제목", "ko_paragraphs": ["문단1", "문단2", ...]}}

제목: {title}
본문:
{joined}"""

    async with httpx.AsyncClient(timeout=20.0) as client:
        for model in ("gemini-2.5-flash", "gemini-2.0-flash"):
            endpoint = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                f"?key={api_key.strip()}"
            )
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
            }
            try:
                resp = await client.post(endpoint, json=body)
                if resp.status_code != 200:
                    continue
                txt = (
                    resp.json()
                    .get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                ).strip()
                if txt.startswith("```"):
                    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.S).strip()
                import json

                parsed = json.loads(txt)
                if isinstance(parsed, dict) and parsed.get("ko_paragraphs"):
                    return parsed.get("ko_title") or title, [str(p) for p in parsed["ko_paragraphs"]]
            except Exception:
                continue
    return None


async def fetch_and_translate_article(
    url: str,
    title: str = "",
    source: str = "",
    fallback_summary: str = "",
    gemini_api_key: str = "",
) -> dict[str, Any]:
    clean_url = (url or "").strip()
    cache_key = f"{clean_url}:{'g' if gemini_api_key.strip() else 'f'}"
    if cache_key in _ARTICLE_CACHE:
        return _ARTICLE_CACHE[cache_key]

    paragraphs: list[str] = []
    fetched_title = title
    is_partial = False

    if clean_url.startswith("http"):
        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7"},
            follow_redirects=True,
            timeout=8.0,
        ) as client:
            if "m.stock.naver.com/worldstock/" in clean_url and "/worldnews/" in clean_url:
                paragraphs = await _fetch_naver_worldnews_body(client, clean_url)
            elif "reddit.com/" in clean_url and "/comments/" in clean_url:
                paragraphs = await _fetch_reddit_post_body(client, clean_url)

            if not paragraphs and "news.google.com/search" not in clean_url:
                try:
                    resp = await client.get(clean_url)
                    if resp.status_code == 200 and "text/html" in (resp.headers.get("content-type") or ""):
                        pt, paras = _extract_paragraphs_from_html(resp.text[:250000], str(resp.url))
                        if pt and not fetched_title:
                            fetched_title = pt
                        paragraphs = paras
                except Exception:
                    pass

    if not paragraphs:
        is_partial = True
        if fallback_summary and fallback_summary.strip():
            paragraphs = [fallback_summary.strip()]

    # Translate to Korean if English
    ko_title = fetched_title or title
    ko_paragraphs = list(paragraphs)
    already_ko = all(_is_mostly_korean(p) for p in paragraphs) and _is_mostly_korean(ko_title)

    if not already_ko and paragraphs:
        gem_res = None
        if gemini_api_key.strip():
            gem_res = await _translate_article_with_gemini(gemini_api_key, ko_title, paragraphs)
        if gem_res:
            ko_title, ko_paragraphs = gem_res
        else:
            async with httpx.AsyncClient() as client:
                clipped_title = _clean_clip(ko_title, 350) if ko_title else ""
                clipped_paras = [_clean_clip(p, 350) for p in paragraphs]
                all_to_tr = (
                    ([clipped_title] if clipped_title and not _is_mostly_korean(clipped_title) else [])
                    + [cp for cp in clipped_paras if cp and not _is_mostly_korean(cp)]
                )
                tr_map = await _batch_translate_to_ko(client, all_to_tr)
                if clipped_title and not _is_mostly_korean(clipped_title):
                    ko_title = _polish_korean_finance(tr_map.get(clipped_title, ko_title))
                ko_paragraphs = [
                    _polish_korean_finance(tr_map.get(cp, p)) if not _is_mostly_korean(p) else p
                    for p, cp in zip(paragraphs, clipped_paras)
                ]
    elif ko_title and not _is_mostly_korean(ko_title):
        async with httpx.AsyncClient() as client:
            clipped_title = _clean_clip(ko_title, 350)
            tr_map = await _batch_translate_to_ko(client, [clipped_title])
            ko_title = _polish_korean_finance(tr_map.get(clipped_title, ko_title))

    google_translate_url = (
        f"https://translate.google.com/translate?sl=auto&tl=ko&u={quote(clean_url, safe='')}"
        if clean_url.startswith("http")
        else ""
    )

    result = {
        "url": clean_url,
        "google_translate_url": google_translate_url,
        "source": source,
        "original_title": title or fetched_title,
        "ko_title": ko_title,
        "ko_paragraphs": ko_paragraphs,
        "is_partial": is_partial or len(ko_paragraphs) <= 1,
    }
    if paragraphs:
        _ARTICLE_CACHE[cache_key] = result
    return result
