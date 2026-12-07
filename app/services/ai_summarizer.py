from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from urllib.parse import quote

import httpx

_SUMMARY_CACHE: dict[str, dict[str, Any]] = {}

GRADE_KR_MAP: dict[str, str] = {
    "strong buy": "강력 매수(Strong Buy)",
    "buy": "매수(Buy)",
    "outperform": "시장수익률 상회(Outperform)",
    "overweight": "비중확대(Overweight)",
    "positive": "긍정적(Positive)",
    "accumulate": "매집(Accumulate)",
    "hold": "보유(Hold)",
    "neutral": "중립(Neutral)",
    "equal-weight": "동일비중(Equal-Weight)",
    "equal weight": "동일비중(Equal-Weight)",
    "market perform": "시장수익률(Market Perform)",
    "sector perform": "업종수익률(Sector Perform)",
    "peer perform": "동종업계 수준(Peer Perform)",
    "underperform": "시장수익률 하회(Underperform)",
    "underweight": "비중축소(Underweight)",
    "sell": "매도(Sell)",
    "strong sell": "강력 매도(Strong Sell)",
    "reduce": "비중축소(Reduce)",
}

ACTION_KR_MAP: dict[str, str] = {
    "up": "상향 조정",
    "down": "하향 조정",
    "main": "유지",
    "reit": "재확인",
    "init": "신규 커버리지 개시",
}

RECOMMENDATION_KR_MAP: dict[str, str] = {
    "strong_buy": "강력 매수",
    "buy": "매수 우위",
    "hold": "중립(보유)",
    "underperform": "비중축소",
    "sell": "매도 우위",
}


def _grade_to_kr(grade: str) -> str:
    if not grade:
        return ""
    return GRADE_KR_MAP.get(grade.strip().lower(), grade.strip())


def format_analyst_item_kr(item: dict[str, Any]) -> tuple[str, str]:
    firm = item.get("firm") or item.get("source") or "월가 투자은행"
    action = (item.get("action") or "").lower()
    action_kr = ACTION_KR_MAP.get(action, "의견 업데이트")
    to_grade = _grade_to_kr(item.get("to_grade") or "")
    from_grade = _grade_to_kr(item.get("from_grade") or "")
    curr_pt = item.get("price_target")
    prior_pt = item.get("prior_price_target")

    # Title
    if curr_pt and prior_pt and curr_pt != prior_pt:
        arrow = "상향" if curr_pt > prior_pt else "하향"
        ko_title = f"{firm}, 목표주가 ${prior_pt:g} → ${curr_pt:g} {arrow}"
    elif to_grade:
        ko_title = f"{firm}, 투자의견 '{to_grade}' {action_kr}"
    else:
        ko_title = f"{firm}, 애널리스트 평가 {action_kr}"

    # Detailed 1-sentence Korean summary
    parts: list[str] = [f"{firm}이(가)"]
    if from_grade and to_grade and from_grade != to_grade:
        parts.append(f"투자의견을 '{from_grade}'에서 '{to_grade}'(으)로 {action_kr}했습니다.")
    elif to_grade:
        parts.append(f"투자의견 '{to_grade}'을(를) {action_kr}했습니다.")
    else:
        parts.append(f"투자 의견을 {action_kr}했습니다.")

    if curr_pt and prior_pt and curr_pt != prior_pt:
        diff_pct = ((curr_pt - prior_pt) / prior_pt) * 100
        direction = "상향" if diff_pct > 0 else "하향"
        parts.append(f"목표주가는 ${prior_pt:g}에서 ${curr_pt:g}로 {abs(diff_pct):.1f}% {direction} 제시했습니다.")
    elif curr_pt:
        parts.append(f"제시한 목표주가는 ${curr_pt:g}입니다.")

    return ko_title, " ".join(parts)


_TRANSLATE_CACHE: dict[str, str] = {}

_TRANS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}


def _is_mostly_korean(text: str) -> bool:
    if not text:
        return True
    return len(re.findall(r"[가-힣]", text)) > len(text) * 0.2


