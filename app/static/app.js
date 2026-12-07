(() => {
  const state = {
    currentSymbol: "NVDA",
    currentTab: "all",
    stockData: null,
    settings: {
      watchlist: ["NVDA", "TSLA", "AAPL", "MSFT", "PLTR"],
      has_gemini_key: false,
      gemini_api_key_masked: "",
      notifications: {
        enabled: false,
        channel: "discord",
        discord_webhook_url: "",
        telegram_bot_token: "",
        telegram_chat_id: "",
        slack_webhook_url: "",
        alert_news: true,
        alert_sns: true,
        alert_analyst: true,
        interval_minutes: 30,
        subscribed_symbols: ["NVDA", "TSLA", "AAPL"],
      },
    },
    selectedChannel: "discord",
    selectedAlertSymbols: new Set(["NVDA", "TSLA", "AAPL"]),
    searchTimer: null,
    liveAutoRefresh: true,
    liveTimer: null,
    lastRegularPrice: null,
    lastExtendedPrice: null,
    feedLoadedForSymbol: null,
    feedLoading: false,
    feedItemsById: {},
  };

  const $ = (id) => document.getElementById(id);

  const SENTIMENT_LABELS = {
    bullish: "호재 · 강세",
    bearish: "악재 · 약세",
    rumor: "루머 · 확인필요",
    neutral: "중립",
  };

  const OVERALL_SENTIMENT_LABELS = {
    bullish: "강세 우위 📈",
    bearish: "약세 주의 📉",
    neutral: "중립 관망 ⚖️",
  };

  const REC_KEY_LABELS = {
    strong_buy: "강력 매수",
    buy: "매수 우위",
    hold: "중립(보유)",
    underperform: "비중축소",
    sell: "매도 우위",
  };

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(msg, duration = 2800) {
    const t = $("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    clearTimeout(t._timer);
    t._timer = setTimeout(() => t.classList.add("hidden"), duration);
  }

  function formatMarketCap(cap) {
    if (!cap) return "";
    if (cap >= 1e12) return `시총 $${(cap / 1e12).toFixed(2)}T`;
    if (cap >= 1e9) return `시총 $${(cap / 1e9).toFixed(1)}B`;
    if (cap >= 1e6) return `시총 $${(cap / 1e6).toFixed(0)}M`;
    return "";
  }

  async function apiFetch(url, options = {}) {
    const resp = await fetch(url, options);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || `요청 실패 (${resp.status})`);
    }
    return data;
  }

  // ---- Per-Device LocalStorage Persistence ----
  const LS_KEYS = {
    watchlist: "usp_watchlist_v1",
    lastSymbol: "usp_last_symbol_v1",
    liveAuto: "usp_live_auto_v1",
    notifications: "usp_notif_v1",
  };

  function readDeviceWatchlist() {
    try {
      const raw = localStorage.getItem(LS_KEYS.watchlist);
      if (raw === null) return null; // Never customized on this device yet
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        return parsed.map((s) => String(s).toUpperCase().trim()).filter(Boolean);
      }
    } catch (_) {}
    return null;
  }

  function saveDeviceWatchlist(list) {
    try {
      localStorage.setItem(LS_KEYS.watchlist, JSON.stringify(list));
    } catch (_) {}
  }

  function readDeviceLastSymbol() {
    try {
      return (localStorage.getItem(LS_KEYS.lastSymbol) || "").toUpperCase().trim();
    } catch (_) {
      return "";
    }
  }

  function saveDeviceLastSymbol(sym) {
    try {
      if (sym) localStorage.setItem(LS_KEYS.lastSymbol, sym);
    } catch (_) {}
  }

  function readDeviceNotifications() {
    try {
      const raw = localStorage.getItem(LS_KEYS.notifications);
      return raw ? JSON.parse(raw) : null;
    } catch (_) {
      return null;
    }
  }

  function saveDeviceNotifications(notif) {
    try {
      localStorage.setItem(LS_KEYS.notifications, JSON.stringify(notif));
    } catch (_) {}
  }

  // ---- Settings & Watchlist ----
  async function loadSettings() {
    try {
      const data = await apiFetch("/api/settings");
      state.settings = data;

      // Per-device watchlist takes priority over server defaults (persists across Render restarts)
      const deviceWatchlist = readDeviceWatchlist();
      if (deviceWatchlist !== null) {
        state.settings.watchlist = deviceWatchlist;
      } else {
        saveDeviceWatchlist(state.settings.watchlist || []);
      }

      // Restore per-device notification draft if server restarted with empty credentials
      const srvNotif = state.settings.notifications || {};
      const srvHasCred = !!(srvNotif.discord_webhook_url || srvNotif.telegram_bot_token || srvNotif.slack_webhook_url);
      const devNotif = readDeviceNotifications();
      if (!srvHasCred && devNotif) {
        state.settings.notifications = { ...srvNotif, ...devNotif };
      }

      state.selectedChannel = state.settings.notifications?.channel || "discord";
      state.selectedAlertSymbols = new Set(
        state.settings.notifications?.subscribed_symbols || state.settings.watchlist || []
      );
      renderWatchlist();
      updateAlertIndicator();
      updateAiStatusUI();
    } catch (err) {
      console.error(err);
      const deviceWatchlist = readDeviceWatchlist();
      if (deviceWatchlist !== null) {
        state.settings.watchlist = deviceWatchlist;
        renderWatchlist();
      }
    }
  }

  async function loadServerInfo() {
    try {
      const host = window.location.hostname;
      const isLocal = host === "localhost" || host === "127.0.0.1";
      if (!isLocal) {
        $("mobileUrlText").textContent = window.location.origin;
        return;
      }
      const info = await apiFetch("/api/server-info");
      if (info.mobile_url_hint) {
        $("mobileUrlText").textContent = info.mobile_url_hint;
      }
    } catch (_) {}
  }

  function updateAlertIndicator() {
    const dot = $("alertStatusDot");
    if (state.settings.notifications?.enabled) {
      dot.classList.remove("hidden");
    } else {
      dot.classList.add("hidden");
    }
  }

  function updateAiStatusUI() {
    const el = $("geminiKeyStatus");
    if (state.settings.has_gemini_key) {
      el.textContent = `현재 상태: Gemini AI 무료 키 연결됨 (${state.settings.gemini_api_key_masked})`;
    } else {
      el.textContent = "현재 상태: 무료 자동 번역·요약 모드 (API 키 없이 작동 중)";
    }
  }

  function renderWatchlist() {
    const container = $("watchlistChips");
    const list = state.settings.watchlist || [];
    if (!list.length) {
      container.innerHTML = `<span class="watchlist-empty">종목을 검색한 뒤 '☆ 관심등록'을 눌러 이 기기에 고정하세요</span>`;
      updateWatchToggleBtn();
      return;
    }
    container.innerHTML = list
      .map(
        (sym) => `
      <span class="watch-chip ${sym === state.currentSymbol ? "active" : ""}" data-sym="${escapeHtml(sym)}">
        <button type="button" class="watch-chip-main" data-sym="${escapeHtml(sym)}">${escapeHtml(sym)}</button>
        <button type="button" class="watch-chip-del" data-del="${escapeHtml(sym)}" title="${escapeHtml(sym)} 관심 종목에서 제거" aria-label="${escapeHtml(sym)} 제거">×</button>
      </span>
    `
      )
      .join("");

    container.querySelectorAll(".watch-chip-main").forEach((btn) => {
      btn.addEventListener("click", () => loadStock(btn.dataset.sym));
    });
    container.querySelectorAll(".watch-chip-del").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        updateWatchlistSymbol(btn.dataset.del, "remove");
      });
    });
    updateWatchToggleBtn();
  }

  function updateWatchToggleBtn() {
    const btn = $("toggleWatchBtn");
    const isWatched = (state.settings.watchlist || []).includes(state.currentSymbol);
    btn.textContent = isWatched ? "★ 관심등록됨" : "☆ 관심등록";
  }

  async function updateWatchlistSymbol(sym, action) {
    const clean = (sym || "").toUpperCase().trim();
    if (!clean) return;

    const current = Array.isArray(state.settings.watchlist) ? [...state.settings.watchlist] : [];
    let updated;
    if (action === "add") {
      updated = current.includes(clean) ? current : [clean, ...current];
      state.selectedAlertSymbols.add(clean);
    } else {
      updated = current.filter((s) => s !== clean);
      state.selectedAlertSymbols.delete(clean);
    }

    // Save immediately on this device (localStorage) so it never resets
    state.settings.watchlist = updated;
    if (state.settings.notifications) {
      state.settings.notifications.subscribed_symbols = Array.from(state.selectedAlertSymbols);
    }
    saveDeviceWatchlist(updated);
    renderWatchlist();
    showToast(
      action === "remove"
        ? `${clean}을(를) 이 기기의 관심 종목에서 제거했습니다.`
        : `${clean}을(를) 이 기기의 관심 종목에 고정했습니다.`
    );

    // Best-effort sync to backend (ignore failure on ephemeral cloud restarts)
    try {
      await apiFetch("/api/settings/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol: clean, action }),
      });
    } catch (_) {}
  }

  async function toggleWatchlistCurrent() {
    const sym = state.currentSymbol;
    const isWatched = (state.settings.watchlist || []).includes(sym);
    await updateWatchlistSymbol(sym, isWatched ? "remove" : "add");
  }

  // ---- Search ----
  function initSearch() {
    const input = $("stockSearchInput");
    const dropdown = $("searchDropdown");
    const clearBtn = $("searchClearBtn");

    async function doSearch(q) {
      try {
        const res = await apiFetch(`/api/search?q=${encodeURIComponent(q)}`);
        const items = res.results || [];
        if (!items.length) {
          dropdown.innerHTML = `
            <button type="button" class="search-item" data-sym="${escapeHtml(q.toUpperCase())}">
              <div class="search-item-left">
                <span class="search-item-sym">${escapeHtml(q.toUpperCase())} 직접 조회</span>
                <span class="search-item-name">미국 주식 티커로 바로 검색</span>
              </div>
              <span class="search-exch">조회</span>
            </button>`;
        } else {
          dropdown.innerHTML = items
            .map(
              (item) => `
            <button type="button" class="search-item" data-sym="${escapeHtml(item.symbol)}">
              <div class="search-item-left">
                <span class="search-item-sym">
                  ${escapeHtml(item.symbol)}
                  ${item.kr ? `<span class="kr-badge">${escapeHtml(item.kr)}</span>` : ""}
                </span>
                <span class="search-item-name">${escapeHtml(item.name)}</span>
              </div>
              <span class="search-exch">${escapeHtml(item.exchange || "US")}</span>
            </button>`
            )
            .join("");
        }
        dropdown.classList.remove("hidden");
        dropdown.querySelectorAll(".search-item").forEach((el) => {
          el.addEventListener("click", () => {
            const sym = el.dataset.sym;
            dropdown.classList.add("hidden");
            input.value = "";
            clearBtn.classList.add("hidden");
            loadStock(sym);
          });
        });
      } catch (_) {}
    }

    input.addEventListener("focus", () => doSearch(input.value.trim()));
    input.addEventListener("input", () => {
      const val = input.value.trim();
      clearBtn.classList.toggle("hidden", !val);
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(() => doSearch(val), 220);
    });
    input.addEventListener("keydown", async (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const val = input.value.trim();
        if (!val) return;
        const first = dropdown.querySelector(".search-item");
        if (first && !dropdown.classList.contains("hidden")) {
          first.click();
          return;
        }
        // If user pressed Enter before debounce completed (e.g. Korean name), resolve via /api/search first
        try {
          const res = await apiFetch(`/api/search?q=${encodeURIComponent(val)}`);
          const top = (res.results || [])[0];
          dropdown.classList.add("hidden");
          input.value = "";
          clearBtn.classList.add("hidden");
          if (top && top.symbol) {
            loadStock(top.symbol);
            return;
          }
        } catch (_) {}
        if (/^[A-Za-z0-9.\-]+$/.test(val)) {
          dropdown.classList.add("hidden");
          input.value = "";
          clearBtn.classList.add("hidden");
          loadStock(val.toUpperCase());
        } else {
          showToast(`'${val}'에 해당하는 미국 주식 티커를 찾지 못했습니다.`);
        }
      }
    });
    clearBtn.addEventListener("click", () => {
      input.value = "";
      clearBtn.classList.add("hidden");
      input.focus();
      doSearch("");
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".search-wrap")) {
        dropdown.classList.add("hidden");
      }
    });
  }

  // ---- Sparkline SVG ----
  function renderSparkline(points) {
    const wrap = $("sparklineContainer");
    const rangeLabel = $("sparklineRange");
    if (!points || points.length < 2) {
      wrap.innerHTML = `<div class="muted small" style="padding-top:14px;">차트 데이터 없음</div>`;
      rangeLabel.textContent = "";
      return;
    }
    const vals = points.map((p) => p.close);
    const min = Math.min(...vals);
    const max = Math.max(...vals);
    const span = max - min || 1;
    const w = 260;
    const h = 52;
    const pad = 4;
    const coords = points.map((p, i) => {
      const x = (i / (points.length - 1)) * (w - pad * 2) + pad;
      const y = h - pad - ((p.close - min) / span) * (h - pad * 2);
      return [x, y];
    });
    const isUp = vals[vals.length - 1] >= vals[0];
    const stroke = isUp ? "#10b981" : "#f43f5e";
    const fill = isUp ? "rgba(16,185,129,0.16)" : "rgba(244,63,94,0.16)";
    const pathD = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c[0].toFixed(1)},${c[1].toFixed(1)}`).join(" ");
    const areaD = `${pathD} L${coords[coords.length - 1][0].toFixed(1)},${h} L${coords[0][0].toFixed(1)},${h} Z`;

    rangeLabel.textContent = `$${min.toFixed(1)} ~ $${max.toFixed(1)}`;
    wrap.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="52" preserveAspectRatio="none">
        <path d="${areaD}" fill="${fill}"></path>
        <path d="${pathD}" fill="none" stroke="${stroke}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"></path>
      </svg>`;
  }

  // ---- Client-side Korean Translation Safety Net (bypasses Render shared IP limits) ----
  const _clientTrCache = new Map();

  function isMostlyKorean(text) {
    const s = String(text || "").trim();
    if (!s) return true;
    const krChars = (s.match(/[가-힣]/g) || []).length;
    const enChars = (s.match(/[A-Za-z]/g) || []).length;
    return krChars >= 4 && krChars >= enChars * 0.25;
  }

  function polishKoreanFinance(text) {
    let s = String(text || "").trim();
    const pairs = [
      ["가격 목표", "목표주가"],
      ["목표 가격", "목표주가"],
      ["충전할 시간", "매수할 타이밍"],
      ["적재할 시간", "매수할 타이밍"],
      ["공유가 ", "주가가 "],
      ["공유는 ", "주식은 "],
      ["초과 성과", "시장수익률 상회"],
      ["저조한 성과", "시장수익률 하회"],
      ["수익 보고서", "실적 발표"],
      ["수익 추정치", "실적 예상치"],
      ["짧은 관심", "공매도 잔고"],
      ["짧은 압박", "숏스퀴즈"],
    ];
    for (const [a, b] of pairs) s = s.split(a).join(b);
    return s;
  }

  function needsKoreanTranslation(text) {
    const s = String(text || "").trim();
    if (!s || s.length < 6) return false;
    // Skip clean Korean source fallback lines (no English to translate)
    if (s.includes("본문 전문은 아래 원문 보기 링크에서 확인하세요") || s.includes("상세 댓글과 맥락은 아래 원문에서 확인하세요")) {
      return false;
    }
    const stripped = s
      .replace(/^\[커뮤니티\/SNS 반응\]\s*/g, "")
      .replace(/^(최신 뉴스|SNS·루머 동향|월가 평가):\s*/g, "")
      .trim();
    if (!stripped) return false;
    return !isMostlyKorean(stripped);
  }

  async function clientBatchTranslate(texts) {
    const out = {};
    const pending = [];
    const seen = new Set();
    for (const raw of texts) {
      const clean = String(raw || "").trim().slice(0, 320);
      if (!clean || isMostlyKorean(clean)) {
        if (clean) out[clean] = clean;
        continue;
      }
      if (_clientTrCache.has(clean)) {
        out[clean] = _clientTrCache.get(clean);
        continue;
      }
      if (!seen.has(clean)) {
        seen.add(clean);
        pending.push(clean);
      }
    }

    // Batch 8 items per request directly from the user's browser IP via CORS-enabled clients5
    for (let i = 0; i < pending.length; i += 8) {
      const chunk = pending.slice(i, i + 8);
      try {
        const params = new URLSearchParams();
        params.append("client", "dict-chrome-ex");
        params.append("sl", "en");
        params.append("tl", "ko");
        chunk.forEach((t) => params.append("q", t));
        const resp = await fetch(`https://clients5.google.com/translate_a/t?${params.toString()}`);
        if (resp.ok) {
          const data = await resp.json();
          if (Array.isArray(data) && data.length === chunk.length) {
            chunk.forEach((src, idx) => {
              const item = data[idx];
              const tr = (Array.isArray(item) ? item[0] : String(item || "")).trim();
              if (tr && isMostlyKorean(tr)) {
                _clientTrCache.set(src, tr);
                out[src] = tr;
              }
            });
          }
        }
      } catch (_) {}
    }

    // Fallback via MyMemory for any leftover items (using user's personal IP)
    const missing = pending.filter((t) => !out[t]);
    for (const src of missing.slice(0, 8)) {
      try {
        const r = await fetch(
          `https://api.mymemory.translated.net/get?q=${encodeURIComponent(src)}&langpair=en|ko`
        );
        if (r.ok) {
          const j = await r.json();
          const tr = (j?.responseData?.translatedText || "").trim();
          if (tr && !tr.toUpperCase().includes("MYMEMORY WARNING") && isMostlyKorean(tr)) {
            _clientTrCache.set(src, tr);
            out[src] = tr;
          }
        }
      } catch (_) {}
    }
    return out;
  }

  async function ensureKoreanTranslations(data) {
    if (!data || data.using_gemini) return;
    const sym = data.symbol;
    const allItems = [...(data.news || []), ...(data.sns || []), ...(data.analyst || [])];
    const toTranslate = [];

    for (const it of allItems) {
      if (it.category === "analyst" && it.firm) continue;
      if (needsKoreanTranslation(it.ko_title || it.title)) {
        toTranslate.push((it.title || it.ko_title || "").trim().slice(0, 320));
      }
      if (it.snippet && needsKoreanTranslation(it.ko_summary || it.snippet)) {
        toTranslate.push(it.snippet.trim().slice(0, 240));
      }
    }

    if (!toTranslate.length) return;

    const trMap = await clientBatchTranslate(toTranslate);
    // Abort if user switched to another stock while translating
    if (!state.stockData || state.stockData.symbol !== sym) return;

    let changed = false;
    for (const it of allItems) {
      if (it.category === "analyst" && it.firm) continue;
      const rawTitle = (it.title || "").trim().slice(0, 320);
      const rawSnip = (it.snippet || "").trim().slice(0, 240);

      if (needsKoreanTranslation(it.ko_title || rawTitle) && trMap[rawTitle]) {
        it.ko_title = polishKoreanFinance(trMap[rawTitle]);
        changed = true;
      }
      if (needsKoreanTranslation(it.ko_summary || rawSnip)) {
        const koSnip = rawSnip && trMap[rawSnip] ? polishKoreanFinance(trMap[rawSnip]) : "";
        const sourceName = it.source || "외신";
        if (it.category === "sns") {
          it.ko_summary =
            koSnip && koSnip !== it.ko_title
              ? koSnip
              : `${sourceName}에서 언급된 커뮤니티 반응·루머입니다. 상세 댓글과 맥락은 아래 원문에서 확인하세요.`;
        } else {
          it.ko_summary =
            koSnip && koSnip !== it.ko_title
              ? koSnip
              : `${sourceName} 보도 기사입니다. 본문 전문은 아래 원문 보기 링크에서 확인하세요.`;
        }
        changed = true;
      }
    }

    if (changed) {
      renderFeed();
    }
  }

  // ---- Stock Loading (Fast Overview First, Lazy Feed On Scroll) ----
  async function loadStock(symbol, forceRefresh = false) {
    const sym = (symbol || "NVDA").toUpperCase().trim();
    state.currentSymbol = sym;
    state.feedLoadedForSymbol = null;
    state.feedLoading = false;
    state.feedItemsById = {};
    saveDeviceLastSymbol(sym);
    renderWatchlist();

    $("errorBox").classList.add("hidden");
    $("loadingTitle").textContent = `${sym} 시세와 AI 핵심 브리핑을 빠르게 불러오는 중...`;
    $("loadingSub").textContent = "실시간 주가 · 컨센서스 · 핵심 이슈를 먼저 표시합니다.";
    $("loadingBanner").classList.remove("hidden");

    // Reset feed area to lazy state
    $("feedGrid").innerHTML = "";
    $("snsNotice").classList.add("hidden");
    $("countAll").textContent = "-";
    $("countNews").textContent = "-";
    $("countSns").textContent = "-";
    $("countAnalyst").textContent = "-";

    try {
      const data = await apiFetch(
        `/api/stock/${encodeURIComponent(sym)}/overview?refresh=${forceRefresh ? "true" : "false"}`
      );
      state.stockData = { ...data, news: [], sns: [], analyst: [] };
      renderOverview(state.stockData);
      showFeedLazyPrompt();
      // Translate top issue in browser if Render server IP got rate-limited
      ensureTopIssueKorean(state.stockData);
    } catch (err) {
      $("errorBox").textContent = `⚠️ ${err.message}`;
      $("errorBox").classList.remove("hidden");
    } finally {
      $("loadingBanner").classList.add("hidden");
    }
  }

  function showFeedLazyPrompt() {
    $("feedLazyBox").classList.remove("hidden");
    $("feedLazyPrompt").classList.remove("hidden");
    $("feedLazyLoading").classList.add("hidden");
  }

  async function loadFeedIfNeeded(forceRefresh = false) {
    const sym = state.currentSymbol;
    if (!sym || state.feedLoading) return;
    if (!forceRefresh && state.feedLoadedForSymbol === sym) return;

    state.feedLoading = true;
    $("feedLazyBox").classList.remove("hidden");
    $("feedLazyPrompt").classList.add("hidden");
    $("feedLazyLoading").classList.remove("hidden");

    try {
      const feed = await apiFetch(
        `/api/stock/${encodeURIComponent(sym)}/feed?refresh=${forceRefresh ? "true" : "false"}`
      );
      if (state.currentSymbol !== sym || !state.stockData) return;

      state.stockData.news = feed.news || [];
      state.stockData.sns = feed.sns || [];
      state.stockData.analyst = feed.analyst || [];
      state.stockData.sources_status = {
        ...(state.stockData.sources_status || {}),
        ...(feed.sources_status || {}),
      };
      if (feed.quote?.analyst_count && !state.stockData.quote.analyst_count) {
        state.stockData.quote = { ...state.stockData.quote, ...feed.quote };
      }
      state.feedLoadedForSymbol = sym;

      // Refresh source pills & counts
      const st = state.stockData.sources_status || {};
      $("srcYahoo").classList.toggle("ok", !!st.yahoo_finance);
      $("srcGNews").classList.toggle("ok", !!st.google_news);
      $("srcReddit").classList.toggle("ok", !!st.reddit);
      $("srcStocktwits").classList.toggle("ok", !!st.stocktwits);

      const nCnt = state.stockData.news.length;
      const sCnt = state.stockData.sns.length;
      const aCnt = state.stockData.analyst.length;
      $("countAll").textContent = nCnt + sCnt + aCnt;
      $("countNews").textContent = nCnt;
      $("countSns").textContent = sCnt;
      $("countAnalyst").textContent = aCnt;

      $("feedLazyBox").classList.add("hidden");
      renderFeed();
      ensureKoreanTranslations(state.stockData);
    } catch (err) {
      $("feedLazyLoading").classList.add("hidden");
      $("feedLazyPrompt").classList.remove("hidden");
      showToast(`피드를 불러오지 못했습니다: ${err.message}`);
    } finally {
      state.feedLoading = false;
    }
  }

  async function ensureTopIssueKorean(data) {
    if (!data || data.using_gemini) return;
    const ti = data.ai_briefing?.top_issue;
    if (!ti) return;
    const texts = [];
    if (needsKoreanTranslation(ti.title)) texts.push(ti.title);
    if (needsKoreanTranslation(ti.summary)) texts.push(ti.summary);
    if (!texts.length) return;
    const trMap = await clientBatchTranslate(texts);
    if (!state.stockData || state.stockData.symbol !== data.symbol) return;
    if (trMap[ti.title]) {
      ti.title = polishKoreanFinance(trMap[ti.title]);
      $("topIssueTitle").textContent = ti.title;
    }
    if (trMap[ti.summary]) {
      ti.summary = polishKoreanFinance(trMap[ti.summary]);
      $("topIssueSummary").textContent = ti.summary;
    }
  }

  function triggerTickFlash(el, prevVal, nextVal) {
    if (prevVal == null || nextVal == null || prevVal === nextVal) return;
    el.classList.remove("tick-flash-up", "tick-flash-down");
    void el.offsetWidth;
    el.classList.add(nextVal > prevVal ? "tick-flash-up" : "tick-flash-down");
  }

  function formatBriefingPriceLine(q) {
    if (q.price == null) return "시세 확인 중";
    let line = `$${Number(q.price).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    if (q.change_pct != null) {
      const move = q.change_pct > 0 ? "상승" : q.change_pct < 0 ? "하락" : "보합";
      const sign = q.change_pct > 0 ? "+" : "";
      line += ` (전일 대비 ${sign}${Number(q.change_pct).toFixed(2)}% ${move})`;
    }
    const ext = q.extended;
    if (ext && ext.price != null && ext.status === "OPEN") {
      const lbl = (ext.session || "").includes("PRE") ? "프리마켓" : "애프터마켓";
      const pctStr = ext.change_pct != null ? ` (${ext.change_pct >= 0 ? "+" : ""}${Number(ext.change_pct).toFixed(2)}%)` : "";
      line += ` · ${lbl} $${Number(ext.price).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${pctStr}`;
    }
    return line;
  }

  function renderPriceSection(q) {
    const sess = q.session_state || "closed";
    const badge = $("sessionBadge");
    const badgeText = $("sessionBadgeText");
    badge.className = `session-badge ${sess}`;
    if (sess === "regular") badgeText.textContent = "본장 실시간";
    else if (sess === "pre") badgeText.textContent = "프리마켓 실시간";
    else if (sess === "after") badgeText.textContent = "애프터마켓 실시간";
    else badgeText.textContent = "장 마감 (종가)";

    $("regularLabel").textContent = sess === "regular" ? "본장 실시간" : "본장 종가";

    const priceEl = $("heroPrice");
    priceEl.textContent =
      q.price != null
        ? `$${Number(q.price).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
        : "시세 없음";
    triggerTickFlash(priceEl, state.lastRegularPrice, q.price);
    state.lastRegularPrice = q.price;

    const chEl = $("heroChange");
    if (q.change != null && q.change_pct != null) {
      const sign = q.change >= 0 ? "+" : "";
      chEl.textContent = `${sign}${Number(q.change).toFixed(2)} (${sign}${Number(q.change_pct).toFixed(2)}%)`;
      chEl.className = `price-change ${q.change >= 0 ? "up" : "down"}`;
    } else {
      chEl.textContent = "-";
      chEl.className = "price-change";
    }

    const ext = q.extended;
    const extRow = $("extendedPriceRow");
    if (ext && ext.price != null) {
      const isPre = (ext.session || "").includes("PRE");
      const isOpen = ext.status === "OPEN";
      $("extendedLabel").textContent = isPre
        ? isOpen ? "🌅 프리마켓 실시간" : "🌅 프리장 마감"
        : isOpen ? "🌙 애프터마켓 실시간" : "🌙 애프터장 마감";

      const extPriceEl = $("extendedPrice");
      extPriceEl.textContent = `$${Number(ext.price).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      triggerTickFlash(extPriceEl, state.lastExtendedPrice, ext.price);
      state.lastExtendedPrice = ext.price;

      const extChEl = $("extendedChange");
      if (ext.change != null && ext.change_pct != null) {
        const sign = ext.change >= 0 ? "+" : "";
        extChEl.textContent = `${sign}${Number(ext.change).toFixed(2)} (${sign}${Number(ext.change_pct).toFixed(2)}%)`;
        extChEl.className = `extended-change ${ext.change >= 0 ? "up" : "down"}`;
      } else {
        extChEl.textContent = "";
        extChEl.className = "extended-change";
      }
      extRow.classList.remove("hidden");
    } else {
      extRow.classList.add("hidden");
      state.lastExtendedPrice = null;
    }
  }

  async function pollLiveQuote() {
    if (!state.liveAutoRefresh || document.visibilityState !== "visible") return;
    const sym = state.currentSymbol;
    if (!sym || !state.stockData) return;
    try {
      const live = await apiFetch(`/api/quote/${encodeURIComponent(sym)}`);
      if (live.symbol !== state.currentSymbol) return;
      if (live.price != null) {
        state.stockData.quote = {
          ...state.stockData.quote,
          price: live.price,
          previous_close: live.previous_close ?? state.stockData.quote.previous_close,
          change: live.change ?? state.stockData.quote.change,
          change_pct: live.change_pct ?? state.stockData.quote.change_pct,
          market_status: live.market_status || state.stockData.quote.market_status,
          extended: live.extended || state.stockData.quote.extended,
          session_state: live.session_state || state.stockData.quote.session_state,
        };
        renderPriceSection(state.stockData.quote);
        $("briefingPriceLine").textContent = formatBriefingPriceLine(state.stockData.quote);
        const t = new Date();
        $("lastUpdated").textContent = `실시간 시세: ${t.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`;
      }
    } catch (_) {}
  }

  function startLivePolling() {
    clearInterval(state.liveTimer);
    if (!state.liveAutoRefresh) return;
    state.liveTimer = setInterval(pollLiveQuote, 10000);
  }

  function renderOverview(data) {
    const q = data.quote || {};
    $("stockHero").classList.remove("hidden");
    $("briefingCard").classList.remove("hidden");
    $("feedTabs").classList.remove("hidden");

    $("heroSymbol").textContent = data.symbol;
    if (q.kr_name) {
      $("heroKrName").textContent = q.kr_name;
      $("heroKrName").classList.remove("hidden");
    } else {
      $("heroKrName").classList.add("hidden");
    }
    if (q.sector) {
      $("heroSector").textContent = q.sector;
      $("heroSector").classList.remove("hidden");
    } else {
      $("heroSector").classList.add("hidden");
    }
    $("heroCompany").textContent = q.name || data.symbol;

    // Price + Pre/After-hours Live section
    state.lastRegularPrice = null;
    state.lastExtendedPrice = null;
    renderPriceSection(q);
    startLivePolling();

    const metaParts = [];
    const capText = formatMarketCap(q.market_cap);
    if (capText) metaParts.push(capText);
    if (q.week52_low != null && q.week52_high != null) {
      metaParts.push(`52주 $${q.week52_low.toFixed(1)} ~ $${q.week52_high.toFixed(1)}`);
    }
    $("heroRangeMeta").textContent = metaParts.join(" · ");

    renderSparkline(q.sparkline || []);

    // Consensus
    const recKey = (q.recommendation_key || "").toLowerCase();
    const recEl = $("consensusBadge");
    recEl.textContent = REC_KEY_LABELS[recKey] || (recKey ? recKey.toUpperCase() : "집계 중");
    recEl.className = "consensus-badge " + (recKey.includes("buy") ? "bullish" : recKey.includes("sell") || recKey.includes("under") ? "bearish" : "");

    if (q.target_mean != null) {
      $("targetMean").textContent = `$${q.target_mean.toFixed(2)}`;
      if (q.price) {
        const upside = ((q.target_mean - q.price) / q.price) * 100;
        const upEl = $("targetUpside");
        upEl.textContent = `${upside >= 0 ? "+" : ""}${upside.toFixed(1)}%`;
        upEl.className = `upside-tag ${upside >= 0 ? "up" : "down"}`;
      } else {
        $("targetUpside").textContent = "";
      }
      const rangeBits = [];
      if (q.target_low != null && q.target_high != null) {
        rangeBits.push(`최저 $${q.target_low.toFixed(0)} ~ 최고 $${q.target_high.toFixed(0)}`);
      }
      if (q.analyst_count) rangeBits.push(`애널리스트 ${q.analyst_count}명`);
      $("targetRange").textContent = rangeBits.join(" · ");
    } else {
      $("targetMean").textContent = "정보 없음";
      $("targetUpside").textContent = "";
      $("targetRange").textContent = "월가 목표주가 집계 없음";
    }

    // Sources status
    const st = data.sources_status || {};
    $("srcYahoo").classList.toggle("ok", !!st.yahoo_finance);
    $("srcGNews").classList.toggle("ok", !!st.google_news);
    $("srcReddit").classList.toggle("ok", !!st.reddit);
    $("srcStocktwits").classList.toggle("ok", !!st.stocktwits);

    const fetchedDate = data.fetched_at ? new Date(data.fetched_at) : new Date();
    $("lastUpdated").textContent = `업데이트: ${fetchedDate.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" })}`;

    // Focused AI Korean Comprehensive Briefing (Price, % Change, Consensus, TP, #1 Core Issue)
    const br = data.ai_briefing || {};
    const sent = br.overall_sentiment || "neutral";
    const sentBadge = $("overallSentimentBadge");
    sentBadge.textContent = OVERALL_SENTIMENT_LABELS[sent] || "중립";
    sentBadge.className = `sentiment-pill ${sent}`;

    $("aiModeBadge").textContent = data.ai_mode || "무료 자동 번역·요약";
    $("upgradeAiHintBtn").classList.toggle("hidden", !!data.using_gemini);
    $("briefingPriceLine").textContent = br.price_line || "-";
    $("briefingConsensusLine").textContent = br.consensus_line || "-";

    const ti = br.top_issue || {};
    $("topIssueSource").textContent = ti.source || "";
    $("topIssueTime").textContent = ti.published_label || "";
    $("topIssueTitle").textContent = ti.title || "주요 이슈 요약";
    const sumEl = $("topIssueSummary");
    if (ti.summary && ti.summary.trim() !== (ti.title || "").trim()) {
      sumEl.textContent = ti.summary;
      sumEl.classList.remove("hidden");
    } else {
      sumEl.textContent = "";
      sumEl.classList.add("hidden");
    }
    updateWatchToggleBtn();
  }

  function renderFeed() {
    const data = state.stockData;
    if (!data) return;

    const tab = state.currentTab;
    $("snsNotice").classList.toggle("hidden", tab !== "sns");

    let items = [];
    if (tab === "news") items = data.news || [];
    else if (tab === "sns") items = data.sns || [];
    else if (tab === "analyst") items = data.analyst || [];
    else {
      // Interleave top analyst + news + sns cleanly in "all"
      const a = data.analyst || [];
      const n = data.news || [];
      const s = data.sns || [];
      const maxLen = Math.max(a.length, n.length, s.length);
      for (let i = 0; i < maxLen; i++) {
        if (a[i]) items.push(a[i]);
        if (n[i]) items.push(n[i]);
        if (s[i]) items.push(s[i]);
      }
    }

    const grid = $("feedGrid");
    if (!items.length) {
      grid.innerHTML = `<div class="empty-state">현재 이 카테고리에서 수집된 최신 항목이 없습니다. 잠시 후 새로고침해 보세요.</div>`;
      return;
    }

    state.feedItemsById = {};
    items.forEach((it) => {
      state.feedItemsById[it.id] = it;
    });

    grid.innerHTML = items
      .map((it) => {
        const cat = it.category || "news";
        const sent = it.sentiment || "neutral";
        const catText =
          cat === "analyst" ? `📊 ${it.source_badge || "애널리스트"}` :
          cat === "sns" ? `💬 ${it.source_badge || "SNS·루머"}` :
          `📰 ${it.source_badge || "최신 뉴스"}`;

        let analystBar = "";
        if (cat === "analyst" && it.firm) {
          const gradeStr =
            it.from_grade && it.to_grade && it.from_grade !== it.to_grade
              ? `${escapeHtml(it.from_grade)} → ${escapeHtml(it.to_grade)}`
              : escapeHtml(it.to_grade || "-");
          const ptStr =
            it.price_target != null && it.price_target > 0
              ? it.prior_price_target != null && it.prior_price_target > 0 && it.prior_price_target !== it.price_target
                ? `$${it.prior_price_target} → $${it.price_target}`
                : `$${it.price_target}`
              : "";
          analystBar = `
            <div class="analyst-metrics-bar">
              <span class="analyst-chip">기관: <strong>${escapeHtml(it.firm)}</strong></span>
              <span class="analyst-chip">의견: <strong>${gradeStr}</strong></span>
              ${ptStr ? `<span class="analyst-chip">목표가: <strong>${ptStr}</strong></span>` : ""}
            </div>`;
        }

        const primaryUrl = it.url || data.quote?.yahoo_url || "#";
        const extraLink = it.analysis_url
          ? `<a href="${escapeHtml(it.analysis_url)}" target="_blank" rel="noopener noreferrer" class="secondary-link" data-no-modal="1">Yahoo 애널리스트 ↗</a>`
          : "";

        const origTitleLine =
          it.title && !isMostlyKorean(it.title)
            ? `<div class="card-original-en">원제: ${escapeHtml(it.title)}</div>`
            : "";

        return `
          <article class="feed-card" data-item-id="${escapeHtml(it.id)}" role="button" tabindex="0" title="클릭해서 한글 번역 기사 읽기">
            <div class="card-meta-row">
              <span class="cat-badge ${cat}">${escapeHtml(catText)}</span>
              <span class="sentiment-pill ${sent}">${escapeHtml(SENTIMENT_LABELS[sent] || "중립")}</span>
              <span class="card-source">${escapeHtml(it.source || "")}</span>
              <span class="card-time">${escapeHtml(it.published_label || "")}</span>
            </div>
            <h3 class="card-title">${escapeHtml(it.ko_title || it.title)}</h3>
            ${analystBar}
            <p class="card-summary">${escapeHtml(it.ko_summary || "")}</p>
            ${origTitleLine}
            <div class="card-footer">
              <span class="card-read-hint">📖 한글 기사 읽기</span>
              <div style="display:flex;align-items:center;gap:8px;">
                ${extraLink}
                <a href="${escapeHtml(primaryUrl)}" target="_blank" rel="noopener noreferrer" class="source-link-btn" data-no-modal="1">
                  원문 보기 ↗
                </a>
              </div>
            </div>
          </article>`;
      })
      .join("");

    grid.querySelectorAll(".feed-card").forEach((card) => {
      card.addEventListener("click", (e) => {
        if (e.target.closest("[data-no-modal='1']")) return;
        const it = state.feedItemsById[card.dataset.itemId];
        if (it) openArticleReader(it);
      });
    });
  }

  // ---- Korean Translated Article Reader Modal ----
  function closeArticleModal() {
    $("articleModalBackdrop").classList.add("hidden");
  }

  async function openArticleReader(item) {
    const cat = item.category || "news";
    const badgeEl = $("articleModalBadge");
    badgeEl.className = `cat-badge ${cat}`;
    badgeEl.textContent =
      cat === "analyst" ? "📊 애널리스트" : cat === "sns" ? "💬 X·SNS 루머" : "📰 최신 뉴스";

    $("articleModalSource").textContent = item.source || "";
    $("articleModalTime").textContent = item.published_label || "";
    $("articleModalTitle").textContent = item.ko_title || item.title || "기사 보기";

    const origEl = $("articleModalOrigTitle");
    if (item.title && !isMostlyKorean(item.title)) {
      origEl.textContent = `원제: ${item.title}`;
      origEl.classList.remove("hidden");
    } else {
      origEl.classList.add("hidden");
    }

    const url = item.url || state.stockData?.quote?.yahoo_url || "#";
    $("articleOriginalLink").href = url;
    $("articleGoogleTranslateLink").href =
      url.startsWith("http")
        ? `https://translate.google.com/translate?sl=auto&tl=ko&u=${encodeURIComponent(url)}`
        : "#";

    $("articleModalBody").innerHTML = "";
    $("articlePartialNotice").classList.add("hidden");
    $("articleModalLoading").classList.remove("hidden");
    $("articleModalBackdrop").classList.remove("hidden");

    try {
      const qs = new URLSearchParams({
        url,
        title: item.title || item.ko_title || "",
        source: item.source || "",
        fallback_summary: item.ko_summary || item.snippet || "",
      });
      const art = await apiFetch(`/api/article?${qs.toString()}`);

      let koTitle = art.ko_title || item.ko_title || item.title || "";
      let paras = Array.isArray(art.ko_paragraphs) ? [...art.ko_paragraphs] : [];

      // Browser-side Korean translation safety net if Render IP failed to translate any paragraph
      const needTr = [];
      const titleKey = String(koTitle || "").trim().slice(0, 320);
      if (titleKey && !isMostlyKorean(titleKey)) needTr.push(titleKey);
      paras.forEach((p) => {
        const pk = String(p || "").trim().slice(0, 320);
        if (pk && !isMostlyKorean(pk)) needTr.push(pk);
      });
      if (needTr.length) {
        const trMap = await clientBatchTranslate(needTr);
        if (trMap[titleKey]) koTitle = polishKoreanFinance(trMap[titleKey]);
        paras = paras.map((p) => {
          const pk = String(p || "").trim().slice(0, 320);
          return trMap[pk] ? polishKoreanFinance(trMap[pk]) : p;
        });
      }

      $("articleModalTitle").textContent = koTitle;
      if (!paras.length) {
        paras = [item.ko_summary || "본문을 직접 불러올 수 없는 외부 기사입니다."];
      }
      $("articleModalBody").innerHTML = paras
        .map((p) => `<p>${escapeHtml(p)}</p>`)
        .join("");

      if (art.google_translate_url) {
        $("articleGoogleTranslateLink").href = art.google_translate_url;
      }
      $("articlePartialNotice").classList.toggle("hidden", !art.is_partial);
    } catch (err) {
      $("articleModalBody").innerHTML = `<p>${escapeHtml(item.ko_summary || "기사를 불러오지 못했습니다.")}</p>`;
      $("articlePartialNotice").classList.remove("hidden");
    } finally {
      $("articleModalLoading").classList.add("hidden");
    }
  }

  // ---- Alert Modal ("알림을 받아보시겠어요?") ----
  function openAlertModal(preselectSymbol = null) {
    if (preselectSymbol) {
      state.selectedAlertSymbols.add(preselectSymbol);
    }
    populateAlertForm();
    $("alertFeedback").classList.add("hidden");

    // Always show the friendly "알림을 받아보시겠어요?" prompt first when not yet enabled,
    // or show prompt when clicking the bell if user hasn't configured webhook yet.
    const cfg = state.settings.notifications || {};
    const hasConfigured =
      cfg.enabled ||
      !!cfg.discord_webhook_url ||
      !!cfg.telegram_bot_token ||
      !!cfg.slack_webhook_url;

    if (hasConfigured) {
      $("alertStepPrompt").classList.add("hidden");
      $("alertStepConfig").classList.remove("hidden");
    } else {
      $("alertStepPrompt").classList.remove("hidden");
      $("alertStepConfig").classList.add("hidden");
    }

    $("alertModalBackdrop").classList.remove("hidden");
  }

  function closeAlertModal() {
    $("alertModalBackdrop").classList.add("hidden");
  }

  function selectChannelUI(channel) {
    state.selectedChannel = channel;
    document.querySelectorAll(".app-choice").forEach((el) => {
      el.classList.toggle("active", el.dataset.channel === channel);
    });
    $("cfgDiscord").classList.toggle("hidden", channel !== "discord");
    $("cfgTelegram").classList.toggle("hidden", channel !== "telegram");
    $("cfgSlack").classList.toggle("hidden", channel !== "slack");
  }

  function populateAlertForm() {
    const n = state.settings.notifications || {};
    $("notifEnabledToggle").checked = !!n.enabled;
    $("notifEnabledLabel").textContent = n.enabled ? "켜짐" : "꺼짐";
    selectChannelUI(n.channel || "discord");

    $("discordWebhookInput").value = n.discord_webhook_url || "";
    $("telegramTokenInput").value = n.telegram_bot_token || "";
    $("telegramChatIdInput").value = n.telegram_chat_id || "";
    $("slackWebhookInput").value = n.slack_webhook_url || "";

    $("chkAlertAnalyst").checked = n.alert_analyst !== false;
    $("chkAlertNews").checked = n.alert_news !== false;
    $("chkAlertSns").checked = n.alert_sns !== false;
    $("intervalSelect").value = String(n.interval_minutes || 30);

    renderAlertSymbolPicker();
  }

  function renderAlertSymbolPicker() {
    const picker = $("alertSymbolPicker");
    const allSyms = Array.from(
      new Set([...(state.settings.watchlist || []), state.currentSymbol, ...state.selectedAlertSymbols])
    ).filter(Boolean);

    picker.innerHTML = allSyms
      .map(
        (sym) => `
      <button type="button" class="sym-toggle ${state.selectedAlertSymbols.has(sym) ? "selected" : ""}" data-sym="${escapeHtml(sym)}">
        ${state.selectedAlertSymbols.has(sym) ? "✓ " : ""}${escapeHtml(sym)}
      </button>`
      )
      .join("");

    picker.querySelectorAll(".sym-toggle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const s = btn.dataset.sym;
        if (state.selectedAlertSymbols.has(s)) state.selectedAlertSymbols.delete(s);
        else state.selectedAlertSymbols.add(s);
        renderAlertSymbolPicker();
      });
    });
  }

  function collectAlertFormSettings(forceEnable = null) {
    const enabled = forceEnable !== null ? forceEnable : $("notifEnabledToggle").checked;
    return {
      enabled,
      channel: state.selectedChannel,
      discord_webhook_url: $("discordWebhookInput").value.trim(),
      telegram_bot_token: $("telegramTokenInput").value.trim(),
      telegram_chat_id: $("telegramChatIdInput").value.trim(),
      slack_webhook_url: $("slackWebhookInput").value.trim(),
      alert_analyst: $("chkAlertAnalyst").checked,
      alert_news: $("chkAlertNews").checked,
      alert_sns: $("chkAlertSns").checked,
      interval_minutes: Number($("intervalSelect").value) || 30,
      subscribed_symbols: Array.from(state.selectedAlertSymbols),
    };
  }

  function showAlertFeedback(msg, isOk) {
    const el = $("alertFeedback");
    el.textContent = msg;
    el.className = `feedback-msg ${isOk ? "ok" : "err"}`;
    el.classList.remove("hidden");
  }

  async function testNotification() {
    const btn = $("testAlertBtn");
    btn.disabled = true;
    btn.textContent = "전송 중...";
    try {
      const payload = {
        symbol: state.currentSymbol,
        settings: collectAlertFormSettings(true),
      };
      const res = await apiFetch("/api/notifications/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      showAlertFeedback(`✅ ${res.message}`, true);
    } catch (err) {
      showAlertFeedback(`⚠️ ${err.message}`, false);
    } finally {
      btn.disabled = false;
      btn.textContent = "🧪 테스트 알림 보내기";
    }
  }

  async function saveNotificationSettings() {
    const btn = $("saveAlertBtn");
    btn.disabled = true;
    try {
      // Automatically turn ON if user filled a webhook/token and hasn't explicitly toggled off
      const draft = collectAlertFormSettings();
      const hasCred =
        (draft.channel === "discord" && draft.discord_webhook_url) ||
        (draft.channel === "telegram" && draft.telegram_bot_token && draft.telegram_chat_id) ||
        (draft.channel === "slack" && draft.slack_webhook_url);
      if (hasCred && !state.settings.notifications.enabled && !draft.enabled) {
        draft.enabled = true;
        $("notifEnabledToggle").checked = true;
        $("notifEnabledLabel").textContent = "켜짐";
      }
      const res = await apiFetch("/api/settings/notifications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(draft),
      });
      state.settings.notifications = res.notifications;
      saveDeviceNotifications(res.notifications);
      updateAlertIndicator();
      showAlertFeedback("✅ 알림 설정이 저장되었습니다!", true);
      showToast("알림 설정이 저장되었습니다.");
    } catch (err) {
      showAlertFeedback(`⚠️ ${err.message}`, false);
    } finally {
      btn.disabled = false;
    }
  }

  async function sendBriefingNow() {
    const n = state.settings.notifications || {};
    const hasCred =
      (n.channel === "discord" && n.discord_webhook_url) ||
      (n.channel === "telegram" && n.telegram_bot_token && n.telegram_chat_id) ||
      (n.channel === "slack" && n.slack_webhook_url);
    if (!hasCred) {
      openAlertModal(state.currentSymbol);
      showToast("먼저 알림 받을 앱(Discord/Telegram/Slack)을 연결해 주세요!");
      return;
    }
    const btn = $("sendNowBtn");
    btn.disabled = true;
    btn.textContent = "전송 중...";
    try {
      const res = await apiFetch(`/api/notifications/send-briefing/${encodeURIComponent(state.currentSymbol)}`, {
        method: "POST",
      });
      showToast(`🚀 ${res.message}`);
    } catch (err) {
      showToast(`⚠️ ${err.message}`);
    } finally {
      btn.disabled = false;
      btn.textContent = "📤 지금 보내기";
    }
  }

  // ---- Settings Modal (AI Key & Mobile URL) ----
  function openSettingsModal() {
    $("aiFeedback").classList.add("hidden");
    $("geminiKeyInput").value = "";
    updateAiStatusUI();
    $("settingsModalBackdrop").classList.remove("hidden");
  }

  function closeSettingsModal() {
    $("settingsModalBackdrop").classList.add("hidden");
  }

  async function saveAiKey() {
    const key = $("geminiKeyInput").value.trim();
    const btn = $("saveAiBtn");
    btn.disabled = true;
    try {
      await apiFetch("/api/settings/ai", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ gemini_api_key: key }),
      });
      await loadSettings();
      const fb = $("aiFeedback");
      fb.textContent = key
        ? "✅ 무료 Gemini API 키가 저장되었습니다! 현재 종목을 다시 요약합니다."
        : "✅ 키가 제거되어 기본 무료 자동 번역·요약 모드로 전환되었습니다.";
      fb.className = "feedback-msg ok";
      fb.classList.remove("hidden");
      loadStock(state.currentSymbol, false);
    } catch (err) {
      const fb = $("aiFeedback");
      fb.textContent = `⚠️ ${err.message}`;
      fb.className = "feedback-msg err";
      fb.classList.remove("hidden");
    } finally {
      btn.disabled = false;
    }
  }

  // ---- Event Wiring ----
  function initEvents() {
    $("brandHome").addEventListener("click", () => loadStock(state.settings.watchlist[0] || "NVDA"));
    $("toggleWatchBtn").addEventListener("click", toggleWatchlistCurrent);
    $("refreshBtn").addEventListener("click", () => loadStock(state.currentSymbol, true));
    $("sendNowBtn").addEventListener("click", sendBriefingNow);
    $("liveToggleBtn").addEventListener("click", () => {
      state.liveAutoRefresh = !state.liveAutoRefresh;
      try {
        localStorage.setItem(LS_KEYS.liveAuto, state.liveAutoRefresh ? "1" : "0");
      } catch (_) {}
      const btn = $("liveToggleBtn");
      btn.classList.toggle("active", state.liveAutoRefresh);
      btn.textContent = state.liveAutoRefresh ? "⚡ 실시간 ON" : "⏸ 실시간 OFF";
      if (state.liveAutoRefresh) {
        pollLiveQuote();
        startLivePolling();
        showToast("실시간 시세 자동 갱신(10초)을 켰습니다.");
      } else {
        clearInterval(state.liveTimer);
        showToast("실시간 시세 자동 갱신을 일시정지했습니다.");
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && state.liveAutoRefresh) {
        pollLiveQuote();
      }
    });

    // Tabs (clicking a tab also triggers lazy feed load if not loaded yet)
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.currentTab = btn.dataset.tab;
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        if (state.feedLoadedForSymbol !== state.currentSymbol) {
          loadFeedIfNeeded();
        } else {
          renderFeed();
        }
      });
    });

    // Lazy-load feed when user scrolls down or clicks "지금 불러오기"
    $("loadFeedNowBtn").addEventListener("click", () => loadFeedIfNeeded());

    function maybeTriggerScrollLoad() {
      if (!state.stockData || state.feedLoading || state.feedLoadedForSymbol === state.currentSymbol) return;
      const box = $("feedLazyBox");
      if (!box || box.classList.contains("hidden")) return;
      const rect = box.getBoundingClientRect();
      if (rect.top <= window.innerHeight + 120 && window.scrollY > 30) {
        loadFeedIfNeeded();
      }
    }
    window.addEventListener("scroll", maybeTriggerScrollLoad, { passive: true });
    window.addEventListener(
      "wheel",
      (e) => {
        if (e.deltaY > 15 && state.stockData && state.feedLoadedForSymbol !== state.currentSymbol && !state.feedLoading) {
          const box = $("feedLazyBox");
          if (box && !box.classList.contains("hidden") && box.getBoundingClientRect().top <= window.innerHeight + 160) {
            loadFeedIfNeeded();
          }
        }
      },
      { passive: true }
    );

    // Top issue box in AI Briefing -> open Korean article reader
    $("briefingTopIssueBox").addEventListener("click", () => {
      const ti = state.stockData?.ai_briefing?.top_issue;
      if (!ti || !ti.url) return;
      openArticleReader({
        category: "news",
        source: ti.source,
        published_label: ti.published_label,
        title: ti.original_title || ti.title,
        ko_title: ti.title,
        ko_summary: ti.summary,
        url: ti.url,
      });
    });

    // Pro Candlestick Chart Modal (lazy-loaded on click so initial page load has 0 lag)
    let chartScriptPromise = null;
    function openProChart() {
      const sym = state.currentSymbol;
      const kr = state.stockData?.quote?.kr_name || "";
      if (window.USStockProChart) {
        window.USStockProChart.open(sym, kr);
        return;
      }
      if (!chartScriptPromise) {
        chartScriptPromise = new Promise((resolve, reject) => {
          const s = document.createElement("script");
          s.src = "/static/chart.js";
          s.async = true;
          s.onload = resolve;
          s.onerror = reject;
          document.head.appendChild(s);
        });
      }
      chartScriptPromise
        .then(() => window.USStockProChart && window.USStockProChart.open(sym, kr))
        .catch(() => showToast("차트 모듈을 불러오지 못했습니다."));
    }
    $("openProChartBox").addEventListener("click", openProChart);

    // Article Reader Modal close
    $("closeArticleModalBtn").addEventListener("click", closeArticleModal);
    $("articleModalBackdrop").addEventListener("click", (e) => {
      if (e.target === $("articleModalBackdrop")) closeArticleModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        if (window.USStockProChart) window.USStockProChart.close();
        closeArticleModal();
        closeAlertModal();
        closeSettingsModal();
      }
    });

    // Alert modal
    $("openAlertBtn").addEventListener("click", () => openAlertModal());
    $("heroAlertBtn").addEventListener("click", () => openAlertModal(state.currentSymbol));
    $("closeAlertModalBtn").addEventListener("click", closeAlertModal);
    $("confirmAlertNoBtn").addEventListener("click", closeAlertModal);
    $("confirmAlertYesBtn").addEventListener("click", () => {
      $("alertStepPrompt").classList.add("hidden");
      $("alertStepConfig").classList.remove("hidden");
    });
    $("alertModalBackdrop").addEventListener("click", (e) => {
      if (e.target === $("alertModalBackdrop")) closeAlertModal();
    });

    document.querySelectorAll(".app-choice").forEach((btn) => {
      btn.addEventListener("click", () => selectChannelUI(btn.dataset.channel));
    });
    $("notifEnabledToggle").addEventListener("change", (e) => {
      $("notifEnabledLabel").textContent = e.target.checked ? "켜짐" : "꺼짐";
    });
    $("testAlertBtn").addEventListener("click", testNotification);
    $("saveAlertBtn").addEventListener("click", saveNotificationSettings);

    // Settings modal
    $("openSettingsBtn").addEventListener("click", openSettingsModal);
    $("upgradeAiHintBtn").addEventListener("click", openSettingsModal);
    $("closeSettingsModalBtn").addEventListener("click", closeSettingsModal);
    $("settingsModalBackdrop").addEventListener("click", (e) => {
      if (e.target === $("settingsModalBackdrop")) closeSettingsModal();
    });
    $("saveAiBtn").addEventListener("click", saveAiKey);
    $("copyMobileUrlBtn").addEventListener("click", async () => {
      const url = $("mobileUrlText").textContent;
      try {
        await navigator.clipboard.writeText(url);
        showToast(`모바일 주소가 복사되었습니다: ${url}`);
      } catch (_) {
        showToast(url);
      }
    });
  }

  // ---- Boot ----
  async function boot() {
    try {
      const savedLive = localStorage.getItem(LS_KEYS.liveAuto);
      if (savedLive === "0") {
        state.liveAutoRefresh = false;
        const btn = $("liveToggleBtn");
        btn.classList.remove("active");
        btn.textContent = "⏸ 실시간 OFF";
      }
    } catch (_) {}

    initSearch();
    initEvents();
    await Promise.all([loadSettings(), loadServerInfo()]);
    const savedLast = readDeviceLastSymbol();
    const firstWatch = (state.settings.watchlist && state.settings.watchlist[0]) || "";
    const initial = savedLast || firstWatch || "NVDA";
    await loadStock(initial);
  }

  boot();
})();
