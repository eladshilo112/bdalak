(() => {
  if (document.getElementById("bd-monitor")) return;
  const panel = document.createElement("section");
  panel.id = "bd-monitor";
  panel.dir = "rtl";
  panel.hidden = true;
  panel.setAttribute("aria-label", "מדדים חיים על לוח המעגלים");
  const view = panel.attachShadow({mode:"open"});
  view.innerHTML = `
    <style>
      :host{position:fixed;inset:0;z-index:12;pointer-events:none;color:#def5f6;font:13px/1.4 "Segoe UI",Arial,sans-serif;color-scheme:dark;--ice:#6ce1ff;--mint:#83edb1}
      :host([hidden]){display:none}*{box-sizing:border-box}h2,p{margin:0}small{font-size:11px}
      .instrument{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(46vw,83vh,680px);aspect-ratio:1;direction:ltr;
        background:radial-gradient(circle,transparent 32%,#0636411f 50%,transparent 71%);font-variant-numeric:tabular-nums}
      .instrument svg{width:100%;height:100%;display:block;overflow:visible}
      .track,.arc{fill:none;transform-origin:120px 120px;transform:rotate(122deg);stroke-linecap:butt}
      .arc{transition:stroke-dasharray .85s ease;filter:drop-shadow(0 0 2px currentColor)}
      .readout{position:absolute;left:50%;transform:translate(-50%,-50%);text-align:center;line-height:1.1;white-space:nowrap;text-shadow:0 1px 5px #010c0b,0 1px 14px #02131a}
      .cpu{top:29%;color:var(--ice)}.ram{top:72%;color:var(--mint)}
      .readout b{display:block;font:500 clamp(20px,2.8vw,46px)/1 "Consolas",monospace;letter-spacing:-.07em}
      .readout strong{font-size:clamp(11px,1.1vw,16px);display:block;margin-bottom:3px;font-weight:600;direction:rtl}
      .readout small{display:block;color:#deeee8;font:11px/1.4 Consolas,monospace}
      .rail{position:absolute;top:51%;transform:translateY(-50%);width:clamp(140px,21.5vw,322px);text-align:right;
        direction:rtl;pointer-events:auto;cursor:auto;scrollbar-color:#37615b transparent;scrollbar-width:thin;max-height:69%;overflow:auto}
      .system{left:3.5%}.work{right:3.5%}
      article{position:relative;padding:9px 10px 8px;border-top:1px solid #4e8b88aa;
        background:linear-gradient(270deg,#071b1dee,#081919cc 74%,#07141159);border-right:2px solid #69c3c09c}
      article+article{margin-top:14px}h2{font-size:clamp(13px,1.4vw,18px);font-weight:600;letter-spacing:-.02em;color:#c7f4ee}
      header{display:flex;align-items:center;justify-content:space-between;gap:4px}
      .sort{display:flex;gap:4px;margin:6px 0}.sort button{font:11px/1.5 inherit;font-family:inherit;font-size:11px;color:#c9d9d6;border:1px solid #35554f;background:#071615;padding:0 6px;cursor:pointer;border-radius:2px}
      .sort [aria-pressed=true]{border-color:#68b5ae;color:#a8eff0;background:#153335}button:focus-visible{outline:2px solid white}
      .stamp,.secondary{color:#acc6bf;font-size:11px}.stamp{font:10px Consolas,monospace;direction:ltr}.lamp{width:5px;height:5px;border-radius:50%;background:#88dfc7;display:inline-block;margin-left:5px}
      .item{display:flex;align-items:baseline;justify-content:space-between;gap:8px;padding:4px 0;border-top:1px solid #547b6c46;min-width:0}
      .name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}.value{flex:none;color:#a1dcd3;font:12px Consolas,monospace}
      .list{max-height:116px;overflow:auto}.task,.job{padding:5px 0;border-top:1px solid #547b6c46}
      .task .name,.job .name{display:block}.job small{display:block;color:#a5eaca}.muted{color:#b2c8c0;font-size:12px;margin-top:4px}
      .history{max-height:63px;overflow:auto}.history:empty{display:none}
      .error{position:absolute;top:96%;left:50%;transform:translateX(-50%);font-size:11px;direction:rtl;white-space:nowrap;color:#ffd59f}
      @media(max-height:470px) and (min-width:701px){article{padding-block:5px}.list{max-height:83px}.history{max-height:42px}.rail{max-height:74%}}
      @media(max-width:700px){
        .instrument{width:min(49vw,59vh)}.rail{width:23%;max-height:74%}.system{left:1%}.work{right:1%}article{padding:5px}article+article{margin-top:6px}
        .item{gap:2px}.name{font-size:11px}.value,.secondary,.muted{font-size:10px}.list{max-height:76px}.stamp{display:none}
      }
      @media(max-width:480px){
        .instrument{top:49%;width:min(80vw,53vh)}.rail{top:auto;bottom:2%;transform:none;max-height:21%;width:47%}.system{left:2%}.work{right:2%}
        .work article+article{margin-top:3px}.work .list,.history{max-height:49px}.system .list{max-height:50px}.readout b{font-size:20px}
      }
      @media(prefers-reduced-motion:reduce){.arc{transition:none}}
    </style>
    <div class="instrument">
      <svg viewBox="0 0 240 240" aria-hidden="true"><g id="ticks"></g>
      <circle cx="120" cy="120" r="102" stroke="#65ced7" stroke-opacity=".38" stroke-width=".55" fill="none"/>
      <circle cx="120" cy="120" r="96" pathLength="100" class="track" stroke="#355967" stroke-width="3.2" stroke-dasharray="82.22 100"/>
      <circle cx="120" cy="120" r="96" pathLength="100" class="arc" id="cpu-arc" stroke="var(--ice)" color="var(--ice)" stroke-width="3.2" stroke-dasharray="0 100"/>
      <circle cx="120" cy="120" r="89" pathLength="100" class="track" stroke="#294d40" stroke-width="2.3" stroke-dasharray="82.22 100"/>
      <circle cx="120" cy="120" r="89" pathLength="100" class="arc" id="ram-arc" stroke="var(--mint)" color="var(--mint)" stroke-width="2.3" stroke-dasharray="0 100"/>
      <path d="M28 120H12m200 0h16M120 15v-6m0 221v-6" stroke="#9de5e1" stroke-width=".7" fill="none"/></svg>
      <div class="readout cpu"><strong>עומס מעבד</strong><b id="cpu">…</b></div>
      <div class="readout ram"><strong>זיכרון בשימוש</strong><b id="ram">…</b><small id="ram-size"></small></div>
      <div class="error" id="error"></div>
    </div>
    <aside class="rail system"><article><header><h2>תהליכי המחשב</h2><span class="stamp"><time id="time"></time><i class="lamp"></i></span></header>
    <div class="sort" aria-label="מיון תהליכים"><button data-sort="byCpu" aria-pressed="true">מעבד</button><button data-sort="byMemory" aria-pressed="false">זיכרון</button></div>
    <div id="processes" class="list"></div></article></aside>
    <aside class="rail work"><article><header><h2>פעולות BDALAK</h2><small class="secondary" id="voice"></small></header><div class="list" id="active"></div><div class="history" id="history"></div></article>
    <article><h2>משימות אחרונות</h2><div class="list" id="owners"></div></article></aside>`;
  document.body.append(panel);
  const get = id => view.getElementById(id);
  const node = (tag, cls, text) => {
    const n = document.createElement(tag);
    n.className = cls; n.textContent = text; return n;
  };
  // Minute marks are a fixed scale. Only the two colored arcs encode measurements.
  const tickPaths = ["",""];
  for (let i = 0; i < 72; i++) {
    const angle = i * Math.PI / 36, major = i % 6 === 0;
    const pt = r => [(120 + r*Math.cos(angle)).toFixed(2),(120 + r*Math.sin(angle)).toFixed(2)].join(" ");
    tickPaths[+major] += "M"+pt(105)+"L"+pt(major ? 112 : 108);
  }
  tickPaths.forEach((d,i) => {
    const path = document.createElementNS("http://www.w3.org/2000/svg","path");
    path.setAttribute("d",d); path.setAttribute("stroke",i ? "#9af6f5" : "#538985");
    path.setAttribute("stroke-width",i ? "1.1" : ".65"); get("ticks").append(path);
  });
  let latest, sort = "byCpu";
  const pct = n => Math.round(n)+"%";
  const formats = new Intl.DateTimeFormat("he-IL",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});
  function list(id,rows,create,empty) {
    const box = get(id), key = JSON.stringify([rows,empty]);
    if (box.dataset.key === key) return;
    box.dataset.key = key;
    box.replaceChildren(...(rows.length ? rows.map(create) : empty ? [node("p","muted",empty)] : []));
  }
  const named = (title,cls) => {
    const label=node("bdi","name",title),wrap=node("div",cls,"");
    label.title=title; wrap.append(label); return wrap;
  };
  function processes() {
    const group = latest?.hardware?.[sort] || [];
    list("processes",group.map(p=>[p.name+(p.count>1?" ×"+p.count:""),sort==="byCpu" ? pct(p.cpu) : Math.round(p.bytes/1048576).toLocaleString()+" MiB"]), ([name,value])=>{
      const wrap = named(name,"item");wrap.append(node("bdi","value",value));return wrap;
    },latest?.error || "אוסף דגימות…");
  }
  function gauge(id,value) {
    get(id).textContent = value == null ? "…" : pct(value);
    get(id+"-arc").style.strokeDasharray = (value == null ? 0 : .8222*Math.min(100,Math.max(0,value)))+" 100";
  }
  function render(data) {
    latest=data; panel.hidden=false;
    const h=data.hardware;
    gauge("cpu",h?.cpu);gauge("ram",h ? 100*(1-h.available/h.total) : null);
    const gib = bytes=>(bytes/1073741824).toFixed(1);
    get("ram-size").textContent=h ? gib(h.total-h.available)+" / "+gib(h.total)+" GiB" : "";
    get("time").textContent=h?.time || "…"; get("error").textContent=data.error || "";
    get("voice").textContent=data.voice;processes();
    const jobs=(data.activity || []).slice().reverse();
    const active=jobs.filter(j=>j.active);
    const jobItem=([title,phase])=>{const wrap=named(title,"job");wrap.append(node("small","",phase));return wrap;};
    list("active",active.map(j=>[j.label,j.phase+" · "+Math.max(0,Math.floor(Date.now()/1000-j.started))+" שנ׳"]),jobItem,"אין פעולה רצה");
    list("history",jobs.filter(j=>!j.active).slice(0,3).map(j=>[j.label,j.phase]),jobItem,"");
    list("owners",data.owners || [],t=>{
      const wrap=named(t.title,"task");wrap.title=t.title+" · "+formats.format(t.modified*1000);return wrap;
    },data.taskState || "אין תיקי משימות באינדקס");
  }
  for(const button of view.querySelectorAll("[data-sort]")) button.onclick=()=>{
    sort=button.dataset.sort;
    for(const b of view.querySelectorAll("[data-sort]")) b.setAttribute("aria-pressed",String(b===button));
    processes();
  };
  chrome.webview.addEventListener("message",({data})=>{
    if(data.kind==="monitor") render(data);
    if(data.kind==="monitor-close") panel.hidden=true;
  });
})();