async def _translate_single(client: httpx.AsyncClient, text: str) -> str:
    clean = (text or "").strip()
    if not clean or _is_mostly_korean(clean):
        return clean

    key = clean[:350]
    if key in _TRANSLATE_CACHE:
        return _TRANSLATE_CACHE[key]

    # 1. clients5 dict-chrome-ex (cloud-friendly, crisp Korean)
    try:
        url = f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=en&tl=ko&q={quote(key)}"
        resp = await client.get(url, headers=_TRANS_HEADERS, timeout=6.0)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list) and data:
                first = data[0]
                translated = (first[0] if isinstance(first, list) else str(first)).strip()
                if translated and _is_mostly_korean(translated):
                    _TRANSLATE_CACHE[key] = translated
                    return translated
    except Exception:
        pass

    # 2. MyMemory with email param (higher quota)
    try:
        mm_url = f"https://api.mymemory.translated.net/get?q={quote(key)}&langpair=en|ko&de=usstockpulse.app@gmail.com"
        resp = await client.get(mm_url, headers=_TRANS_HEADERS, timeout=6.0)
        if resp.status_code == 200:
            data = resp.json()
            translated = ((data.get("responseData") or {}).get("translatedText") or "").strip()
            if translated and "MYMEMORY WARNING" not in translated.upper() and _is_mostly_korean(translated):
                _TRANSLATE_CACHE[key] = translated
                return translated
    except Exception:
        pass

    # 3. Google Translate gtx fallback
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=ko&dt=t&q={quote(key)}"
        resp = await client.get(url, headers=_TRANS_HEADERS, timeout=6.0)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list) and data and isinstance(data[0], list):
                translated = "".join(seg[0] for seg in data[0] if isinstance(seg, list) and seg and seg[0]).strip()
                if translated and _is_mostly_korean(translated):
                    _TRANSLATE_CACHE[key] = translated
                    return translated
    except Exception:
        pass
    return clean


def _polish_korean_finance(text: str) -> str:
    """Fix common awkward literal machine-translation phrases in US stock news."""
    if not text:
        return ""
    s = text.strip()
    replacements = [
        ("가격 목표", "목표주가"),
        ("목표 가격", "목표주가"),
        ("충전할 시간", "매수할 타이밍"),
        ("적재할 시간", "매수할 타이밍"),
        ("공유가 ", "주가가 "),
        ("공유는 ", "주식은 "),
        ("주식 공유", "주식"),
        ("초과 성과", "시장수익률 상회(Outperform)"),
        ("저조한 성과", "시장수익률 하회(Underperform)"),
        ("구매 등급", "매수(Buy) 의견"),
        ("판매 등급", "매도(Sell) 의견"),
        ("보유 등급", "보유(Hold) 의견"),
        ("수익 보고서", "실적 발표"),
        ("수익 추정치", "실적 예상치"),
        ("수익 가이던스", "실적 가이던스"),
        ("집회를 이어", "랠리를 이어"),
        ("주식 집회", "주가 랠리"),
        ("짧은 관심", "공매도 잔고"),
        ("짧은 압박", "숏스퀴즈"),
        ("황소 사례", "강세 논리"),
        ("곰 사례", "약세 논리"),
        ("강세장 케이스", "강세 논리"),
        ("약세장 케이스", "약세 논리"),
    ]
    for old, new in replacements:
        s = s.replace(old, new)
    return s


def _clean_clip(text: str, max_len: int) -> str:
    s = re.sub(r"\s+", " ", (text or "")).strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    # Avoid chopping a word in half
    last_space = cut.rfind(" ")
    if last_space > max_len * 0.65:
        cut = cut[:last_space]
    return cut.rstrip(" ,;:-") + "…"


def _extract_clients5_item(item: Any) -> str:
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, list) and item:
        return str(item[0]).strip()
    return ""


