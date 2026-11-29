(() => {
 const view=document.getElementById("bd-monitor")?.shadowRoot;
 if(!view||view.getElementById("wm"))return;
 const el=(tag,cls,text)=>{const e=document.createElement(tag);e.className=cls;e.textContent=text||"";return e};
 const wm=el("article","","");wm.id="wm";
 wm.innerHTML=`<style>
 #wm button,#wm select,#wm input,#wm textarea{font:inherit;color:#dcf5e9;background:#112a26;border:1px solid #44675f;border-radius:3px;padding:3px 5px}
 #wm button{cursor:pointer}#wm small{display:block;color:#b7d3c8}#wm .stats{margin:4px 0;color:#c1e2d8}
 .system:has(#wm.open){width:min(33vw,415px);max-height:86%;z-index:3}.system:has(#wm.open)>article:first-child .list{max-height:40px}#wm details{margin-top:4px;font-size:11px;color:#b4d3c8}#wm .changes{max-height:70px;overflow:auto}
 #wm.open{background:#071c1af7}#wm .line{display:flex;align-items:center;gap:5px;margin:4px 0}#wm input,#wm textarea{min-width:0;flex:1}
 #wm .jobs{max-height:min(23vh,165px);overflow:auto}#wm .record{display:flex;align-items:center;border-top:1px solid #34544a;gap:4px;padding:3px 0}
 #wm .record button:first-child{flex:1;text-align:right;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 #wm .chosen{color:#a4e5dc;overflow-wrap:anywhere}#wm textarea{width:100%;resize:vertical}#wm [hidden]{display:none}
 </style><header><h2>מנהל ריצות</h2><button class="toggle">פתח</button></header><p class="stats">קורא נתונים מקומיים…</p>
 <div class="more" hidden><div class="line"><select aria-label="סינון"><option>הכול</option><option>דורש טיפול</option><option>במעקב</option><option>AINATION</option><option>Codex</option><option>Claude Code</option></select><input aria-label="חיפוש ריצה" placeholder="חיפוש לפי שם או מצב"></div>
 <div class="jobs"></div><p class="chosen"></p><div class="dispatch" hidden><button class="owner" hidden>פתח את השיחה המקורית</button><small>המשך עצמאי אצל BDALAK עבור הפריט שנבחר</small><textarea rows="2" maxlength="1800" aria-label="הנחיה למשימת המשך"></textarea><button class="run">שלח</button></div><details><summary>שינויי מצב אחרונים</summary><div class="changes"></div></details></div><small class="clock"></small>`;
 view.querySelector(".system").append(wm);
 const get=s=>wm.querySelector(s);let rows=[],selected=null,pins=[];
 try{pins=JSON.parse(localStorage.getItem("bdalak-work-pins")||"[]")}catch{}
 const filter=get("select"),search=get("input");
 function draw(){
  const filtered=rows.filter(r=>(filter.value==="הכול"||filter.value==="במעקב"&&pins.includes(r.key)||filter.value==="דורש טיפול"&&r.attention||filter.value==="AINATION"&&r.aination||filter.value===r.lane)&&[r.title,r.status,r.kind].join(" ").toLowerCase().includes(search.value.toLowerCase()));
  get(".jobs").replaceChildren(...filtered.map(r=>{
   const line=el("div","record");const select=el("button","",r.title),pin=el("button","",pins.includes(r.key)?"★":"☆");
   select.title=r.title+" · "+r.status;pin.title=pins.includes(r.key)?"הסר ממעקב":"הוסף למעקב";
   select.onclick=()=>{selected=r.key;get(".chosen").textContent=[r.title,r.lane,r.kind,r.status].join(" · ");get(".dispatch").hidden=false;get(".owner").hidden=!(r.thread||r.backgroundId);get(".run").textContent=r.lane==="Claude Code"?"בקש ניתוח מקלוד":"העבר לקודקס"};
   pin.onclick=()=>{pins=pins.includes(r.key)?pins.filter(k=>k!==r.key):pins.concat(r.key);localStorage.setItem("bdalak-work-pins",JSON.stringify(pins));draw()};
   line.append(select,el("small","",r.status),pin);return line;
  }));
  if(!filtered.length)get(".jobs").textContent="אין פריטים בתצוגה הזו";
 }
 function open(value){wm.classList.toggle("open",value);get(".more").hidden=!value;get(".toggle").textContent=value?"צמצם":"פתח";if(value)draw()}
 get(".toggle").onclick=()=>open(!wm.classList.contains("open"));search.oninput=draw;filter.onchange=draw;
 get(".owner").onclick=()=>{if(rows.some(r=>r.key===selected&&(r.thread||r.backgroundId)))chrome.webview.postMessage("open-owner:"+selected)};
 get(".run").onclick=()=>{const input=get("textarea");const instruction=input.value.trim();if(!instruction||!rows.some(r=>r.key===selected))return;chrome.webview.postMessage("followup:"+selected+" "+instruction);input.value="";get(".chosen").textContent="ההנחיה הועברה אל BDALAK. מצב הבקשה מופיע בפעולות BDALAK."};
 chrome.webview.addEventListener("message",({data})=>{
  if(data.kind==="manage")open(true);
  if(data.kind!=="workloads")return;
  rows=data.data.rows||[];
  get(".stats").textContent=rows.filter(r=>r.lane==="Codex"&&r.kind==="שיחה").length+" שיחות קודקס · "+rows.filter(r=>r.lane==="Claude Code").length+" קלוד קוד · "+rows.filter(r=>r.aination).length+" פריטי AINATION";
  get(".clock").textContent=rows.filter(r=>r.attention).length+" דורשים טיפול · "+data.data.time+(data.data.errors.length?" · מקורות חסרים: "+data.data.errors.join(", "):"");
  get(".changes").replaceChildren(...(data.data.changes||[]).map(r=>el("div","",new Date(r.at*1000).toLocaleTimeString("he-IL",{hour:"2-digit",minute:"2-digit"})+" · "+r.title+" · "+r.state)));
  if(selected&&!rows.some(r=>r.key===selected)){selected=null;get(".dispatch").hidden=true;get(".chosen").textContent="הפריט כבר אינו ברשימה"}
  if(wm.classList.contains("open"))draw();
 });
})();
