(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = { apiBase: localStorage.getItem("ctaq_api_base") || "", assets: [], instruments: [], snapshot: null, compare: null };
  const exchanges = ["binance", "bybit", "bitget", "okx"];
  const labels = {binance:"Binance",bybit:"Bybit",bitget:"Bitget",okx:"OKX"};
  const money = (v, digits=2) => v == null || !Number.isFinite(Number(v)) ? "—" : new Intl.NumberFormat("en-US",{maximumFractionDigits:digits}).format(Number(v));
  const compact = (v) => v == null || !Number.isFinite(Number(v)) ? "—" : new Intl.NumberFormat("en-US",{notation:"compact",maximumFractionDigits:2}).format(Number(v));
  const price = (v) => v == null || !Number.isFinite(Number(v)) ? "—" : Number(v).toLocaleString("en-US",{maximumFractionDigits:Number(v)<1?6:2});
  const pct = (v) => v == null || !Number.isFinite(Number(v)) ? "—" : (Number(v)*100).toFixed(4)+"%";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const toast = (message) => { const el=$("toast"); el.textContent=message; el.classList.add("show"); clearTimeout(toast.timer); toast.timer=setTimeout(()=>el.classList.remove("show"),3200); };
  const api = (path) => state.apiBase.replace(/\/$/,"") + path;
  async function request(path) {
    if (!state.apiBase) throw new Error("API URL not configured. Open Settings and add your backend URL.");
    const response = await fetch(api(path), {headers:{"Accept":"application/json"}});
    if (!response.ok) {
      let detail="HTTP "+response.status;
      try {
        const body=await response.json();
        const payload=body.detail;
        if (payload && typeof payload==="object") {
          const reasons=[...(payload.blocking_reasons||[]),...(payload.warnings||[])];
          const sample=payload.closed_candle_count==null?"":"Closed candles: "+payload.closed_candle_count;
          detail=[payload.message||("HTTP "+response.status),sample,...reasons].filter(Boolean).join(" · ");
        } else if (payload) detail=String(payload);
      } catch {}
      throw new Error(detail);
    }
    return response.json();
  }
  function setApiStatus(connected, label) {
    const el=$("apiIndicator"); el.classList.toggle("connected",!!connected);
    el.querySelector("span").textContent=label || (connected?"API connected":"API not connected");
  }
  function logActivity(title, detail) {
    const host=$("activityList"); if(!host) return;
    const item=document.createElement("div"); item.className="activity-item";
    item.innerHTML='<span class="activity-dot"></span><div><b></b><small></small></div><time>NOW</time>';
    item.querySelector("b").textContent=title; item.querySelector("small").textContent=detail;
    host.prepend(item); while(host.children.length>4) host.lastElementChild.remove();
  }
  function showView(name) {
    document.querySelectorAll(".view").forEach(v=>v.classList.toggle("active",v.id==="view-"+name));
    document.querySelectorAll(".nav-item").forEach(b=>b.classList.toggle("active",b.dataset.view===name));
    const titles={overview:"Overview",discovery:"Coin discovery",instruments:"Instrument mapping",markets:"Market data",analysis:"Analysis lab",compare:"Exchange comparison",system:"System status",settings:"Settings"};
    $("pageTitle").textContent=titles[name]||"Overview";
    $("sidebar").classList.remove("open");
    if(name==="settings") $("apiBase").value=state.apiBase;
    if(name==="markets" && !state.snapshot) drawEmptyChart();
  }
  document.querySelectorAll(".nav-item").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
  document.querySelectorAll("[data-go]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.go)));
  $("mobileMenu").addEventListener("click",()=>$("sidebar").classList.toggle("open"));
  document.addEventListener("click",e=>{if(window.innerWidth<760 && $("sidebar").classList.contains("open") && !$("sidebar").contains(e.target) && e.target!==$("mobileMenu")) $("sidebar").classList.remove("open");});
  function updateClock(){ $("clock").textContent=new Intl.DateTimeFormat("en-GB",{timeZone:"UTC",hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false}).format(new Date())+" UTC"; }
  updateClock(); setInterval(updateClock,1000);

  async function checkHealth(silent=false) {
    try {
      const data=await request("/api/health"); setApiStatus(true,"API connected");
      $("healthBanner").innerHTML='<span class="health-orb ok"></span><div><b>Backend reachable</b><small>Mode: '+esc(data.mode)+' · Last checked '+new Date().toLocaleTimeString()+'</small></div>';
      $("serviceStatus").innerHTML='<div><span>FastAPI backend</span><b class="state state-ready">ONLINE</b></div><div><span>Market data providers</span><b class="state state-pending">CHECK ON REQUEST</b></div><div><span>SQLite persistence</span><b class="state state-partial">LOCAL BACKEND</b></div><div><span>Live execution</span><b class="state state-ready">DISABLED</b></div>';
      if(!silent) toast("Backend health check successful.");
      logActivity("Backend health check","API reachable · research mode");
      return true;
    } catch(err) {
      setApiStatus(false,"API unavailable");
      $("healthBanner").innerHTML='<span class="health-orb bad"></span><div><b>Backend unavailable</b><small>'+esc(err.message)+'</small></div>';
      $("serviceStatus").innerHTML='<div><span>FastAPI backend</span><b class="state state-pending">UNAVAILABLE</b></div><div><span>Market data providers</span><b class="state state-pending">NOT CHECKED</b></div><div><span>SQLite persistence</span><b class="state state-pending">NOT CHECKED</b></div><div><span>Live execution</span><b class="state state-ready">DISABLED</b></div>';
      if(!silent) toast(err.message);
      return false;
    }
  }
  $("checkHealth").addEventListener("click",()=>checkHealth());

  function renderAssets() {
    const term=$("assetSearch").value.trim().toLowerCase();
    const filtered=state.assets.filter(a=>(!term || (a.name+" "+a.symbol).toLowerCase().includes(term)));
    $("discoveryCount").textContent=filtered.length+" shown";
    $("assetRows").innerHTML=filtered.length?filtered.map(a=>{
      const reasons=(a.exclusion_reasons||[]).join(", ");
      return '<tr><td><div class="asset-name">'+esc(a.name)+'</div><div class="asset-sub">'+esc(a.asset_id)+'</div></td><td><span class="coin-symbol">'+esc(a.symbol)+'</span></td><td>$'+compact(a.market_cap_usd)+'</td><td>$'+compact(a.volume_24h_usd)+'</td><td>$'+price(a.price_usd)+'</td><td>'+(a.excluded?'<span class="state state-partial" title="'+esc(reasons)+'">EXCLUDED</span>':'<span class="state state-ready">CANDIDATE</span>')+'</td></tr>';
    }).join(""):'<tr><td colspan="6" class="empty-cell">No assets match this search.</td></tr>';
  }
  async function loadDiscovery() {
    $("assetRows").innerHTML='<tr><td colspan="6" class="empty-cell">Loading asset universe…</td></tr>';
    try {
      const params=new URLSearchParams({per_page:$("pageSize").value,page:"1",include_excluded:String($("includeExcluded").checked)});
      const data=await request("/api/discovery?"+params.toString());
      state.assets=data.assets||[]; $("discoverySource").textContent=data.source||"SOURCE";
      $("metricAssets").textContent=money(data.count,0); $("metricAssetsNote").textContent="Retrieved from "+(data.source||"provider");
      renderAssets(); logActivity("Asset discovery refreshed",(data.count||0)+" assets returned");
      setApiStatus(true,"API connected");
    } catch(err) {
      $("assetRows").innerHTML='<tr><td colspan="6" class="empty-cell">'+esc(err.message)+'</td></tr>';
      toast(err.message);
    }
  }
  $("loadDiscovery").addEventListener("click",loadDiscovery);
  $("assetSearch").addEventListener("input",renderAssets);
  $("pageSize").addEventListener("change",loadDiscovery);
  $("includeExcluded").addEventListener("change",loadDiscovery);


  function renderInstruments() {
    const term=$("instrumentSearch").value.trim().toLowerCase();
    const mapping=$("instrumentMappingFilter").value;
    const exchange=$("instrumentExchangeFilter").value;
    const filtered=state.instruments.filter(item=>{
      const identity=[item.base_asset,item.canonical_name,item.canonical_symbol,item.native_symbol,item.exchange,
        ...(item.canonical_candidates||[]).map(x=>x.name)].join(" ").toLowerCase();
      return (!term||identity.includes(term))
        &&(mapping==="all"||item.canonical_mapping_status===mapping)
        &&(exchange==="all"||item.exchange===exchange);
    });
    $("instrumentCount").textContent=filtered.length+" shown";
    $("instrumentRows").innerHTML=filtered.length?filtered.map(item=>{
      const mapStatus=String(item.canonical_mapping_status||"unmatched").toUpperCase();
      const mapClass=item.canonical_mapping_status==="matched"?"state-ready":item.canonical_mapping_status==="ambiguous"?"state-partial":"state-pending";
      let identity=item.canonical_name?esc(item.canonical_name)+" <span class='coin-symbol'>("+esc(item.base_asset)+")</span>":esc(item.base_asset||"—");
      if(item.canonical_mapping_status==="ambiguous"){
        const names=(item.canonical_candidates||[]).map(x=>x.name).filter(Boolean).join(", ");
        identity+="<div class='asset-sub'>Candidates: "+esc(names||"multiple matches")+"</div>";
      }
      const unit=item.order_quantity_unit==="base_asset"?"Base asset":item.order_quantity_unit==="contracts"?"Contracts":esc(item.order_quantity_unit||"—");
      const quantity=(item.quantity_step==null?"—":price(item.quantity_step))+" / "+(item.min_order_quantity==null?"—":price(item.min_order_quantity));
      let contractValue=item.contract_value==null?"Not published":price(item.contract_value)+" "+esc(item.contract_value_currency||"");
      if(item.base_quantity_per_contract!=null) contractValue+=" <span class='asset-sub'>Base / contract: "+price(item.base_quantity_per_contract)+"</span>";
      if(item.contract_multiplier!=null) contractValue+=" <span class='asset-sub'>Multiplier: "+price(item.contract_multiplier)+"</span>";
      const exchangeName=labels[item.exchange]||item.exchange;
      const spec=item.specification_completeness==="complete_for_basic_order_sizing"?"COMPLETE BASIC":"PARTIAL";
      const specClass=item.specification_completeness==="complete_for_basic_order_sizing"?"state-ready":"state-partial";
      return '<tr><td><div class="asset-name">'+identity+'</div><span class="state '+mapClass+'">'+mapStatus+'</span></td>'
        +'<td><b>'+esc(exchangeName)+'</b><div class="asset-sub">'+esc(item.native_symbol||"")+'</div></td>'
        +'<td>'+esc(String(item.contract_type||"—").replaceAll("_"," "))+'</td>'
        +'<td>'+esc(item.status||"—")+'</td><td>'+unit+'</td><td>'+quantity+'</td><td>'+(item.price_tick_size==null?"—":price(item.price_tick_size))+'</td>'
        +'<td>'+contractValue+'</td><td><span class="state '+specClass+'">'+spec+'</span></td></tr>';
    }).join(""):'<tr><td colspan="9" class="empty-cell">No instruments match these filters.</td></tr>';
  }
  async function loadInstruments() {
    $("instrumentRows").innerHTML='<tr><td colspan="9" class="empty-cell">Fetching asset identities and exchange contract specifications…</td></tr>';
    $("instrumentSource").textContent="LOADING";
    try {
      const data=await request("/api/instruments?per_page=250&page=1");
      state.instruments=data.instruments||[];
      const summary=data.summary||{};
      $("instrumentSummary").innerHTML=[
        ["USDT PERPETUALS",money(summary.total,0)],
        ["UNIQUE MATCHES",money(summary.matched,0)],
        ["AMBIGUOUS TICKERS",money(summary.ambiguous,0)],
        ["ORDER-SIZING SPECS",money(summary.complete_for_basic_order_sizing,0)]
      ].map(([a,b])=>'<div class="summary-card card"><small>'+a+'</small><b>'+b+'</b></div>').join("");
      $("instrumentSource").textContent=data.source||"EXCHANGE METADATA";
      const venues=data.exchange_provider_status||{};
      const venueSummary=Object.entries(venues).map(([venue,info])=>{
        const name=labels[venue]||venue;
        const status=String(info.status||"unknown").toUpperCase();
        const count=Number(info.instrument_count||0);
        const detail=info.error?" — "+String(info.error).slice(0,220):"";
        return name+": "+status+" ("+count+")"+detail;
      }).join(" · ");
      const identity=data.identity_provider_status||{};
      const identitySummary="CoinGecko identity: "+String(identity.status||"unknown").toUpperCase()
        +(identity.cache_age_seconds!=null?" ("+Number(identity.cache_age_seconds).toLocaleString()+"s cache)":"")
        +(identity.warning?" — "+String(identity.warning).slice(0,220):"");
      const warnings=data.warnings||[];
      $("instrumentWarnings").textContent=[identitySummary,venueSummary,...warnings].filter(Boolean).join(" | ")
        ||"Provider status not supplied. Review the API response before relying on this registry.";
      $("instrumentFootnote").textContent="Metadata counts: "+Object.entries(data.exchange_metadata_counts||{}).map(([k,v])=>(labels[k]||k)+" "+v).join(" · ")+". Canonical IDs are linked only for unique exact ticker matches in the selected CoinGecko page. Provider status is shown above; an exchange error is not the same as zero eligible contracts.";
      renderInstruments();
      setApiStatus(true,"API connected");
      logActivity("Instrument registry loaded",state.instruments.length+" active USDT linear perpetuals");
    } catch(err) {
      $("instrumentSource").textContent="LOAD FAILED";
      $("instrumentRows").innerHTML='<tr><td colspan="9" class="empty-cell">'+esc(err.message)+'</td></tr>';
      $("instrumentWarnings").textContent=err.message;
      toast(err.message);
    }
  }
  $("loadInstruments").addEventListener("click",loadInstruments);
  $("instrumentSearch").addEventListener("input",renderInstruments);
  $("instrumentMappingFilter").addEventListener("change",renderInstruments);
  $("instrumentExchangeFilter").addEventListener("change",renderInstruments);

  function renderWatch(compare) {
    const venues=compare.venues||{};
    const rows=Object.entries(venues);
    $("watchRows").innerHTML=rows.length?rows.map(([venue,v])=>'<tr><td><b>'+esc(compare.symbol||"BTCUSDT")+'</b></td><td>'+labels[venue]+'</td><td>$'+price(v.last_price)+'</td><td>$'+compact(v.quote_volume_24h_usdt)+'</td><td>'+ (v.spread_bps==null?"—":money(v.spread_bps,2)+" bps")+'</td><td><span class="state '+(v.quality?.status==="ok"?"state-ready":"state-partial")+'">'+esc((v.quality?.status||"unknown").toUpperCase())+'</span></td></tr>').join(""):'<tr><td colspan="6" class="empty-cell">No venue snapshots received.</td></tr>';
    $("metricExchanges").textContent=rows.length+"/4"; $("metricExchangesNote").textContent="Public venue snapshots received";
  }
  async function refreshOverview() {
    try {
      const data=await request("/api/market/compare/BTCUSDT?interval=15m&limit=100&depth_limit=20");
      renderWatch(data);
      const symbols=["BTC","ETH","SOL","BNB","XRP"];
      try {
        const check=await request("/api/futures/verify?symbols="+symbols.join(","));
        $("metricFutures").textContent=(check.verified_symbols||[]).length;
        $("metricFuturesNote").textContent="Verified among 5 reference assets";
      } catch { $("metricFutures").textContent="—"; $("metricFuturesNote").textContent="Contract check unavailable"; }
      logActivity("Market overview refreshed",Object.keys(data.venues||{}).length+" exchange snapshots");
    } catch(err) { $("watchRows").innerHTML='<tr><td colspan="6" class="empty-cell">'+esc(err.message)+'</td></tr>'; }
  }
  $("refreshAll").addEventListener("click",async()=>{await checkHealth(true);await loadDiscovery();await refreshOverview();toast("Overview refresh completed.");});

  function drawEmptyChart() {
    const canvas=$("candleChart"); if(!canvas)return;
    const ctx=canvas.getContext("2d"),w=canvas.clientWidth||600,h=280,dpr=window.devicePixelRatio||1;
    canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);
    ctx.strokeStyle="#1d3448";ctx.lineWidth=1;
    for(let i=1;i<5;i++){const y=i*h/5;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();}
    ctx.fillStyle="#718aa1";ctx.font="11px Manrope";ctx.textAlign="center";ctx.fillText("Connect API and fetch a market snapshot to view candles",w/2,h/2);
  }
  function drawCandles(candles) {
    const canvas=$("candleChart"); if(!canvas)return;
    const w=canvas.clientWidth||600,h=280,dpr=window.devicePixelRatio||1;
    canvas.width=w*dpr;canvas.height=h*dpr;const ctx=canvas.getContext("2d");ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);
    if(!candles?.length){drawEmptyChart();return;}
    const pad={l:12,r:64,t:12,b:20},cw=w-pad.l-pad.r,ch=h-pad.t-pad.b;
    const lows=candles.map(c=>Number(c.low)),highs=candles.map(c=>Number(c.high));
    let min=Math.min(...lows),max=Math.max(...highs);if(max===min){max+=1;min-=1;}
    const gap=4,step=cw/candles.length,body=Math.max(2,Math.min(9,step-gap));
    const y=v=>pad.t+(max-v)/(max-min)*ch;
    ctx.strokeStyle="#1b3043";ctx.lineWidth=1;
    for(let i=0;i<=4;i++){const yy=pad.t+i*ch/4;ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(w-pad.r,yy);ctx.stroke();const val=max-(max-min)*i/4;ctx.fillStyle="#70879c";ctx.font="9px DM Mono";ctx.textAlign="left";ctx.fillText(price(val),w-pad.r+7,yy+3);}
    candles.forEach((c,i)=>{
      const x=pad.l+i*step+step/2,open=y(Number(c.open)),close=y(Number(c.close)),high=y(Number(c.high)),low=y(Number(c.low)),up=Number(c.close)>=Number(c.open);
      ctx.strokeStyle=up?"#65d9b6":"#ed7b86";ctx.fillStyle=ctx.strokeStyle;ctx.lineWidth=1;
      ctx.beginPath();ctx.moveTo(x,high);ctx.lineTo(x,low);ctx.stroke();
      const top=Math.min(open,close),height=Math.max(1,Math.abs(close-open));
      ctx.fillRect(x-body/2,top,body,height);
    });
  }
  function renderMarket(data) {
    state.snapshot=data;
    const t=data.ticker||{},d=data.derivatives||{},book=data.orderbook||{};
    $("marketKpis").innerHTML=[
      ["LAST PRICE","$"+price(t.last_price)],
      ["24H QUOTE VOLUME", "$"+compact(t.quote_volume_24h_usdt)],
      ["OPEN INTEREST",compact(d.open_interest_notional_estimate??d.open_interest)],
      ["FUNDING RATE",pct(d.funding_rate)]
    ].map(([a,b])=>'<div class="kpi card"><small>'+a+'</small><b>'+b+'</b></div>').join("");
    $("chartTitle").textContent=data.symbol+" · "+data.interval;
    $("candleStatus").textContent=(data.quality?.status||"UNKNOWN").toUpperCase();
    $("candleCount").textContent=(data.candles||[]).length+" candles";
    drawCandles(data.candles||[]);
    $("bookMetrics").innerHTML=[
      ["BEST BID",price(book.best_bid)],["BEST ASK",price(book.best_ask)],
      ["SPREAD",book.spread_bps==null?"—":money(book.spread_bps,2)+" bps"],
      ["VISIBLE DEPTH","$"+compact((book.bid_depth_notional||0)+(book.ask_depth_notional||0))],
      ["DEPTH IMBALANCE",book.depth_imbalance==null?"—":(book.depth_imbalance*100).toFixed(1)+"%"]
    ].map(([a,b])=>'<div><small>'+a+'</small><b>'+b+'</b></div>').join("");
    const quality=data.quality||{},freshness=quality.freshness||{},integrity=quality.integrity||{};
    const warnings=[...(quality.blocking_reasons||[]),...(quality.warnings||[]),
      ...Object.entries(quality.source_errors||{}).map(([k,v])=>k+": "+v)];
    const summary=[
      "QUALITY "+String(quality.status||"unknown").toUpperCase(),
      "Analysis eligible: "+(quality.analysis_eligible?"YES":"NO"),
      "Candle freshness: "+String(freshness.status||"unknown"),
      "Closed candle lag: "+(freshness.lag_intervals==null?"—":freshness.lag_intervals+" intervals"),
      "Missing candle intervals: "+(integrity.missing_intervals??"—"),
      "Invalid rows: "+(integrity.invalid_candle_rows??"—")
    ];
    $("marketQuality").textContent=[...summary,...warnings,"Snapshot only; not a streaming feed."].join(" · ");
    logActivity("Market snapshot loaded",data.exchange+" · "+data.symbol+" · "+data.interval);
  }
  async function loadMarket() {
    const symbol=$("marketSymbol").value.trim().toUpperCase(),exchange=$("marketExchange").value,interval=$("marketInterval").value,limit=$("marketLimit").value;
    if(!/^[A-Z0-9]{3,24}$/.test(symbol)){toast("Enter a valid symbol such as BTCUSDT.");return;}
    $("candleStatus").textContent="LOADING";
    try {
      const path=exchange==="binance"?"/api/market/binance/"+encodeURIComponent(symbol):"/api/market/"+exchange+"/"+encodeURIComponent(symbol);
      const data=await request(path+"?"+new URLSearchParams({interval,limit,depth_limit:"20"}));
      renderMarket(data);setApiStatus(true,"API connected");
    } catch(err){$("candleStatus").textContent="ERROR";toast(err.message);$("marketQuality").textContent=err.message;}
  }
  $("loadMarket").addEventListener("click",loadMarket);

  function addAnalysisRows(hostId, rows) {
    const host=$(hostId);
    host.replaceChildren();
    rows.forEach(([label,value])=>{
      const row=document.createElement("div"); row.className="analysis-row";
      const left=document.createElement("span"); left.textContent=label;
      const right=document.createElement("b"); right.textContent=value;
      row.append(left,right); host.append(row);
    });
  }
  function renderAnalysis(payload) {
    const a=payload.analysis||{},ind=a.indicators||{},structure=a.market_structure||{},setup=a.setup_research||{};
    const macd=ind.macd||{},bb=ind.bollinger_bands||{},adx=ind.adx14||{},volume=ind.volume||{};
    const quality=payload.data_quality||{},freshness=quality.freshness||{},integrity=quality.integrity||{};
    const metrics=[
      ["MARKET REGIME",String(a.market_regime||"—").replaceAll("_"," ").toUpperCase(),"Trend and volatility context"],
      ["DIRECTIONAL BIAS",String(a.directional_bias||"—").toUpperCase(),"EMA 20 / 50 alignment"],
      ["RSI (14)",ind.rsi14==null?"—":money(ind.rsi14,1),"Momentum diagnostic"],
      ["ATR (14) %",ind.atr_percent==null?"—":money(ind.atr_percent,3)+"%","Volatility relative to price"],
      ["ADX (14)",adx.adx==null?"—":money(adx.adx,1),"Trend strength, not direction"],
      ["RELATIVE VOLUME",volume.relative_volume==null?"—":money(volume.relative_volume,2)+"x","Versus previous 20 candles"]
    ];
    $("analysisMetrics").innerHTML=metrics.map(([title,value,note])=>'<article class="metric-card"><div class="metric-top"><span>'+esc(title)+'</span></div><strong>'+esc(value)+'</strong><small>'+esc(note)+'</small></article>').join("");
    const verifier=payload.independent_verification||{};
    const filterBadge=verifier.status==="research_filters_passed_not_a_signal"
      ?"FILTERS PASS · NOT A SIGNAL":"RESEARCH FILTERS BLOCKED / UNVERIFIED";
    $("analysisStatus").textContent=filterBadge+" · "+(payload.analysis_candles_used||a.candles_analyzed||"—")+" CLOSED";
    const qualityLines=[
      "DATA QUALITY: "+String(quality.status||"unknown").toUpperCase(),
      "Analysis eligible: "+(quality.analysis_eligible?"YES":"NO"),
      "Completed candles used: "+(payload.analysis_candles_used??quality.closed_candle_count??a.candles_analyzed??"—"),
      "Latest closed candle: "+String(freshness.status||"unknown"),
      "Candle lag: "+(freshness.lag_intervals==null?"—":freshness.lag_intervals+" intervals"),
      "Missing intervals: "+(integrity.missing_intervals??"—"),
      "Invalid OHLCV rows: "+(integrity.invalid_candle_rows??"—")
    ];
    $("analysisQuality").textContent=qualityLines.join(" · ");

    const formatLevels=(values)=>values&&values.length?values.map(v=>"$"+price(v)).join(" · "):"No confirmed levels";
    const structureRows=[
      ["Structure label",String(structure.label||"—").replaceAll("_"," ")],
      ["EMA 20 / 50 / 200",[price(ind.ema20),price(ind.ema50),price(ind.ema200)].join(" / ")],
      ["EMA 20 slope",ind.ema20_slope_percent==null?"—":money(ind.ema20_slope_percent,3)+"% over 5 candles"],
      ["Price vs EMA 20",ind.price_vs_ema20_percent==null?"—":money(ind.price_vs_ema20_percent,3)+"%"],
      ["Last swing high",structure.swing_high_bars_ago==null?"—":structure.swing_high_bars_ago+" candles ago"],
      ["Last swing low",structure.swing_low_bars_ago==null?"—":structure.swing_low_bars_ago+" candles ago"],
      ["Recent swing highs",formatLevels(structure.recent_swing_highs)],
      ["Recent swing lows",formatLevels(structure.recent_swing_lows)]
    ];
    (structure.events||[]).forEach(e=>structureRows.push([String(e.type||"").replaceAll("_"," "),"$"+price(e.level)+" · "+(e.bars_since_swing??"—")+" bars after swing"]));
    addAnalysisRows("structurePanel",structureRows);

    addAnalysisRows("indicatorPanel",[
      ["EMA 20 / 50 / 200",[price(ind.ema20),price(ind.ema50),price(ind.ema200)].join(" / ")],
      ["MACD line",price(macd.line)],
      ["MACD signal",price(macd.signal)],
      ["MACD histogram",price(macd.histogram)],
      ["Bollinger upper / middle / lower",[price(bb.upper),price(bb.middle),price(bb.lower)].join(" / ")],
      ["Bollinger bandwidth",bb.width_percent==null?"—":money(bb.width_percent,3)+"%"],
      ["Bollinger %B",bb.percent_b==null?"—":money(bb.percent_b,3)],
      ["ADX / +DI / -DI",[price(adx.adx),price(adx.plus_di),price(adx.minus_di)].join(" / ")],
      ["ATR (14)",price(ind.atr14)],
      ["Volume SMA 20",compact(volume.sma20)],
      ["Relative volume",volume.relative_volume==null?"—":money(volume.relative_volume,2)+"x"]
    ]);

    const candle=a.candle_diagnostics||{};
    addAnalysisRows("candlePanel",[
      ["Pattern labels",(candle.patterns||[]).map(x=>String(x).replaceAll("_"," ")).join(", ")||"—"],
      ["Candle direction",String(candle.direction||"—").toUpperCase()],
      ["Body / range",candle.body_percent_of_range==null?"—":money(candle.body_percent_of_range,1)+"%"],
      ["Upper wick / range",candle.upper_wick_percent_of_range==null?"—":money(candle.upper_wick_percent_of_range,1)+"%"],
      ["Lower wick / range",candle.lower_wick_percent_of_range==null?"—":money(candle.lower_wick_percent_of_range,1)+"%"],
      ["Range / ATR",candle.range_atr_multiple==null?"—":money(candle.range_atr_multiple,2)+"x"]
    ]);
    const candleNote=document.createElement("p");candleNote.className="analysis-reason";candleNote.textContent=candle.note||"Descriptive candle diagnostics only.";$("candlePanel").append(candleNote);

    const events=a.liquidity_observations||[];
    const liquidityHost=$("liquidityPanel"); liquidityHost.replaceChildren();
    if(events.length){
      events.forEach(e=>{
        const card=document.createElement("div");card.className="analysis-event";
        const title=document.createElement("b");title.textContent=String(e.status||"observation").replaceAll("_"," ");
        const detail=document.createElement("small");detail.textContent=String(e.type||"").replaceAll("_"," ");
        const level=document.createElement("strong");level.textContent="Reference "+price(e.level);
        const penetration=document.createElement("small");penetration.textContent="Wick penetration: "+price(e.wick_penetration);
        card.append(title,detail,level,penetration);liquidityHost.append(card);
      });
    } else { const empty=document.createElement("p");empty.className="empty-cell";empty.textContent="No sweep candidate on the latest completed candle.";liquidityHost.append(empty); }

    const pools=a.liquidity_pools||{},zones=a.support_resistance||{},gaps=a.fair_value_gaps||[];
    addAnalysisRows("zonesPanel",[
      ["Support",formatLevels(zones.support)],
      ["Resistance",formatLevels(zones.resistance)],
      ["Equal highs",(pools.equal_highs||[]).map(x=>price(x.level)+" ("+x.touches+" touches)").join(" · ")||"None detected"],
      ["Equal lows",(pools.equal_lows||[]).map(x=>price(x.level)+" ("+x.touches+" touches)").join(" · ")||"None detected"],
      ["Clustering tolerance",price(pools.tolerance)]
    ]);
    const gapRows=gaps.slice().reverse().map(g=>[
      String(g.type||"").toUpperCase()+" FVG · "+String(g.mitigation_status||"unknown").replaceAll("_"," "),
      price(g.lower)+" – "+price(g.upper)+" · midpoint "+price(g.midpoint)+" · age "+(g.age_candles??"—")+" candles"
    ]);
    if(!gapRows.length) gapRows.push(["Fair-value gaps","No three-candle gap detected"]);
    addAnalysisRows("fvgPanel",gapRows);

    const confluence=setup.confluence||a.confluence;
    const confluenceHost=$("confluencePanel");confluenceHost.replaceChildren();
    if(confluence){
      const heading=document.createElement("div");heading.className="analysis-row";
      const left=document.createElement("span");left.textContent="Aligned factors / conflicts";
      const right=document.createElement("b");right.textContent=(confluence.aligned_factors??0)+" aligned · "+(confluence.conflicting_factors??0)+" conflict · "+(confluence.available_factors??0)+"/"+(confluence.total_factors??0)+" available";
      heading.append(left,right);confluenceHost.append(heading);
      (confluence.factors||[]).forEach(factor=>{
        const row=document.createElement("div");row.className="confluence-row";
        const name=document.createElement("b");name.textContent=String(factor.factor||"").replaceAll("_"," ");
        const evidence=document.createElement("span");evidence.textContent=factor.evidence||"";
        const state=document.createElement("i");state.className="state "+(factor.state==="aligned"?"state-ready":factor.state==="conflict"?"state-partial":"state-pending");state.textContent=String(factor.state||"unknown").toUpperCase();
        row.append(name,evidence,state);confluenceHost.append(row);
      });
      const note=document.createElement("p");note.className="analysis-reason";note.textContent=confluence.interpretation||"Rule count only; not a calibrated probability or signal.";confluenceHost.append(note);
    }else{
      const empty=document.createElement("p");empty.className="empty-cell";empty.textContent="No directional confluence: trend candidate conditions were not present.";confluenceHost.append(empty);
    }

    const mtf=payload.multi_timeframe_confirmation||{};
    $("mtfStatus").textContent=String(mtf.status||"unknown").replaceAll("_"," ").toUpperCase();
    const mtfRows=[
      ["Overall status",String(mtf.status||"unknown").toUpperCase()],
      ["Candidate side",String(mtf.candidate_side||"—").toUpperCase()],
      ["Confirmed for research",mtf.confirmed_for_research?"YES":"NO"],
      ["Rule",mtf.rule||"All three timeframes must align."]
    ];
    (mtf.timeframes||[]).forEach(row=>mtfRows.push([
      String(row.timeframe||"TF")+" · "+String(row.status||"unknown").toUpperCase(),
      (row.directional_bias||"—").toUpperCase()+" · "+String(row.market_structure||"—").replaceAll("_"," ")
        +" · "+(row.closed_candles_used??0)+" closed candles"
    ]));
    (mtf.blocking_reasons||[]).forEach(reason=>mtfRows.push(["BLOCKED",reason]));
    addAnalysisRows("multiTimeframePanel",mtfRows);

    const liquidity=payload.liquidity_and_slippage||{},slip=liquidity.slippage_estimate||{};
    $("liquidityStatus").textContent=String(liquidity.status||"unknown").toUpperCase();
    const liquidityRows=[
      ["Candidate side",String(liquidity.side||"—").toUpperCase()],
      ["Test notional","$"+compact(liquidity.test_notional_usdt)],
      ["Spread",liquidity.spread_bps==null?"—":money(liquidity.spread_bps,3)+" bps"],
      ["Visible depth on candidate side",liquidity.visible_depth_usdt_on_side==null?"—":"$"+compact(liquidity.visible_depth_usdt_on_side)],
      ["Orderbook age",liquidity.orderbook_age_seconds==null?"—":money(liquidity.orderbook_age_seconds,2)+" sec"],
      ["Hypothetical average fill",slip.average_fill_price==null?"Not estimable":price(slip.average_fill_price)],
      ["Estimated slippage incl. half spread",slip.slippage_bps_including_half_spread==null?"Not estimable":money(slip.slippage_bps_including_half_spread,3)+" bps"],
      ["Visible levels consumed",slip.levels_consumed==null?"—":String(slip.levels_consumed)],
      ["Unit normalization",String(liquidity.quantity_unit||"unknown")]
    ];
    (liquidity.blocking_reasons||[]).forEach(reason=>liquidityRows.push(["BLOCKED",reason]));
    addAnalysisRows("liquidityFilterPanel",liquidityRows);

    const funding=payload.funding_confirmation||{};
    $("fundingStatus").textContent=String(funding.status||"unknown").toUpperCase();
    const fundingRows=[
      ["Candidate side",String(funding.side||"—").toUpperCase()],
      ["Current funding rate",funding.funding_rate==null?"Unavailable":pct(funding.funding_rate)],
      ["Adverse cost per interval",funding.adverse_funding_bps_per_interval==null?"—":money(funding.adverse_funding_bps_per_interval,3)+" bps"],
      ["Maximum configured adverse funding",funding.maximum_adverse_funding_bps_per_interval==null?"—":money(funding.maximum_adverse_funding_bps_per_interval,2)+" bps"],
      ["Payment direction",String(funding.payment_direction||"—").replaceAll("_"," ")],
      ["Next funding time",funding.next_funding_time_ms?new Date(Number(funding.next_funding_time_ms)).toLocaleString():"Unavailable"],
      ["Notice",funding.notice||"Funding rate can change before settlement."]
    ];
    (funding.blocking_reasons||[]).forEach(reason=>fundingRows.push(["BLOCKED",reason]));
    (funding.warnings||[]).forEach(warning=>fundingRows.push(["WARNING",warning]));
    addAnalysisRows("fundingPanel",fundingRows);

    const verification=payload.independent_verification||{};
    $("verificationStatus").textContent=String(verification.status||"unknown").replaceAll("_"," ").toUpperCase();
    const verificationRows=[
      ["Verifier",verification.verifier||"—"],
      ["Status",verification.status||"—"],
      ["Verified for research",verification.verified_for_research?"YES":"NO"],
      ["Recomputed R:R",verification.actual_risk_reward==null?"—":"1 : "+money(verification.actual_risk_reward,3)],
      ["Verification ID",verification.verification_id||"—"],
      ["Signal approved",verification.signal_approved?"YES":"NO"],
      ["Execution enabled",verification.execution_enabled?"YES":"NO"]
    ];
    (verification.checks||[]).forEach(check=>verificationRows.push([
      (check.passed?"PASS · ":"FAIL · ")+String(check.check||"").replaceAll("_"," "),
      check.detail||""
    ]));
    (verification.blocking_reasons||[]).forEach(reason=>verificationRows.push(["BLOCKING REASON",reason]));
    addAnalysisRows("verificationPanel",verificationRows);
    addAnalysisRows("setupPanel",[
      ["Status",String(setup.status||"not available").replaceAll("_"," ").toUpperCase()],
      ["Side",String(setup.side||"—").toUpperCase()],
      ["Entry reference",setup.entry_reference==null?"—":price(setup.entry_reference)],
      ["Invalidation reference",setup.invalidation==null?"—":price(setup.invalidation)],
      ["Target reference",setup.target_reference==null?"—":price(setup.target_reference)],
      ["Risk distance",setup.risk_distance==null?"—":price(setup.risk_distance)],
      ["Risk as % of entry",setup.risk_percent==null?"—":money(setup.risk_percent,3)+"%"],
      ["Risk in ATR",setup.risk_atr_multiple==null?"—":money(setup.risk_atr_multiple,2)+"x"],
      ["Reward as % of entry",setup.reward_percent==null?"—":money(setup.reward_percent,3)+"%"],
      ["Requested R:R",setup.risk_reward==null?"—":"1 : "+setup.risk_reward]
    ]);
    const reason=document.createElement("p");reason.className="analysis-reason";reason.textContent=setup.reason||"No research setup available.";$("setupPanel").append(reason);
    $("analysisLimitations").textContent=(a.limitations||[]).join(" · ");
    logActivity("Analysis completed",payload.exchange+" · "+payload.symbol+" · "+payload.interval+" · "+(payload.analysis_candles_used||a.candles_analyzed)+" closed candles");
  }
  async function runAnalysis() {
    const symbol=$("analysisSymbol").value.trim().toUpperCase(),exchange=$("analysisExchange").value,interval=$("analysisInterval").value,rr=$("analysisRR").value;
    if(!/^[A-Z0-9]{3,24}$/.test(symbol)){toast("Enter a valid symbol such as BTCUSDT.");return;}
    const parameters={
      test_notional_usdt:Number($("analysisNotional").value),
      max_spread_bps:Number($("analysisMaxSpread").value),
      max_slippage_bps:Number($("analysisMaxSlippage").value),
      min_visible_depth_usdt:Number($("analysisMinDepth").value),
      max_adverse_funding_bps:Number($("analysisMaxFunding").value)
    };
    if(Object.values(parameters).some(value=>!Number.isFinite(value)||value<0)
      ||parameters.test_notional_usdt<10||parameters.test_notional_usdt>1000000
      ||parameters.max_spread_bps>100||parameters.max_slippage_bps>100
      ||parameters.min_visible_depth_usdt>100000000||parameters.max_adverse_funding_bps>100){
      toast("Review the liquidity, slippage, notional and funding limits.");
      return;
    }
    $("analysisStatus").textContent="RUNNING";
    $("structurePanel").textContent="Fetching three timeframes and checking research filters…";
    try {
      const query=new URLSearchParams({interval,limit:"200",risk_reward:rr,...Object.fromEntries(Object.entries(parameters).map(([key,value])=>[key,String(value)]))});
      const path="/api/analysis/"+exchange+"/"+encodeURIComponent(symbol)+"?"+query;
      const data=await request(path);renderAnalysis(data);setApiStatus(true,"API connected");
    } catch(err) {
      $("analysisStatus").textContent="BLOCKED / FAILED";
      $("analysisQuality").textContent="Analysis did not run: "+err.message;
      ["indicatorPanel","candlePanel","structurePanel","liquidityPanel","zonesPanel","fvgPanel","confluencePanel","multiTimeframePanel","fundingPanel","liquidityFilterPanel","verificationPanel"].forEach(id=>{
        const host=$(id);host.replaceChildren();
        const empty=document.createElement("p");empty.className="empty-cell";empty.textContent="No current analysis data.";host.append(empty);
      });
      $("setupPanel").textContent="No setup reference produced because the analysis did not pass.";
      ["mtfStatus","fundingStatus","liquidityStatus","verificationStatus"].forEach(id=>$(id).textContent="BLOCKED");
      toast(err.message);
    }
  }
  $("runAnalysis").addEventListener("click",runAnalysis);

  window.addEventListener("resize",()=>{if(state.snapshot)drawCandles(state.snapshot.candles||[]);else drawEmptyChart();});

  function renderCompare(data) {
    state.compare=data;const venues=data.venues||{},entries=Object.entries(venues);
    $("compareSummary").innerHTML=[
      ["VENUES RECEIVED",entries.length+"/4"],
      ["PRICE DISPERSION",data.cross_exchange?.price_dispersion_bps==null?"—":money(data.cross_exchange.price_dispersion_bps,2)+" bps"],
      ["BEST OBSERVED SPREAD",entries.reduce((best,[,v])=>v.spread_bps!=null&&(best==null||v.spread_bps<best)?v.spread_bps:best,null)==null?"—":money(entries.reduce((best,[,v])=>v.spread_bps!=null&&(best==null||v.spread_bps<best)?v.spread_bps:best,null),2)+" bps"]
    ].map(([a,b])=>'<div class="summary-card card"><small>'+a+'</small><b>'+b+'</b></div>').join("");
    $("compareRows").innerHTML=entries.length?entries.map(([venue,v])=>{
      const depth=v.visible_depth_notional;
      return '<tr><td><b>'+labels[venue]+'</b></td><td>$'+price(v.last_price)+'</td><td>$'+compact(v.quote_volume_24h_usdt)+'</td><td>'+(v.spread_bps==null?"—":money(v.spread_bps,2)+" bps")+'</td><td>'+(depth==null?"—":"$"+compact(depth))+'</td><td>'+(v.liquidity_screen?.score==null?"—":money(v.liquidity_screen.score,1)+"/100")+'</td><td><span class="state '+(v.quality?.status==="ok"?"state-ready":"state-partial")+'">'+esc((v.quality?.status||"unknown").toUpperCase())+'</span></td></tr>';
    }).join(""):'<tr><td colspan="7" class="empty-cell">No venue data returned.</td></tr>';
    if(Object.keys(data.venue_errors||{}).length) toast("Some exchanges failed: "+Object.keys(data.venue_errors).join(", "));
    logActivity("Exchange comparison complete",entries.length+" venues returned");
  }
  async function loadCompare() {
    const symbol=$("compareSymbol").value.trim().toUpperCase(),interval=$("compareInterval").value;
    if(!/^[A-Z0-9]{3,24}$/.test(symbol)){toast("Enter a valid symbol such as BTCUSDT.");return;}
    $("compareRows").innerHTML='<tr><td colspan="7" class="empty-cell">Querying exchanges in parallel…</td></tr>';
    try {const data=await request("/api/market/compare/"+encodeURIComponent(symbol)+"?"+new URLSearchParams({interval,limit:"100",depth_limit:"20"}));renderCompare(data);}
    catch(err){$("compareRows").innerHTML='<tr><td colspan="7" class="empty-cell">'+esc(err.message)+'</td></tr>';toast(err.message);}
  }
  $("loadCompare").addEventListener("click",loadCompare);

  $("saveApi").addEventListener("click",()=>{
    let value=$("apiBase").value.trim().replace(/\/$/,"");
    if(value && !/^https?:\/\//i.test(value)){toast("API URL must start with http:// or https://");return;}
    state.apiBase=value;localStorage.setItem("ctaq_api_base",value);
    $("settingsFeedback").textContent=value?"Saved in this browser: "+value:"API URL cleared.";
    setApiStatus(false,value?"Not tested":"API not connected");toast("API connection setting saved.");
  });
  $("testApi").addEventListener("click",async()=>{
    const value=$("apiBase").value.trim().replace(/\/$/,"");
    if(value){state.apiBase=value;localStorage.setItem("ctaq_api_base",value);}
    const ok=await checkHealth();
    $("settingsFeedback").textContent=ok?"Connection successful. Backend is reachable.":"Connection failed. Check URL, hosting and CORS settings.";
  });

  async function init() {
    $("apiBase").value=state.apiBase;
    if(state.apiBase){const ok=await checkHealth(true);if(ok){loadDiscovery();refreshOverview();}}
    drawEmptyChart();
  }
  init();
})();