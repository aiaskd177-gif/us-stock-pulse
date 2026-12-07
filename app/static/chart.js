(() => {
  const LS_CHART_PREFS = "usp_chart_prefs_v1";

  const DEFAULT_PREFS = {
    tf: "1d",
    showVolume: true,
    showRsi: true,
    showStoch: false,
    showMacd: false,
    ma: [
      { period: 5, enabled: true, color: "#facc15" },
      { period: 20, enabled: true, color: "#fb7185" },
      { period: 60, enabled: true, color: "#34d399" },
      { period: 120, enabled: false, color: "#c084fc" },
      { period: 200, enabled: false, color: "#38bdf8" },
    ],
    rsiPeriod: 14,
    stochK: 14,
    stochSlowK: 3,
    stochSlowD: 3,
    macdFast: 12,
    macdSlow: 26,
    macdSignal: 9,
  };

  function loadPrefs() {
    try {
      const raw = localStorage.getItem(LS_CHART_PREFS);
      if (!raw) return structuredClone(DEFAULT_PREFS);
      const parsed = JSON.parse(raw);
      return {
        ...structuredClone(DEFAULT_PREFS),
        ...parsed,
        ma: Array.isArray(parsed.ma) && parsed.ma.length === 5 ? parsed.ma : structuredClone(DEFAULT_PREFS.ma),
      };
    } catch (_) {
      return structuredClone(DEFAULT_PREFS);
    }
  }

  function savePrefs(p) {
    try {
      localStorage.setItem(LS_CHART_PREFS, JSON.stringify(p));
    } catch (_) {}
  }

  // ---- Pure-JS Technical Indicator Math (< 1ms for 500 bars) ----
  function calcSMA(candles, period) {
    const p = Math.max(1, Number(period) || 5);
    const out = [];
    let sum = 0;
    for (let i = 0; i < candles.length; i++) {
      sum += candles[i].close;
      if (i >= p) sum -= candles[i - p].close;
      if (i >= p - 1) {
        out.push({ time: candles[i].time, value: Number((sum / p).toFixed(3)) });
      }
    }
    return out;
  }

  function calcEMAValues(values, period) {
    const p = Math.max(1, Number(period) || 12);
    const k = 2 / (p + 1);
    const out = new Array(values.length).fill(null);
    let ema = null;
    for (let i = 0; i < values.length; i++) {
      const v = values[i];
      if (v == null) continue;
      if (ema === null) {
        ema = v;
      } else {
        ema = v * k + ema * (1 - k);
      }
      out[i] = ema;
    }
    return out;
  }

  function calcRSI(candles, period = 14) {
    const p = Math.max(2, Number(period) || 14);
    if (candles.length <= p) return [];
    let avgGain = 0;
    let avgLoss = 0;
    for (let i = 1; i <= p; i++) {
      const diff = candles[i].close - candles[i - 1].close;
      if (diff >= 0) avgGain += diff;
      else avgLoss -= diff;
    }
    avgGain /= p;
    avgLoss /= p;

    const out = [];
    const firstRsi = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
    out.push({ time: candles[p].time, value: Number(firstRsi.toFixed(2)) });

    for (let i = p + 1; i < candles.length; i++) {
      const diff = candles[i].close - candles[i - 1].close;
      const gain = diff > 0 ? diff : 0;
      const loss = diff < 0 ? -diff : 0;
      avgGain = (avgGain * (p - 1) + gain) / p;
      avgLoss = (avgLoss * (p - 1) + loss) / p;
      const rsi = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
      out.push({ time: candles[i].time, value: Number(rsi.toFixed(2)) });
    }
    return out;
  }

  function calcSlowStochastic(candles, kPeriod = 14, slowK = 3, slowD = 3) {
    const kp = Math.max(2, Number(kPeriod) || 14);
    const sk = Math.max(1, Number(slowK) || 3);
    const sd = Math.max(1, Number(slowD) || 3);
    if (candles.length < kp) return { kLine: [], dLine: [] };

    const fastK = [];
    for (let i = kp - 1; i < candles.length; i++) {
      let hh = -Infinity;
      let ll = Infinity;
      for (let j = i - kp + 1; j <= i; j++) {
        if (candles[j].high > hh) hh = candles[j].high;
        if (candles[j].low < ll) ll = candles[j].low;
      }
      const denom = hh - ll;
      const fk = denom > 0 ? ((candles[i].close - ll) / denom) * 100 : 50;
      fastK.push({ time: candles[i].time, val: fk });
    }

    const kLine = [];
    let sumK = 0;
    for (let i = 0; i < fastK.length; i++) {
      sumK += fastK[i].val;
      if (i >= sk) sumK -= fastK[i - sk].val;
      if (i >= sk - 1) {
        kLine.push({ time: fastK[i].time, value: Number((sumK / sk).toFixed(2)) });
      }
    }

    const dLine = [];
    let sumD = 0;
    for (let i = 0; i < kLine.length; i++) {
      sumD += kLine[i].value;
      if (i >= sd) sumD -= kLine[i - sd].value;
      if (i >= sd - 1) {
        dLine.push({ time: kLine[i].time, value: Number((sumD / sd).toFixed(2)) });
      }
    }
    return { kLine, dLine };
  }

  function calcMACD(candles, fast = 12, slow = 26, signal = 9) {
    const f = Math.max(2, Number(fast) || 12);
    const s = Math.max(f + 1, Number(slow) || 26);
    const sig = Math.max(2, Number(signal) || 9);
    if (candles.length < s) return { macdLine: [], signalLine: [], histLine: [] };

    const closes = candles.map((c) => c.close);
    const emaFast = calcEMAValues(closes, f);
    const emaSlow = calcEMAValues(closes, s);
    const macdRaw = closes.map((_, i) =>
      emaFast[i] != null && emaSlow[i] != null ? emaFast[i] - emaSlow[i] : null
    );
    const sigRaw = calcEMAValues(macdRaw, sig);

    const macdLine = [];
    const signalLine = [];
    const histLine = [];
    for (let i = s - 1; i < candles.length; i++) {
      if (macdRaw[i] == null || sigRaw[i] == null) continue;
      const m = Number(macdRaw[i].toFixed(3));
      const sg = Number(sigRaw[i].toFixed(3));
      const h = Number((m - sg).toFixed(3));
      const t = candles[i].time;
      macdLine.push({ time: t, value: m });
      signalLine.push({ time: t, value: sg });
      histLine.push({
        time: t,
        value: h,
        color: h >= 0 ? "rgba(16, 185, 129, 0.65)" : "rgba(244, 63, 94, 0.65)",
      });
    }
    return { macdLine, signalLine, histLine };
  }

  // ---- Dynamic Script Loader for Lightweight Charts ----
  let _lwcPromise = null;
  function ensureLightweightCharts() {
    if (window.LightweightCharts) return Promise.resolve(window.LightweightCharts);
    if (_lwcPromise) return _lwcPromise;
    _lwcPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "/static/vendor/lightweight-charts.js";
      s.async = true;
      s.onload = () =>
        window.LightweightCharts
          ? resolve(window.LightweightCharts)
          : reject(new Error("차트 엔진 초기화 실패"));
      s.onerror = () => reject(new Error("차트 엔진을 불러오지 못했습니다."));
      document.head.appendChild(s);
    });
    return _lwcPromise;
  }

  // ---- Pro Chart Modal Controller ----
  const $ = (id) => document.getElementById(id);

  const chartState = {
    prefs: loadPrefs(),
    symbol: "NVDA",
    krName: "",
    candles: [],
    intraday: false,
    charts: [],
    resizeObserver: null,
    syncing: false,
    wired: false,
  };

  function formatVol(v) {
    if (!v) return "0";
    if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
    if (v >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
    return String(v);
  }

  function destroyCharts() {
    if (chartState.resizeObserver) {
      chartState.resizeObserver.disconnect();
      chartState.resizeObserver = null;
    }
    chartState.charts.forEach((ch) => {
      try {
        ch.remove();
      } catch (_) {}
    });
    chartState.charts = [];
    $("proMainChart").innerHTML = "";
    $("proRsiChart").innerHTML = "";
    $("proStochChart").innerHTML = "";
    $("proMacdChart").innerHTML = "";
  }

  function baseChartOptions(container, height, showTimeAxis) {
    return {
      width: container.clientWidth || 800,
      height,
      layout: {
        background: { type: "solid", color: "#0b1120" },
        textColor: "#94a3b8",
        fontFamily: '"Pretendard", "Malgun Gothic", sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(148, 163, 184, 0.08)" },
        horzLines: { color: "rgba(148, 163, 184, 0.08)" },
      },
      crosshair: {
        mode: window.LightweightCharts.CrosshairMode.Normal,
        vertLine: { color: "rgba(56, 189, 248, 0.45)", labelBackgroundColor: "#1e293b" },
        horzLine: { color: "rgba(56, 189, 248, 0.45)", labelBackgroundColor: "#1e293b" },
      },
      rightPriceScale: {
        borderColor: "rgba(148, 163, 184, 0.16)",
        scaleMargins: { top: 0.08, bottom: 0.08 },
      },
      timeScale: {
        visible: showTimeAxis,
        borderColor: "rgba(148, 163, 184, 0.16)",
        timeVisible: chartState.intraday,
        secondsVisible: false,
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
    };
  }

  function updateOhlcvBar(candle, maSnapshot = []) {
    const el = $("proOhlcvBar");
    if (!candle) {
      el.innerHTML = "";
      return;
    }
    const isUp = candle.close >= candle.open;
    const cls = isUp ? "up" : "down";
    const maHtml = maSnapshot
      .map(
        (m) => `<span style="color:${m.color};font-weight:700;">MA${m.period} ${m.value.toFixed(2)}</span>`
      )
      .join("");
    el.innerHTML = `
      <span>시 <strong>$${candle.open.toFixed(2)}</strong></span>
      <span>고 <strong class="up">$${candle.high.toFixed(2)}</strong></span>
      <span>저 <strong class="down">$${candle.low.toFixed(2)}</strong></span>
      <span>종 <strong class="${cls}">$${candle.close.toFixed(2)}</strong></span>
      <span>거래량 <strong>${formatVol(candle.volume)}</strong></span>
      ${maHtml}
    `;
  }

  function renderAllPanes() {
    destroyCharts();
    const LWC = window.LightweightCharts;
    const candles = chartState.candles;
    if (!LWC || !candles.length) return;

    const p = chartState.prefs;
    const activeSubPanes = [p.showRsi, p.showStoch, p.showMacd].filter(Boolean).length;
    const isMobile = window.innerWidth <= 640;
    const mainHeight = isMobile
      ? Math.max(250, 340 - activeSubPanes * 30)
      : Math.max(300, 440 - activeSubPanes * 45);
    const subHeight = isMobile ? 115 : 132;

    $("proRsiPane").classList.toggle("hidden", !p.showRsi);
    $("proStochPane").classList.toggle("hidden", !p.showStoch);
    $("proMacdPane").classList.toggle("hidden", !p.showMacd);

    const lastPaneIsMain = activeSubPanes === 0;
    const lastPaneIsRsi = p.showRsi && !p.showStoch && !p.showMacd;
    const lastPaneIsStoch = p.showStoch && !p.showMacd;
    const lastPaneIsMacd = p.showMacd;

    // 1. Main Candlestick + MA + Volume Chart
    const mainEl = $("proMainChart");
    const mainChart = LWC.createChart(mainEl, baseChartOptions(mainEl, mainHeight, lastPaneIsMain));
    const candleSeries = mainChart.addCandlestickSeries({
      upColor: "#10b981",
      downColor: "#f43f5e",
      borderUpColor: "#10b981",
      borderDownColor: "#f43f5e",
      wickUpColor: "#10b981",
      wickDownColor: "#f43f5e",
    });
    candleSeries.setData(candles);

    // Volume histogram at bottom 20% of main chart
    if (p.showVolume) {
      const volSeries = mainChart.addHistogramSeries({
        priceFormat: { type: "volume" },
        priceScaleId: "",
      });
      volSeries.priceScale().applyOptions({
        scaleMargins: { top: 0.8, bottom: 0 },
      });
      volSeries.setData(
        candles.map((c) => ({
          time: c.time,
          value: c.volume || 0,
          color: c.close >= c.open ? "rgba(16, 185, 129, 0.28)" : "rgba(244, 63, 94, 0.28)",
        }))
      );
      mainChart.priceScale("right").applyOptions({
        scaleMargins: { top: 0.06, bottom: 0.22 },
      });
    }

    // Moving Averages
    const maSeriesList = [];
    for (const maCfg of p.ma) {
      if (!maCfg.enabled || !maCfg.period || maCfg.period < 1) continue;
      const maData = calcSMA(candles, maCfg.period);
      if (!maData.length) continue;
      const s = mainChart.addLineSeries({
        color: maCfg.color,
        lineWidth: 1.6,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
      });
      s.setData(maData);
      maSeriesList.push({ period: maCfg.period, color: maCfg.color, series: s, data: maData });
    }

    const candleByTime = new Map(candles.map((c) => [c.time, c]));
    const latestMa = maSeriesList.map((m) => ({
      period: m.period,
      color: m.color,
      value: m.data[m.data.length - 1].value,
    }));
    updateOhlcvBar(candles[candles.length - 1], latestMa);

    mainChart.subscribeCrosshairMove((param) => {
      if (!param || !param.time) {
        updateOhlcvBar(candles[candles.length - 1], latestMa);
        return;
      }
      const c = candleByTime.get(param.time);
      if (!c) return;
      const snap = [];
      for (const m of maSeriesList) {
        const pt = param.seriesData.get(m.series);
        if (pt && pt.value != null) snap.push({ period: m.period, color: m.color, value: pt.value });
      }
      updateOhlcvBar(c, snap);
    });

    const allCharts = [{ chart: mainChart, el: mainEl }];

    // 2. RSI Sub-pane
    if (p.showRsi) {
      const rsiEl = $("proRsiChart");
      const rsiChart = LWC.createChart(rsiEl, baseChartOptions(rsiEl, subHeight, lastPaneIsRsi));
      const rsiData = calcRSI(candles, p.rsiPeriod);
      const rsiSeries = rsiChart.addLineSeries({
        color: "#a855f7",
        lineWidth: 1.8,
        priceLineVisible: false,
      });
      rsiSeries.setData(rsiData);
      rsiSeries.createPriceLine({ price: 70, color: "rgba(244, 63, 94, 0.55)", lineWidth: 1, lineStyle: 2, axisLabelVisible: true });
      rsiSeries.createPriceLine({ price: 30, color: "rgba(16, 185, 129, 0.55)", lineWidth: 1, lineStyle: 2, axisLabelVisible: true });
      const lastRsi = rsiData.length ? rsiData[rsiData.length - 1].value : "-";
      $("proRsiLabel").textContent = `RSI (${p.rsiPeriod})  ·  현재 ${lastRsi}`;
      allCharts.push({ chart: rsiChart, el: rsiEl });
    }

    // 3. Slow Stochastic Sub-pane
    if (p.showStoch) {
      const stEl = $("proStochChart");
      const stChart = LWC.createChart(stEl, baseChartOptions(stEl, subHeight, lastPaneIsStoch));
      const { kLine, dLine } = calcSlowStochastic(candles, p.stochK, p.stochSlowK, p.stochSlowD);
      const kSeries = stChart.addLineSeries({ color: "#38bdf8", lineWidth: 1.7, priceLineVisible: false });
      const dSeries = stChart.addLineSeries({ color: "#f59e0b", lineWidth: 1.5, priceLineVisible: false });
      kSeries.setData(kLine);
      dSeries.setData(dLine);
      kSeries.createPriceLine({ price: 80, color: "rgba(244, 63, 94, 0.5)", lineWidth: 1, lineStyle: 2, axisLabelVisible: true });
      kSeries.createPriceLine({ price: 20, color: "rgba(16, 185, 129, 0.5)", lineWidth: 1, lineStyle: 2, axisLabelVisible: true });
      const lk = kLine.length ? kLine[kLine.length - 1].value : "-";
      const ld = dLine.length ? dLine[dLine.length - 1].value : "-";
      $("proStochLabel").textContent = `스토캐스틱 슬로 (${p.stochK}, ${p.stochSlowK}, ${p.stochSlowD})  ·  %K ${lk} / %D ${ld}`;
      allCharts.push({ chart: stChart, el: stEl });
    }

    // 4. MACD Sub-pane
    if (p.showMacd) {
      const mEl = $("proMacdChart");
      const mChart = LWC.createChart(mEl, baseChartOptions(mEl, subHeight, lastPaneIsMacd));
      const { macdLine, signalLine, histLine } = calcMACD(candles, p.macdFast, p.macdSlow, p.macdSignal);
      const histSeries = mChart.addHistogramSeries({ priceLineVisible: false });
      const macdSeries = mChart.addLineSeries({ color: "#38bdf8", lineWidth: 1.6, priceLineVisible: false });
      const sigSeries = mChart.addLineSeries({ color: "#f59e0b", lineWidth: 1.5, priceLineVisible: false });
      histSeries.setData(histLine);
      macdSeries.setData(macdLine);
      sigSeries.setData(signalLine);
      const lm = macdLine.length ? macdLine[macdLine.length - 1].value : "-";
      const ls = signalLine.length ? signalLine[signalLine.length - 1].value : "-";
      $("proMacdLabel").textContent = `MACD (${p.macdFast}, ${p.macdSlow}, ${p.macdSignal})  ·  MACD ${lm} / Signal ${ls}`;
      allCharts.push({ chart: mChart, el: mEl });
    }

    // Sync visible logical range smoothly across all panes
    allCharts.forEach(({ chart }) => {
      chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (!range || chartState.syncing) return;
        chartState.syncing = true;
        allCharts.forEach(({ chart: other }) => {
          if (other !== chart) {
            try {
              other.timeScale().setVisibleLogicalRange(range);
            } catch (_) {}
          }
        });
        chartState.syncing = false;
      });
    });

    // Show clean recent window (last ~90 bars on daily/intraday, or fit all on yearly)
    if (candles.length > 95 && chartState.prefs.tf !== "1y") {
      mainChart.timeScale().setVisibleLogicalRange({
        from: candles.length - 95,
        to: candles.length + 3,
      });
    } else {
      mainChart.timeScale().fitContent();
    }

    chartState.charts = allCharts.map((x) => x.chart);

    // Responsive width resize observer
    chartState.resizeObserver = new ResizeObserver(() => {
      allCharts.forEach(({ chart, el }) => {
        if (el.clientWidth > 0) chart.applyOptions({ width: el.clientWidth });
      });
    });
    chartState.resizeObserver.observe(mainEl);
  }

  function renderToolbarState() {
    const p = chartState.prefs;
    document.querySelectorAll(".chart-tf-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tf === p.tf);
    });

    // MA toggle pills
    const maWrap = $("proMaToggles");
    maWrap.innerHTML = p.ma
      .map(
        (m, idx) => `
      <button type="button" class="ind-chip ${m.enabled ? "active" : ""}" data-ma-idx="${idx}" style="--chip-color:${m.color}">
        <span class="ind-dot" style="background:${m.color}"></span>MA${m.period}
      </button>`
      )
      .join("");
    maWrap.querySelectorAll(".ind-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.maIdx);
        chartState.prefs.ma[idx].enabled = !chartState.prefs.ma[idx].enabled;
        savePrefs(chartState.prefs);
        renderToolbarState();
        renderAllPanes();
      });
    });

    $("toggleIndVol").classList.toggle("active", p.showVolume);
    $("toggleIndRsi").classList.toggle("active", p.showRsi);
    $("toggleIndStoch").classList.toggle("active", p.showStoch);
    $("toggleIndMacd").classList.toggle("active", p.showMacd);

    // Populate custom settings inputs
    p.ma.forEach((m, i) => {
      const inp = $(`cfgMa${i}`);
      if (inp) inp.value = m.period;
    });
    $("cfgRsiPeriod").value = p.rsiPeriod;
    $("cfgStochK").value = p.stochK;
    $("cfgStochSlowK").value = p.stochSlowK;
    $("cfgStochSlowD").value = p.stochSlowD;
    $("cfgMacdFast").value = p.macdFast;
    $("cfgMacdSlow").value = p.macdSlow;
    $("cfgMacdSignal").value = p.macdSignal;
  }

  async function loadChartData(tf) {
    chartState.prefs.tf = tf;
    savePrefs(chartState.prefs);
    renderToolbarState();

    $("proChartLoading").classList.remove("hidden");
    $("proChartError").classList.add("hidden");
    try {
      await ensureLightweightCharts();
      const resp = await fetch(`/api/chart/${encodeURIComponent(chartState.symbol)}?tf=${encodeURIComponent(tf)}`);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.candles || !data.candles.length) {
        throw new Error(data.detail || "해당 시간대의 봉 차트 데이터를 불러오지 못했습니다.");
      }
      chartState.candles = data.candles;
      chartState.intraday = !!data.intraday;
      $("proChartMeta").textContent = `${data.source || "Yahoo Finance"} · ${data.candles.length}개 캔들`;
      renderAllPanes();
    } catch (err) {
      $("proChartError").textContent = `⚠️ ${err.message}`;
      $("proChartError").classList.remove("hidden");
    } finally {
      $("proChartLoading").classList.add("hidden");
    }
  }

  function wireChartEventsOnce() {
    if (chartState.wired) return;
    chartState.wired = true;

    $("closeChartModalBtn").addEventListener("click", closeChartModal);
    $("chartModalBackdrop").addEventListener("click", (e) => {
      if (e.target === $("chartModalBackdrop")) closeChartModal();
    });

    document.querySelectorAll(".chart-tf-btn").forEach((btn) => {
      btn.addEventListener("click", () => loadChartData(btn.dataset.tf));
    });

    const toggleFlag = (key) => {
      chartState.prefs[key] = !chartState.prefs[key];
      savePrefs(chartState.prefs);
      renderToolbarState();
      renderAllPanes();
    };
    $("toggleIndVol").addEventListener("click", () => toggleFlag("showVolume"));
    $("toggleIndRsi").addEventListener("click", () => toggleFlag("showRsi"));
    $("toggleIndStoch").addEventListener("click", () => toggleFlag("showStoch"));
    $("toggleIndMacd").addEventListener("click", () => toggleFlag("showMacd"));

    $("toggleChartCfgBtn").addEventListener("click", () => {
      $("proChartSettingsPanel").classList.toggle("hidden");
    });

    $("applyChartCfgBtn").addEventListener("click", () => {
      const p = chartState.prefs;
      p.ma.forEach((m, i) => {
        const val = parseInt($(`cfgMa${i}`).value, 10);
        if (val >= 1 && val <= 500) m.period = val;
      });
      p.rsiPeriod = Math.min(100, Math.max(2, parseInt($("cfgRsiPeriod").value, 10) || 14));
      p.stochK = Math.min(100, Math.max(2, parseInt($("cfgStochK").value, 10) || 14));
      p.stochSlowK = Math.min(50, Math.max(1, parseInt($("cfgStochSlowK").value, 10) || 3));
      p.stochSlowD = Math.min(50, Math.max(1, parseInt($("cfgStochSlowD").value, 10) || 3));
      p.macdFast = Math.min(100, Math.max(2, parseInt($("cfgMacdFast").value, 10) || 12));
      p.macdSlow = Math.min(200, Math.max(p.macdFast + 1, parseInt($("cfgMacdSlow").value, 10) || 26));
      p.macdSignal = Math.min(100, Math.max(2, parseInt($("cfgMacdSignal").value, 10) || 9));
      savePrefs(p);
      renderToolbarState();
      renderAllPanes();
      $("proChartSettingsPanel").classList.add("hidden");
    });

    $("resetChartCfgBtn").addEventListener("click", () => {
      const currentTf = chartState.prefs.tf;
      chartState.prefs = { ...structuredClone(DEFAULT_PREFS), tf: currentTf };
      savePrefs(chartState.prefs);
      renderToolbarState();
      renderAllPanes();
    });
  }

  function closeChartModal() {
    $("chartModalBackdrop").classList.add("hidden");
    destroyCharts();
  }

  window.USStockProChart = {
    open(symbol, krName = "") {
      wireChartEventsOnce();
      chartState.symbol = (symbol || "NVDA").toUpperCase();
      chartState.krName = krName || "";
      $("proChartTitle").textContent = krName
        ? `${chartState.symbol} (${krName}) 전문 봉차트`
        : `${chartState.symbol} 전문 봉차트`;
      $("proChartSettingsPanel").classList.add("hidden");
      $("chartModalBackdrop").classList.remove("hidden");
      loadChartData(chartState.prefs.tf || "1d");
    },
    close: closeChartModal,
  };
})();
