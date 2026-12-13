(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = { apiBase: localStorage.getItem("ctaq_api_base") || "", assets: [], instruments: [], snapshot: null, compare: null };
  const labels = {binance:"Binance",bybit:"Bybit",bitget:"Bitget",okx:"OKX"};
  const money = (v,d=2) => v==null||!Number.isFinite(Number(v))?"—":Number(v).toLocaleString(undefined,{maximumFractionDigits:d});
  const price = (v) => v==null||!Number.isFinite(Number(v))?"—":Number(v).toLocaleString(undefined,{maximumFractionDigits:8});
  const esc = (v) => String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const api = (path) => state.apiBase.replace(/\/$/,"") + path;
  async function request(path) {
    if (!state.apiBase) throw new Error("API URL not configured. Open Settings and add your backend URL.");
    const response = await fetch(api(path), {headers:{"Accept":"application/json"}});
    const data = await response.json().catch(()=>({}));
    if (!response.ok) throw new Error(data.detail||("API request failed: HTTP "+response.status));
    return data;
  }
  function toast(message){const el=$("toast");if(!el)return;el.textContent=message;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),3200);}
  function logActivity(title,detail){const list=$("activityList");if(!list)return;const row=document.createElement("div");row.className="activity-row";row.innerHTML="<b>"+esc(title)+"</b><span>"+esc(detail)+"</span>";list.prepend(row);}
  function setApiStatus(ok,message){const el=$("connectionState");if(el){el.textContent=message;el.className=ok?"state state-ready":"state state-pending";}}
  function showView(name){
    document.querySelectorAll(".view").forEach(el=>el.classList.toggle("active",el.id==="view-"+name));
    document.querySelectorAll(".nav-item").forEach(el=>el.classList.toggle("active",el.dataset.view===name));
    const titles={overview:"Overview",discovery:"Coin discovery",instruments:"Instrument mapping",markets:"Market data",analysis:"Analysis lab",compare:"Exchange comparison",system:"System status",settings:"Settings"};
    $("pageTitle").textContent=titles[name]||"Overview";
    if(name==="settings") $("apiBase").value=state.apiBase;
  }
  document.querySelectorAll(".nav-item").forEach(el=>el.addEventListener("click",()=>showView(el.dataset.view)));
  document.querySelectorAll("[data-open-view]").forEach(el=>el.addEventListener("click",()=>showView(el.dataset.openView)));

  async function checkHealth(silent=false){
    try{
      const data=await request("/api/health");
      const ok=data.status==="ok";
      setApiStatus(ok,ok?"API connected":"API health warning");
      $("healthMode").textContent=data.mode||"—";
      $("healthExecution").textContent=data.live_execution||"—";
      $("healthTimestamp").textContent=data.timestamp||"—";
      if(!silent)toast(ok?"Backend health check passed.":"Backend returned an unexpected health status.");
      return ok;
    }catch(err){
      setApiStatus(false,"API unavailable");
      if(!silent)toast(err.message);
      return false;
    }
  }
  $("checkHealth")?.addEventListener("click",()=>checkHealth(false));
  $("testApi")?.addEventListener("click",()=>checkHealth(false));
  $("saveApi")?.addEventListener("click",()=>{
    const value=$("apiBase").value.trim().replace(/\/$/,"");
    state.apiBase=value;localStorage.setItem("ctaq_api_base",value);
    $("settingsFeedback").textContent=value?"Backend URL saved in this browser.":"API URL cleared.";
    toast(value?"Connection settings saved.":"Connection settings cleared.");
  });

  async function loadDiscovery(){
    $("assetRows").innerHTML='<tr><td colspan="6" class="empty-cell">Loading asset discovery…</td></tr>';
    try{
      const perPage=Number($("pageSize").value||100);
      const includeExcluded=$("includeExcluded").checked;
      const data=await request("/api/discovery?per_page="+perPage+"&page=1&include_excluded="+includeExcluded);
      state.assets=data.assets||[];
      $("assetSource").textContent=(data.provider_status?.status||"provider").toUpperCase();
      $("assetRows").innerHTML=state.assets.length?state.assets.map(a=>'<tr><td><b>'+esc(a.name)+'</b><div class="asset-sub">'+esc(a.symbol)+'</div></td><td>'+money(a.market_cap_rank,0)+'</td><td>'+money(a.market_cap_usd,0)+'</td><td>'+money(a.volume_24h_usd,0)+'</td><td>'+price(a.price_usd)+'</td><td>'+esc((a.exclusion_reasons||[]).join(", ")||"—")+'</td></tr>').join(""):'<tr><td colspan="6" class="empty-cell">No assets returned.</td></tr>';
      if(data.provider_status?.status==="stale_cache")$("discoveryWarning").textContent="Showing cached CoinGecko data ("+money(data.provider_status.cache_age_seconds,0)+" seconds old). "+(data.provider_status.warning||"");
      else $("discoveryWarning").textContent="";
      logActivity("Coin discovery loaded",state.assets.length+" assets");
    }catch(err){
      $("assetRows").innerHTML='<tr><td colspan="6" class="empty-cell">'+esc(err.message)+'</td></tr>';
      $("discoveryWarning").textContent=err.message;
      toast(err.message);
    }
  }
  $("loadDiscovery").addEventListener("click",loadDiscovery);
  $("assetSearch").addEventListener("input",renderAssets);
  $("pageSize").addEventListener("change",loadDiscovery);
  $("includeExcluded").addEventListener("change",loadDiscovery);

  function renderAssets(){
    const term=$("assetSearch").value.trim().toLowerCase();
    const filtered=state.assets.filter(a=>(a.name+" "+a.symbol).toLowerCase().includes(term));
    $("assetRows").innerHTML=filtered.length?filtered.map(a=>'<tr><td><b>'+esc(a.name)+'</b><div class="asset-sub">'+esc(a.symbol)+'</div></td><td>'+money(a.market_cap_rank,0)+'</td><td>'+money(a.market_cap_usd,0)+'</td><td>'+money(a.volume_24h_usd,0)+'</td><td>'+price(a.price_usd)+'</td><td>'+esc((a.exclusion_reasons||[]).join(", ")||"—")+'</td></tr>').join(""):'<tr><td colspan="6" class="empty-cell">No assets match this search.</td></tr>';
  }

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
        +(identity.cache_age_seconds!=null?" ("+money(identity.cache_age_seconds,0)+"s cache)":"")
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
    const rows=Object.entries(venues).map(([venue,data])=>({venue,...data}));
    $("watchRows").innerHTML=rows.length?rows.map(row=>'<tr><td><b>'+esc(row.symbol||"—")+'</b></td><td>'+esc(labels[row.venue]||row.venue)+'</td><td>'+price(row.last_price)+'</td><td>'+money(row.quote_volume_24h,0)+'</td><td>'+price(row.orderbook?.spread_bps)+" bps</td><td>"+esc(row.quality?.status||"—")+"</td></tr>").join(""):'<tr><td colspan="6" class="empty-cell">No venue data returned.</td></tr>';
  }

  async function refreshOverview(){
    try{
      const data=await request("/api/market/compare/BTCUSDT?interval=15m&limit=100&depth_limit=20");
      state.compare=data;
      renderWatch(data);
    }catch(err){
      $("watchRows").innerHTML='<tr><td colspan="6" class="empty-cell">'+esc(err.message)+'</td></tr>';
    }
  }
  $("refreshOverview")?.addEventListener("click",refreshOverview);
  $("loadCompare")?.addEventListener("click",async()=>{
    try{
      const symbol=$("compareSymbol").value.trim().toUpperCase()||"BTCUSDT";
      const data=await request("/api/market/compare/"+encodeURIComponent(symbol)+"?interval=15m&limit=100&depth_limit=20");
      state.compare=data;renderWatch(data);toast("Exchange comparison loaded.");
    }catch(err){toast(err.message);}
  });

  $("saveApi").addEventListener("click",()=>{
    let value=$("apiBase").value.trim().replace(/\/$/,"");
    state.apiBase=value;localStorage.setItem("ctaq_api_base",value);
    $("settingsFeedback").textContent=value?"Backend URL saved in this browser.":"API URL cleared.";
  });
  $("testApi").addEventListener("click",()=>checkHealth(false));
  function checkHealth(silent){
    return request("/api/health").then(data=>{
      const ok=data.status==="ok";
      $("settingsFeedback").textContent=ok?"Connected · "+(data.mode||"")+" · live execution "+(data.live_execution||"unknown"):"Backend returned an unexpected health response.";
      setApiStatus(ok,ok?"API connected":"API warning");
      if(!silent)toast(ok?"API connection successful.":"API connection returned a warning.");
      $("healthMode").textContent=data.mode||"—";
      $("healthExecution").textContent=data.live_execution||"—";
      $("healthTimestamp").textContent=data.timestamp||"—";
      return ok;
    }).catch(err=>{
      $("settingsFeedback").textContent=err.message;
      setApiStatus(false,"API unavailable");
      if(!silent)toast(err.message);
      return false;
    });
  }
  $("checkHealth").addEventListener("click",()=>checkHealth(false));
  $("loadMarkets")?.addEventListener("click",async()=>{
    const symbol=$("marketSymbol").value.trim().toUpperCase()||"BTCUSDT";
    const venue=$("marketExchange").value;
    try{
      const data=await request(venue==="binance"?"/api/market/binance/"+encodeURIComponent(symbol):"/api/market/"+venue+"/"+encodeURIComponent(symbol));
      $("marketOutput").textContent=JSON.stringify(data,null,2);
    }catch(err){$("marketOutput").textContent=err.message;}
  });
  $("loadAnalysis")?.addEventListener("click",async()=>{
    const symbol=$("analysisSymbol").value.trim().toUpperCase()||"BTCUSDT";
    const venue=$("analysisExchange").value;
    try{
      const data=await request("/api/analysis/"+venue+"/"+encodeURIComponent(symbol));
      $("analysisOutput").textContent=JSON.stringify(data,null,2);
    }catch(err){$("analysisOutput").textContent=err.message;}
  });
  if(state.apiBase){checkHealth(true).then(ok=>{if(ok){loadDiscovery();refreshOverview();}});}
  showView("overview");
})();