async def _batch_translate_to_ko(client: httpx.AsyncClient, texts: list[str]) -> dict[str, str]:
    """Translate many English strings in very few HTTP calls so shared cloud IPs don't hit rate limits."""
    result: dict[str, str] = {}
    pending: list[str] = []
    seen: set[str] = set()
    for raw in texts:
        clean = _clean_clip(raw, 350)
        if not clean:
            continue
        if _is_mostly_korean(clean):
            result[clean] = clean
            continue
        if clean in _TRANSLATE_CACHE:
            result[clean] = _TRANSLATE_CACHE[clean]
            continue
        if clean not in seen:
            seen.add(clean)
            pending.append(clean)

    # Batch up to 8 texts per request using clients5 multi-q support
    for i in range(0, len(pending), 8):
        chunk = pending[i : i + 8]
        try:
            params = [("client", "dict-chrome-ex"), ("sl", "en"), ("tl", "ko")] + [("q", t) for t in chunk]
            resp = await client.get(
                "https://clients5.google.com/translate_a/t",
                params=params,
                headers=_TRANS_HEADERS,
                timeout=8.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and len(data) == len(chunk):
                    for src_t, tr_item in zip(chunk, data):
                        tr_txt = _extract_clients5_item(tr_item)
                        if tr_txt and _is_mostly_korean(tr_txt):
                            _TRANSLATE_CACHE[src_t] = tr_txt
                            result[src_t] = tr_txt
        except Exception:
            pass

    # Fallback individually for any remaining untranslated strings
    still_missing = [t for t in pending if t not in result]
    if still_missing:
        sem = asyncio.Semaphore(4)

        async def run_one(t: str) -> tuple[str, str]:
            async with sem:
                return t, await _translate_single(client, t)

        for src_t, tr_t in await asyncio.gather(*(run_one(t) for t in still_missing)):
            result[src_t] = tr_t

    return result


async def _translate_free_google(client: httpx.AsyncClient, text: str) -> str:
    return await _translate_single(client, text)


async def _summarize_with_gemini(
    api_key: str,
    bundle: dict[str, Any],
) -> dict[str, Any] | None:
    symbol = bundle["symbol"]
    quote = bundle["quote"]
    all_items = bundle["news"][:8] + bundle["sns"][:8] + bundle["analyst"][:8]

    compact_items = [
        {
            "id": it["id"],
            "category": it["category"],
            "source": it["source"],
            "title": it["title"][:200],
            "snippet": (it.get("snippet") or "")[:220],
        }
        for it in all_items
    ]

    prompt = f"""당신은 미국 주식 전문 한국어 애널리스트입니다.
아래 {symbol} ({quote.get('name', symbol)})의 최신 주가, 뉴스, SNS 루머/커뮤니티 반응, 애널리스트 평가 변경 데이터를 분석해 JSON으로만 응답하세요.

주가 정보:
- 현재가: {quote.get('price')} USD (등락률: {quote.get('change_pct')}%)
- 월가 평균 목표주가: {quote.get('target_mean')} USD (의견: {quote.get('recommendation_key')}, 애널리스트 수: {quote.get('analyst_count')})

수집 항목:
{json.dumps(compact_items, ensure_ascii=False)}

출력 JSON 스키마 (반드시 유효한 JSON만 출력, 마크다운 코드블록 금지):
{{
  "overall_sentiment": "bullish" | "bearish" | "neutral",
  "overall_summary": "3문장 이내의 자연스러운 한국어 종합 브리핑 (사실 뉴스와 미확인 SNS 루머를 구분해서 설명)",
  "key_points": [
    "최신 뉴스 핵심 1줄 요약",
    "SNS/커뮤니티 루머 및 투자 심리 1줄 요약",
    "월가 애널리스트 평가 및 목표주가 흐름 1줄 요약"
  ],
  "items": {{
    "<id>": {{
      "ko_title": "자연스러운 한국어 제목 (35자 내외)",
      "ko_summary": "핵심 내용 1~2문장 한국어 요약 (SNS 글이라면 루머/개인 의견임을 자연스럽게 반영)",
      "sentiment": "bullish" | "bearish" | "neutral" | "rumor"
    }}
  }}
}}"""

    models = ["gemini-2.5-flash", "gemini-2.0-flash"]
    async with httpx.AsyncClient(timeout=25.0) as client:
        for model in models:
            endpoint = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                f"?key={api_key.strip()}"
            )
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.25,
                    "responseMimeType": "application/json",
                },
            }
            try:
                resp = await client.post(endpoint, json=body)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                ).strip()
                if text.startswith("```"):
                    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
                parsed = json.loads(text)
                if isinstance(parsed, dict) and "items" in parsed:
                    parsed["_model"] = model
                    return parsed
            except Exception:
                continue
    return None


