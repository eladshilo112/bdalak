using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// The original face consumes /config and /state. Serve those to this control
// in memory so there is no browser tab, TCP listener, or second microphone.
sealed class CircuitBoard : WebView2
{
    const string Origin = "https://bdalak.invalid";
    readonly string root=AppDomain.CurrentDomain.BaseDirectory;
    readonly JavaScriptSerializer json=new JavaScriptSerializer();
    static readonly double[] Quiet=new double[64];
    public string Mode="idle";
    public bool Connected;
    public Action<bool> Fullscreen;
    public Action ToggleFullscreen;
    public Action<string> Failed;
    public Action<bool> MonitorChanged;
    public Action RequestTasks;
    public Action<string> Followup;
    public Action<string> OpenOwner;
    object workloads;
    public void SetWorkloads(string raw){workloads=json.DeserializeObject(raw);PublishWorkloads();}
    void PublishWorkloads(){if(Connected && !IsDisposed && CoreWebView2!=null && workloads!=null)CoreWebView2.PostWebMessageAsJson(json.Serialize(new{kind="workloads",data=workloads}));}
    public void Manage(){SetMonitor(true);if(Connected)CoreWebView2.PostWebMessageAsJson("{\"kind\":\"manage\"}");}
    public bool MonitorOpen { get; private set; }
    readonly System.Windows.Forms.Timer monitorTimer=new System.Windows.Forms.Timer { Interval=2000 };
    HostMonitor sampler=new HostMonitor();
    bool sampling;
    object hardware, activity=new object[0], owners;
    string hostError, voiceState="מפעיל", taskState="טוען";
    DateTime nextTasks=DateTime.MinValue;
    public CircuitBoard(){monitorTimer.Tick+=async(s,e)=>await SampleMonitor();}
    protected override void Dispose(bool disposing){if(disposing)monitorTimer.Dispose();base.Dispose(disposing);}
    public void SetMonitor(bool show){
        if(MonitorOpen==show)return;
        MonitorOpen=show;
        monitorTimer.Enabled=show;
        if(MonitorChanged!=null)MonitorChanged(show);
        if(show){sampler=new HostMonitor();nextTasks=DateTime.MinValue;hardware=null;hostError=null;}
        SendMonitor();
        if(show)SampleNow();
        else if(Connected)CoreWebView2.PostWebMessageAsJson("{\"kind\":\"monitor-close\"}");
    }
    async void SampleNow(){await SampleMonitor();}
    async Task SampleMonitor(){
        if(!MonitorOpen || sampling || !Visible || FindForm()==null || FindForm().WindowState==System.Windows.Forms.FormWindowState.Minimized)return;
        sampling=true;
        var source=sampler;
        try{
            if(DateTime.UtcNow>=nextTasks){nextTasks=DateTime.UtcNow.AddSeconds(30);if(RequestTasks!=null)RequestTasks();}
            var data=await Task.Run(()=>source.Sample());
            if(source==sampler){hardware=data;hostError=null;}
        }catch(Exception){if(source==sampler){hardware=null;hostError="נתוני Windows אינם זמינים כעת";}}
        finally{sampling=false;SendMonitor();}
    }
    public void SetActivity(string value){activity=json.DeserializeObject(value);SendMonitor();}
    public void SetTasks(string value){owners=json.DeserializeObject(value);taskState=owners==null?"קריאת תיקי המשימות נכשלה":"";SendMonitor();}
    public void SetVoiceState(string value){voiceState=value;SendMonitor();}
    public void EngineStopped(){activity=new object[0];voiceState="מנוע השיחה סגור";SendMonitor();}
    void SendMonitor(){
        if(IsDisposed || Disposing || !Connected || !MonitorOpen || CoreWebView2==null)return;
        CoreWebView2.PostWebMessageAsJson(json.Serialize(new{kind="monitor",hardware=hardware,error=hostError,
            activity=activity,owners=owners,taskState=taskState,voice=voiceState}));
    }
    sealed class Wave {public double ts {get;set;} public double[] samples {get;set;}}

