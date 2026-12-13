(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = { apiBase: localStorage.getItem("ctaq_api_base") || "", assets: [], snapshot: null, compare: null };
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
      try { const body=await response.json(); detail=body.detail || detail; } catch {}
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
    const titles={overview:"Overview",discovery:"Coin discovery",markets:"Market data",analysis:"Analysis lab",compare:"Exchange comparison",system:"System status",settings:"Settings"};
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
    const warnings=[...(data.quality?.warnings||[]),...Object.entries(data.quality?.source_errors||{}).map(([k,v])=>k+": "+v)];
    $("marketQuality").textContent=warnings.length?"Quality warnings: "+warnings.join(" · "):"Quality checks returned no warnings. This is a snapshot, not a streaming feed.";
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

  function renderAnalysis(payload) {
    const a=payload.analysis||{},ind=a.indicators||{},structure=a.market_structure||{},setup=a.setup_research||{};
    const metrics=[
      ["MARKET REGIME",String(a.market_regime||"—").replaceAll("_"," ").toUpperCase(),"Volatility and trend context"],
      ["DIRECTIONAL BIAS",String(a.directional_bias||"—").toUpperCase(),"EMA 20 / 50 alignment"],
      ["RSI (14)",ind.rsi14==null?"—":money(ind.rsi14,1),"Momentum diagnostic"],
      ["ATR (14) %",ind.atr_percent==null?"—":money(ind.atr_percent,3)+"%","Volatility diagnostic"]
    ];
    $("analysisMetrics").innerHTML=metrics.map(([title,value,note])=>'<article class="metric-card"><div class="metric-top"><span>'+title+'</span></div><strong>'+esc(value)+'</strong><small>'+note+'</small></article>').join("");
    $("analysisStatus").textContent=(payload.data_quality?.status||"DATA CHECKED").toUpperCase();
    const swingHighs=(structure.recent_swing_highs||[]).map(v=>"$"+price(v)).join(" · ")||"Not enough confirmed swing highs";
    const swingLows=(structure.recent_swing_lows||[]).map(v=>"$"+price(v)).join(" · ")||"Not enough confirmed swing lows";
    $("structurePanel").innerHTML='<div class="analysis-row"><span>Structure label</span><b>'+esc(String(structure.label||"—").replaceAll("_"," "))+'</b></div><div class="analysis-row"><span>EMA 20</span><b>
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
})();+price(ind.ema20)+'</b></div><div class="analysis-row"><span>EMA 50</span><b>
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
})();+price(ind.ema50)+'</b></div><div class="analysis-row"><span>Confirmed swing highs</span><b>'+esc(swingHighs)+'</b></div><div class="analysis-row"><span>Confirmed swing lows</span><b>'+esc(swingLows)+'</b></div>';
    const structureEvents=structure.events||[];
    if(structureEvents.length){
      const eventHtml=structureEvents.map(e=>'<div class="analysis-row"><span>'+esc(String(e.type||"").replaceAll("_"," "))+'</span><b>
    $("liquidityPanel").innerHTML=events.length?events.map(e=>'<div class="analysis-event"><b>'+esc(String(e.status||"observation").replaceAll("_"," ").toUpperCase())+'</b><span>'+esc(String(e.type||"").replaceAll("_"," "))+'</span><small>Reference level: 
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
})();+price(e.level)+' · Candidate only, not confirmation</small></div>').join(""):'<p class="empty-cell">No defined sweep/breakout candidate detected in the latest completed candle set.</p>';
    $("setupPanel").innerHTML='<div class="analysis-row"><span>Status</span><b>'+esc(String(setup.status||"not available").replaceAll("_"," ").toUpperCase())+'</b></div><div class="analysis-row"><span>Directional reference</span><b>'+esc(String(setup.side||"—").toUpperCase())+'</b></div><div class="analysis-row"><span>Entry reference</span><b>'+(setup.entry_reference==null?"—":"$"+price(setup.entry_reference))+'</b></div><div class="analysis-row"><span>Invalidation reference</span><b>'+(setup.invalidation==null?"—":"$"+price(setup.invalidation))+'</b></div><div class="analysis-row"><span>Target reference</span><b>'+(setup.target_reference==null?"—":"$"+price(setup.target_reference))+'</b></div><p class="analysis-reason">'+esc(setup.reason||"No research setup available.")+'</p>';
    $("analysisLimitations").textContent=(a.limitations||[]).join(" · ");
    logActivity("Analysis completed",payload.exchange+" · "+payload.symbol+" · "+payload.interval);
  }
  async function runAnalysis() {
    const symbol=$("analysisSymbol").value.trim().toUpperCase(),exchange=$("analysisExchange").value,interval=$("analysisInterval").value,rr=$("analysisRR").value;
    if(!/^[A-Z0-9]{3,24}$/.test(symbol)){toast("Enter a valid symbol such as BTCUSDT.");return;}
    $("analysisStatus").textContent="RUNNING";
    $("structurePanel").textContent="Fetching candles and calculating diagnostics…";
    try {
      const path="/api/analysis/"+exchange+"/"+encodeURIComponent(symbol)+"?"+new URLSearchParams({interval,limit:"200",risk_reward:rr});
      const data=await request(path);renderAnalysis(data);setApiStatus(true,"API connected");
    } catch(err) {
      $("analysisStatus").textContent="FAILED";
      $("structurePanel").textContent=err.message;
      $("setupPanel").textContent="No setup reference produced.";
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
})();+price(e.level)+'</b></div>').join("");
      $("structurePanel").innerHTML += eventHtml;
    }
    const pools=a.liquidity_pools||{},zones=a.support_resistance||{},gaps=a.fair_value_gaps||[];
    const formatLevels=(values)=>values&&values.length?values.map(v=>"$"+price(v)).join(" · "):"No confirmed levels";
    $("zonesPanel").innerHTML='<div class="analysis-row"><span>Support levels</span><b>'+esc(formatLevels(zones.support))+'</b></div><div class="analysis-row"><span>Resistance levels</span><b>'+esc(formatLevels(zones.resistance))+'</b></div><div class="analysis-row"><span>Equal highs</span><b>'+esc(formatLevels((pools.equal_highs||[]).map(x=>x.level)))+'</b></div><div class="analysis-row"><span>Equal lows</span><b>'+esc(formatLevels((pools.equal_lows||[]).map(x=>x.level)))+'</b></div>';
    $("fvgPanel").innerHTML=gaps.length?gaps.slice().reverse().map(g=>'<div class="analysis-row"><span>'+esc(String(g.type||"").toUpperCase())+' FVG</span><b>
    $("liquidityPanel").innerHTML=events.length?events.map(e=>'<div class="analysis-event"><b>'+esc(String(e.status||"observation").replaceAll("_"," ").toUpperCase())+'</b><span>'+esc(String(e.type||"").replaceAll("_"," "))+'</span><small>Reference level: 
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
})();+price(e.level)+' · Candidate only, not confirmation</small></div>').join(""):'<p class="empty-cell">No defined sweep/breakout candidate detected in the latest completed candle set.</p>';
    $("setupPanel").innerHTML='<div class="analysis-row"><span>Status</span><b>'+esc(String(setup.status||"not available").replaceAll("_"," ").toUpperCase())+'</b></div><div class="analysis-row"><span>Directional reference</span><b>'+esc(String(setup.side||"—").toUpperCase())+'</b></div><div class="analysis-row"><span>Entry reference</span><b>'+(setup.entry_reference==null?"—":"$"+price(setup.entry_reference))+'</b></div><div class="analysis-row"><span>Invalidation reference</span><b>'+(setup.invalidation==null?"—":"$"+price(setup.invalidation))+'</b></div><div class="analysis-row"><span>Target reference</span><b>'+(setup.target_reference==null?"—":"$"+price(setup.target_reference))+'</b></div><p class="analysis-reason">'+esc(setup.reason||"No research setup available.")+'</p>';
    $("analysisLimitations").textContent=(a.limitations||[]).join(" · ");
    logActivity("Analysis completed",payload.exchange+" · "+payload.symbol+" · "+payload.interval);
  }
  async function runAnalysis() {
    const symbol=$("analysisSymbol").value.trim().toUpperCase(),exchange=$("analysisExchange").value,interval=$("analysisInterval").value,rr=$("analysisRR").value;
    if(!/^[A-Z0-9]{3,24}$/.test(symbol)){toast("Enter a valid symbol such as BTCUSDT.");return;}
    $("analysisStatus").textContent="RUNNING";
    $("structurePanel").textContent="Fetching candles and calculating diagnostics…";
    try {
      const path="/api/analysis/"+exchange+"/"+encodeURIComponent(symbol)+"?"+new URLSearchParams({interval,limit:"200",risk_reward:rr});
      const data=await request(path);renderAnalysis(data);setApiStatus(true,"API connected");
    } catch(err) {
      $("analysisStatus").textContent="FAILED";
      $("structurePanel").textContent=err.message;
      $("setupPanel").textContent="No setup reference produced.";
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
})();+price(g.lower)+' – 
    $("liquidityPanel").innerHTML=events.length?events.map(e=>'<div class="analysis-event"><b>'+esc(String(e.status||"observation").replaceAll("_"," ").toUpperCase())+'</b><span>'+esc(String(e.type||"").replaceAll("_"," "))+'</span><small>Reference level: 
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
})();+price(e.level)+' · Candidate only, not confirmation</small></div>').join(""):'<p class="empty-cell">No defined sweep/breakout candidate detected in the latest completed candle set.</p>';
    $("setupPanel").innerHTML='<div class="analysis-row"><span>Status</span><b>'+esc(String(setup.status||"not available").replaceAll("_"," ").toUpperCase())+'</b></div><div class="analysis-row"><span>Directional reference</span><b>'+esc(String(setup.side||"—").toUpperCase())+'</b></div><div class="analysis-row"><span>Entry reference</span><b>'+(setup.entry_reference==null?"—":"$"+price(setup.entry_reference))+'</b></div><div class="analysis-row"><span>Invalidation reference</span><b>'+(setup.invalidation==null?"—":"$"+price(setup.invalidation))+'</b></div><div class="analysis-row"><span>Target reference</span><b>'+(setup.target_reference==null?"—":"$"+price(setup.target_reference))+'</b></div><p class="analysis-reason">'+esc(setup.reason||"No research setup available.")+'</p>';
    $("analysisLimitations").textContent=(a.limitations||[]).join(" · ");
    logActivity("Analysis completed",payload.exchange+" · "+payload.symbol+" · "+payload.interval);
  }
  async function runAnalysis() {
    const symbol=$("analysisSymbol").value.trim().toUpperCase(),exchange=$("analysisExchange").value,interval=$("analysisInterval").value,rr=$("analysisRR").value;
    if(!/^[A-Z0-9]{3,24}$/.test(symbol)){toast("Enter a valid symbol such as BTCUSDT.");return;}
    $("analysisStatus").textContent="RUNNING";
    $("structurePanel").textContent="Fetching candles and calculating diagnostics…";
    try {
      const path="/api/analysis/"+exchange+"/"+encodeURIComponent(symbol)+"?"+new URLSearchParams({interval,limit:"200",risk_reward:rr});
      const data=await request(path);renderAnalysis(data);setApiStatus(true,"API connected");
    } catch(err) {
      $("analysisStatus").textContent="FAILED";
      $("structurePanel").textContent=err.message;
      $("setupPanel").textContent="No setup reference produced.";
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
})();+price(g.upper)+'</b></div>').join(""):'<p class="empty-cell">No three-candle imbalance detected in the analyzed window.</p>';
    const events=a.liquidity_observations||[];
    $("liquidityPanel").innerHTML=events.length?events.map(e=>'<div class="analysis-event"><b>'+esc(String(e.status||"observation").replaceAll("_"," ").toUpperCase())+'</b><span>'+esc(String(e.type||"").replaceAll("_"," "))+'</span><small>Reference level: 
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
})();+price(e.level)+' · Candidate only, not confirmation</small></div>').join(""):'<p class="empty-cell">No defined sweep/breakout candidate detected in the latest completed candle set.</p>';
    $("setupPanel").innerHTML='<div class="analysis-row"><span>Status</span><b>'+esc(String(setup.status||"not available").replaceAll("_"," ").toUpperCase())+'</b></div><div class="analysis-row"><span>Directional reference</span><b>'+esc(String(setup.side||"—").toUpperCase())+'</b></div><div class="analysis-row"><span>Entry reference</span><b>'+(setup.entry_reference==null?"—":"$"+price(setup.entry_reference))+'</b></div><div class="analysis-row"><span>Invalidation reference</span><b>'+(setup.invalidation==null?"—":"$"+price(setup.invalidation))+'</b></div><div class="analysis-row"><span>Target reference</span><b>'+(setup.target_reference==null?"—":"$"+price(setup.target_reference))+'</b></div><p class="analysis-reason">'+esc(setup.reason||"No research setup available.")+'</p>';
    $("analysisLimitations").textContent=(a.limitations||[]).join(" · ");
    logActivity("Analysis completed",payload.exchange+" · "+payload.symbol+" · "+payload.interval);
  }
  async function runAnalysis() {
    const symbol=$("analysisSymbol").value.trim().toUpperCase(),exchange=$("analysisExchange").value,interval=$("analysisInterval").value,rr=$("analysisRR").value;
    if(!/^[A-Z0-9]{3,24}$/.test(symbol)){toast("Enter a valid symbol such as BTCUSDT.");return;}
    $("analysisStatus").textContent="RUNNING";
    $("structurePanel").textContent="Fetching candles and calculating diagnostics…";
    try {
      const path="/api/analysis/"+exchange+"/"+encodeURIComponent(symbol)+"?"+new URLSearchParams({interval,limit:"200",risk_reward:rr});
      const data=await request(path);renderAnalysis(data);setApiStatus(true,"API connected");
    } catch(err) {
      $("analysisStatus").textContent="FAILED";
      $("structurePanel").textContent=err.message;
      $("setupPanel").textContent="No setup reference produced.";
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