async def _summarize_free_fallback(bundle: dict[str, Any]) -> dict[str, Any]:
    quote = bundle["quote"]
    symbol = bundle["symbol"]
    news = bundle["news"]
    sns = bundle["sns"]
    analyst = bundle["analyst"]

    all_items = news + sns + analyst

    # Collect all non-analyst texts for fast batched Korean translation
    texts_to_translate: list[str] = []
    for item in all_items:
        if item.get("category") == "analyst" and item.get("firm"):
            continue
        title = _clean_clip(item.get("title") or "", 350)
        snippet = _clean_clip(item.get("snippet") or "", 240)
        if title:
            texts_to_translate.append(title)
        if snippet and snippet.lower()[:30] != title.lower()[:30]:
            texts_to_translate.append(snippet)

    async with httpx.AsyncClient() as client:
        tr_map = await _batch_translate_to_ko(client, texts_to_translate)

    item_map: dict[str, dict[str, str]] = {}
    for item in all_items:
        if item.get("category") == "analyst" and item.get("firm"):
            ko_title, ko_summary = format_analyst_item_kr(item)
            item_map[item["id"]] = {
                "ko_title": ko_title,
                "ko_summary": ko_summary,
                "sentiment": item.get("sentiment") or "neutral",
            }
            continue

        raw_title = _clean_clip(item.get("title") or "", 350)
        raw_snippet = _clean_clip(item.get("snippet") or "", 300)
        ko_title = _polish_korean_finance(tr_map.get(raw_title, raw_title))
        ko_snippet = (
            _polish_korean_finance(tr_map.get(raw_snippet, raw_snippet))
            if raw_snippet and raw_snippet.lower()[:30] != raw_title.lower()[:30]
            else ""
        )

        source_name = item.get("source") or "외신"
        if item.get("category") == "sns":
            if ko_snippet and ko_snippet != ko_title:
                ko_summary = ko_snippet
            else:
                ko_summary = f"{source_name}에서 언급된 커뮤니티 반응·루머입니다. 상세 댓글과 맥락은 아래 원문에서 확인하세요."
        else:
            ko_summary = (
                ko_snippet
                if ko_snippet
                else f"{source_name} 보도 기사입니다. 본문 전문은 아래 원문 보기 링크에서 확인하세요."
            )

        item_map[item["id"]] = {
            "ko_title": ko_title or raw_title,
            "ko_summary": ko_summary,
            "sentiment": item.get("sentiment") or "neutral",
        }

    # Compose clean Korean executive briefing from live metrics & translated top items
    price = quote.get("price")
    change_pct = quote.get("change_pct")
    target_mean = quote.get("target_mean")
    rec_kr = RECOMMENDATION_KR_MAP.get((quote.get("recommendation_key") or "").lower(), "")
    name_label = f"{quote.get('kr_name')}({symbol})" if quote.get("kr_name") else f"{quote.get('name', symbol)} ({symbol})"

    summary_sentences: list[str] = []
    if price is not None and change_pct is not None:
        move = "상승" if change_pct > 0 else "하락" if change_pct < 0 else "보합"
        summary_sentences.append(
            f"{name_label}의 현재 주가는 ${price:,.2f}로 전일 대비 {abs(change_pct):.2f}% {move} 흐름을 보이고 있습니다."
        )
    elif price is not None:
        summary_sentences.append(f"{name_label}의 현재 주가는 ${price:,.2f}입니다.")

    if target_mean and price:
        upside = ((target_mean - price) / price) * 100
        dir_kr = f"+{upside:.1f}% 상승 여력" if upside >= 0 else f"{upside:.1f}% 하회"
        rec_part = f"컨센서스는 '{rec_kr}'이며, " if rec_kr else ""
        summary_sentences.append(
            f"월가 {rec_part}평균 목표주가는 ${target_mean:,.2f}(현재가 대비 {dir_kr})로 집계되었습니다."
        )

    summary_sentences.append(
        f"최신 뉴스 {len(news)}건, SNS·루머 반응 {len(sns)}건, 애널리스트 평가 소식 {len(analyst)}건을 한국어로 정리했습니다."
    )

    # Key points
    kp_news = (
        f"최신 뉴스: {item_map[news[0]['id']]['ko_title']}"
        if news and news[0]["id"] in item_map
        else "최신 주요 뉴스를 불러오는 중입니다."
    )
    kp_sns = (
        f"SNS·루머 동향: {item_map[sns[0]['id']]['ko_title']}"
        if sns and sns[0]["id"] in item_map
        else "최근 수집된 SNS 루머/커뮤니티 글이 많지 않습니다."
    )
    kp_analyst = (
        f"월가 평가: {item_map[analyst[0]['id']]['ko_title']}"
        if analyst and analyst[0]["id"] in item_map
        else f"월가 평균 목표주가: ${target_mean:,.2f}" if target_mean else "최근 애널리스트 등급 변동 내역이 없습니다."
    )

    bull_cnt = sum(1 for v in item_map.values() if v.get("sentiment") == "bullish")
    bear_cnt = sum(1 for v in item_map.values() if v.get("sentiment") == "bearish")
    if bull_cnt >= bear_cnt + 2 or (change_pct is not None and change_pct >= 1.5):
        overall_sent = "bullish"
    elif bear_cnt >= bull_cnt + 2 or (change_pct is not None and change_pct <= -1.5):
        overall_sent = "bearish"
    else:
        overall_sent = "neutral"

    return {
        "overall_sentiment": overall_sent,
        "overall_summary": " ".join(summary_sentences),
        "key_points": [kp_news, kp_sns, kp_analyst],
        "items": item_map,
    }