    public async Task Start()
    {
        DefaultBackgroundColor=Color.FromArgb(6,13,11);
        var profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Bdalak","BoardView");
        var env=await CoreWebView2Environment.CreateAsync(null,profile);
        await EnsureCoreWebView2Async(env);
        CoreWebView2.IsMuted=true;
        CoreWebView2.Settings.AreDevToolsEnabled=false;
        CoreWebView2.Settings.AreDefaultContextMenusEnabled=false;
        CoreWebView2.Settings.IsStatusBarEnabled=false;
        CoreWebView2.Settings.IsZoomControlEnabled=false;
        CoreWebView2.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
        CoreWebView2.NewWindowRequested+=(s,e)=>e.Handled=true;
        CoreWebView2.NavigationStarting+=(s,e)=>{if(e.Uri!=Origin+"/faces/board/index.html")e.Cancel=true;};
        CoreWebView2.ContainsFullScreenElementChanged+=(s,e)=>{if(Fullscreen!=null)Fullscreen(CoreWebView2.ContainsFullScreenElement);};
        CoreWebView2.WebMessageReceived+=(s,e)=>{
            if(e.Source!=Origin+"/faces/board/index.html")return;
            var command=e.TryGetWebMessageAsString();
            if(command=="toggle-screen" && ToggleFullscreen!=null)ToggleFullscreen();
            else if(command=="exit-screen" && Fullscreen!=null)Fullscreen(false);
            else if(command=="close-monitor")SetMonitor(false);
            else if(command.StartsWith("followup:") && command.Length<=1925 && Followup!=null)Followup(command.Substring(9));
            else if(command.StartsWith("open-owner:") && OpenOwner!=null)OpenOwner(command.Substring(11));
        };
        await CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(
            "addEventListener('keydown',e=>{if(e.code==='KeyF'||e.code==='F11'||e.code==='Escape'){e.preventDefault();e.stopImmediatePropagation();chrome.webview.postMessage(e.code==='Escape'?'exit-screen':'toggle-screen');}},true)");
        CoreWebView2.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
        CoreWebView2.WebResourceRequested+=(s,e)=>{
            var uri=new Uri(e.Request.Uri);
            string mime="text/plain";byte[] bytes=null;
            if(uri.GetLeftPart(UriPartial.Authority)==Origin && e.Request.Method=="GET"){
                switch(uri.AbsolutePath){
                case "/faces/board/index.html":mime="text/html; charset=utf-8";bytes=File.ReadAllBytes(Path.Combine(root,@"ai-visualizer\faces\board\index.html"));break;
                case "/core.js":mime="application/javascript";bytes=File.ReadAllBytes(Path.Combine(root,@"ai-visualizer\core.js"));break;
                case "/config":mime="application/json";bytes=Encoding.UTF8.GetBytes("{\"name\":\"BDALAK\",\"thinking_sound\":false}");break;
                case "/state":mime="application/json";bytes=Encoding.UTF8.GetBytes(Bus());break;
                }
            }
            bool ok=bytes!=null;
            e.Response=env.CreateWebResourceResponse(new MemoryStream(bytes??new byte[0]),ok?200:404,ok?"OK":"Not Found","Content-Type: "+mime+"\r\nCache-Control: no-store");
        };
        CoreWebView2.NavigationCompleted+=async(s,e)=>{
            if(!e.IsSuccess){if(Failed!=null)Failed("טעינת לוח המעגלים נכשלה");return;}
            // Readiness means that the real named canvas and its drawing loop loaded.
            var live=await ExecuteScriptAsync("!!(document.getElementById('stage') && typeof AV !== 'undefined' && !AV.demo)");
            Connected=live=="true";
            if(Connected){
                await ExecuteScriptAsync(File.ReadAllText(Path.Combine(root,@"desktop\monitor.js"),Encoding.UTF8));
                await ExecuteScriptAsync(File.ReadAllText(Path.Combine(root,@"desktop\workloads.js"),Encoding.UTF8));
                SendMonitor();
                PublishWorkloads();
            }
            if(!Connected && Failed!=null)Failed("לוח המעגלים לא נטען");
        };
        CoreWebView2.Navigate(Origin+"/faces/board/index.html");
    }
    string Bus()
    {
        double[] samples=Quiet;
        double level=0;
        if(Mode=="speaking"){
            try{
                var w=json.Deserialize<Wave>(File.ReadAllText(Path.Combine(root,@"signals\.voice_waveform")));
                double age=(DateTime.UtcNow-new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc)).TotalSeconds-w.ts;
                if(age>=0 && age<0.65 && w.samples!=null && w.samples.Length==64){
                    samples=w.samples;
                    level=Math.Min(1.0,samples.Average(v=>Math.Abs(v))/3000.0);
                }
            }catch(IOException){}catch(ArgumentException){}catch(InvalidOperationException){}
        }
        return json.Serialize(new{state=Mode,level=level,samples=samples,alert=false,loading=false});
    }
}