async def enrich_bundle_with_korean_ai(
    bundle: dict[str, Any],
    gemini_api_key: str = "",
) -> dict[str, Any]:
    mode_tag = "gemini" if gemini_api_key.strip() else "free"
    cache_key = f"{bundle['symbol']}:{bundle['fetched_at']}:{mode_tag}"
    if cache_key in _SUMMARY_CACHE:
        return _SUMMARY_CACHE[cache_key]

    ai_mode = "무료 자동 번역·요약"
    ai_result: dict[str, Any] | None = None

    if gemini_api_key.strip():
        ai_result = await _summarize_with_gemini(gemini_api_key.strip(), bundle)
        if ai_result:
            ai_mode = f"Gemini AI 요약 ({ai_result.get('_model', 'gemini-flash')})"

    # Always prepare fallback for any missing items or when no Gemini key is set
    fallback_result = None
    if not ai_result:
        fallback_result = await _summarize_free_fallback(bundle)
        ai_result = fallback_result
    else:
        # Ensure structured analyst items that weren't in Gemini top-8 still have clean Korean
        item_map = ai_result.get("items") or {}
        missing = [
            it
            for it in (bundle["news"] + bundle["sns"] + bundle["analyst"])
            if it["id"] not in item_map
        ]
        if missing:
            async with httpx.AsyncClient() as client:
                for it in missing:
                    if it.get("category") == "analyst" and it.get("firm"):
                        kt, ks = format_analyst_item_kr(it)
                    else:
                        kt = await _translate_free_google(client, it.get("title") or "")
                        ks = await _translate_free_google(client, it.get("snippet") or "") or kt
                    item_map[it["id"]] = {
                        "ko_title": kt,
                        "ko_summary": ks,
                        "sentiment": it.get("sentiment") or "neutral",
                    }
            ai_result["items"] = item_map

    item_map = ai_result.get("items") or {}

    def apply_summary(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        enriched: list[dict[str, Any]] = []
        for it in items:
            copy = dict(it)
            meta = item_map.get(it["id"]) or {}
            copy["ko_title"] = meta.get("ko_title") or it["title"]
            copy["ko_summary"] = meta.get("ko_summary") or it.get("snippet") or it["title"]
            copy["sentiment"] = meta.get("sentiment") or it.get("sentiment") or "neutral"
            enriched.append(copy)
        return enriched

    enriched_bundle = {
        **bundle,
        "ai_mode": ai_mode,
        "using_gemini": bool(gemini_api_key.strip() and ai_mode.startswith("Gemini")),
        "ai_briefing": {
            "overall_sentiment": ai_result.get("overall_sentiment", "neutral"),
            "overall_summary": ai_result.get("overall_summary", ""),
            "key_points": ai_result.get("key_points", []),
        },
        "news": apply_summary(bundle["news"]),
        "sns": apply_summary(bundle["sns"]),
        "analyst": apply_summary(bundle["analyst"]),
    }
    _SUMMARY_CACHE[cache_key] = enriched_bundle
    return enriched_bundle
