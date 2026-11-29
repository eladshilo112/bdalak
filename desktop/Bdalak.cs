using System;
using System.Diagnostics;
using System.Drawing;
using System.Threading.Tasks;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

sealed class BdalakWindow : Form
{
    [DllImport("user32.dll", SetLastError=true)] static extern bool RegisterHotKey(IntPtr handle,int id,uint modifiers,uint key);
    [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr handle,int id);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr handle);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr handle,int command);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd,int attribute,ref int value,int size);
    const int TalkKey=1505;
    readonly Color ink=Color.FromArgb(226,240,232), teal=Color.FromArgb(101,227,158);
    readonly CircuitBoard board=new CircuitBoard();
    readonly Button drawer=new Button(), tour=new Button(), monitor=new Button();
    bool details, boardFullscreen;
    FormWindowState previousWindow;
    FormBorderStyle previousBorder;
    readonly Label title=new Label(), status=new Label(), hint=new Label();
    readonly RichTextBox history=new RichTextBox();
    readonly TextBox entry=new TextBox();
    readonly Button listen=new Button(), send=new Button(), continuous=new Button();
    readonly string root=AppDomain.CurrentDomain.BaseDirectory;
    Process engine;
    bool ready,hotkey,recording,closing,finished;
    string lastError="";
    float scale;
    int Px(int logical){return (int)Math.Round(logical*scale);}

    BdalakWindow()
    {
        Text="BDALAK"; StartPosition=FormStartPosition.CenterScreen;Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode=AutoScaleMode.None;
        using(var graphics=Graphics.FromHwnd(IntPtr.Zero)){scale=graphics.DpiX/96f;}
        var work=Screen.FromPoint(Cursor.Position).WorkingArea;
        MinimumSize=new Size(Math.Min(work.Width,Px(570)),Math.Min(work.Height,Px(370)));
        Size=new Size(Math.Min(work.Width,Px(1040)),Math.Min(work.Height,Px(655)));
        Font=new Font("Segoe UI",11); RightToLeft=RightToLeft.Yes;
        BackColor=Color.FromArgb(7,16,13); ForeColor=ink;
        status.TextChanged+=(s,e)=>{
            board.SetVoiceState(status.Text);
            switch(status.Text){
            case "מקשיב":board.Mode="listening";break;
            case "מדבר":board.Mode="speaking";break;
            case "מתמלל":case "מכין תשובה":board.Mode="thinking";break;
            default:board.Mode="idle";break;
            }
        };
        title.Text="BDALAK"; title.Font=new Font("Segoe UI",24,FontStyle.Bold);
        title.TextAlign=ContentAlignment.MiddleRight;
        status.Text="מפעיל את השיחה…"; status.ForeColor=teal; status.TextAlign=ContentAlignment.MiddleLeft;
        status.AccessibleName="מצב BDALAK"; status.Name="VoiceStatus";
        hint.Text="‎Ctrl + Home‎";
        hint.TextAlign=ContentAlignment.MiddleCenter; hint.ForeColor=Color.FromArgb(157,183,201);
        history.ReadOnly=true; history.BackColor=Color.FromArgb(13,25,21); history.ForeColor=ink;
        history.BorderStyle=BorderStyle.FixedSingle; history.DetectUrls=false;
        history.RightToLeft=RightToLeft.Yes; history.SelectionAlignment=HorizontalAlignment.Right;
        history.Font=new Font("Segoe UI",13); history.AccessibleName="היסטוריית השיחה"; history.Name="ConversationHistory";
        entry.Multiline=true; entry.AcceptsReturn=false; entry.RightToLeft=RightToLeft.Yes; entry.TextAlign=HorizontalAlignment.Left;
        entry.Font=new Font("Segoe UI",13); entry.Name="MessageInput"; entry.AccessibleName="הודעה אל BDALAK";
        entry.KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Enter && !e.Shift){e.SuppressKeyPress=true;Submit();}};
        listen.Text="התחל להקשיב"; send.Text="שלח"; listen.Name="ListenButton"; send.Name="SendButton";
        continuous.Text="שיחה רציפה";continuous.AccessibleName=continuous.Text;continuous.Click+=(s,e)=>{if(ready)Write("desktop:continuous");};
        continuous.BackColor=Color.FromArgb(20,45,33);continuous.ForeColor=ink;
        foreach(Button b in new[]{listen,send,continuous}){b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;b.Cursor=Cursors.Hand;b.Enabled=false;}
        entry.BackColor=Color.FromArgb(18,32,26);entry.ForeColor=ink;
        listen.BackColor=teal;listen.ForeColor=BackColor;send.BackColor=Color.FromArgb(30,54,42);send.ForeColor=ink;
        listen.Click+=(s,e)=>Toggle();send.Click+=(s,e)=>Submit();
        drawer.Text="תמליל והקלדה";tour.Text="סיור בלוח";monitor.Text="הצג מדדים";
        foreach(var b in new[]{drawer,tour,monitor}){b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;b.BackColor=Color.FromArgb(18,36,27);b.ForeColor=ink;b.Cursor=Cursors.Hand;}
        monitor.Click+=(s,e)=>board.SetMonitor(!board.MonitorOpen);
        board.MonitorChanged=show=>monitor.Text=show?"הסתר מדדים":"הצג מדדים";
        board.RequestTasks=()=>{if(ready)Write("desktop:monitor-tasks");};
        board.OpenOwner=key=>{if(ready && System.Text.RegularExpressions.Regex.IsMatch(key,@"\A[0-9a-f]{10}\z"))Write("desktop:text:"+Convert.ToBase64String(Encoding.UTF8.GetBytes("פתח ריצה מקורית "+key)));};
        board.Followup=value=>{if(ready && System.Text.RegularExpressions.Regex.IsMatch(value,@"^[0-9a-f]{10} [\s\S]{1,1800}$"))Write("desktop:text:"+Convert.ToBase64String(Encoding.UTF8.GetBytes("משימת המשך "+value)));};
        drawer.Click+=(s,e)=>OpenDetails(!details);
        tour.Click+=async(s,e)=>{if(board.Connected){await board.ExecuteScriptAsync("cine ? endCine() : startCine()");board.Focus();}};
        board.Fullscreen=SetBoardFullscreen;
        board.ToggleFullscreen=()=>SetBoardFullscreen(!boardFullscreen);
        KeyPreview=true;
        KeyDown+=(s,e)=>{if(e.KeyCode==Keys.F11 || (boardFullscreen && e.KeyCode==Keys.Escape)){
            e.SuppressKeyPress=true;SetBoardFullscreen(e.KeyCode==Keys.Escape?false:!boardFullscreen);}};
        board.Failed=message=>{Append("מערכת",message);OpenDetails(true);};
        Controls.AddRange(new Control[]{board,title,status,hint,history,entry,listen,send,continuous,drawer,tour,monitor});
        Resize+=(s,e)=>Arrange(); Shown+=async(s,e)=>{
            Arrange();board.SetMonitor(true);StartEngine();
            try{await board.Start();}
            catch(Exception ex){board.Failed("לא ניתן לפתוח את לוח המעגלים. "+ex.Message);}
        };
    }
    void Arrange()
    {
        int w=ClientSize.Width,h=ClientSize.Height;
        bool open=details && !boardFullscreen;
        title.Visible=history.Visible=entry.Visible=send.Visible=open;
        drawer.Visible=tour.Visible=listen.Visible=continuous.Visible=status.Visible=!boardFullscreen;
        monitor.Visible=!boardFullscreen;
        tour.Visible=!boardFullscreen && w>Px(745);
        status.Visible=!boardFullscreen && w>Px(650);
        hint.Visible=!boardFullscreen && w>Px(920);
        int bar=boardFullscreen?0:Px(54);
        int side=open?Math.Min(w/2,Px(350)):0;
        board.SetBounds(0,0,w-side,h-bar);
        int y=h-Px(43),p=Px(10);
        listen.SetBounds(w-p-Px(112),y,Px(112),Px(33));
        continuous.SetBounds(w-p-Px(228),y,Px(108),Px(33));
        drawer.SetBounds(p,y,Px(112),Px(33)); tour.SetBounds(p+Px(118),y,Px(96),Px(33));
        int monitorX=p+Px(tour.Visible?220:118);
        monitor.SetBounds(monitorX,y,Px(111),Px(33));
        status.SetBounds(monitorX+Px(117),y,Math.Min(Px(143),Math.Max(Px(65),w-monitorX-Px(375))),Px(33));
        hint.SetBounds(w-Px(367),y,Px(122),Px(33));
        if(open){
            int x=w-side+p,cw=side-2*p;
            title.Text="שיחה"; title.SetBounds(x,p,cw,Px(52));
            history.SetBounds(x,Px(66),cw,Math.Max(Px(50),h-bar-Px(174)));
            entry.SetBounds(x,h-bar-Px(99),cw,Px(50));
            send.SetBounds(x,h-bar-Px(42),Px(85),Px(33));
        }
    }
    void OpenDetails(bool show){
        details=show;drawer.Text=show?"סגור תמליל":"תמליל והקלדה";
        if(show && boardFullscreen)SetBoardFullscreen(false);
        Arrange();if(show && ready)entry.Focus();
    }
    void SetBoardFullscreen(bool on){
        if(boardFullscreen==on)return;
        boardFullscreen=on;
        if(on){previousWindow=WindowState;previousBorder=FormBorderStyle;FormBorderStyle=FormBorderStyle.None;WindowState=FormWindowState.Maximized;}
        else{FormBorderStyle=previousBorder;WindowState=previousWindow;}
        Arrange();
    }
    void Ui(Action a){if(IsDisposed||!IsHandleCreated)return;try{BeginInvoke(a);}catch(InvalidOperationException){}}
    void StartEngine()
    {
        int dark=1;DwmSetWindowAttribute(Handle,20,ref dark,4);
        hotkey=RegisterHotKey(Handle,TalkKey,0x4002,0x24); // MOD_NOREPEAT | MOD_CONTROL, VK_HOME
        if(!hotkey)hint.Text="קיצור המקלדת תפוס ביישום אחר. אפשר להתחיל האזנה בכפתור.";
        var pi=new ProcessStartInfo(Path.Combine(root,@"backtalk\.venv\Scripts\python.exe"),"-X utf8 -u desktop_engine.py");
        pi.WorkingDirectory=root;pi.UseShellExecute=false;pi.CreateNoWindow=true;
        pi.RedirectStandardInput=true;pi.RedirectStandardOutput=true;pi.RedirectStandardError=true;
        pi.StandardOutputEncoding=Encoding.UTF8;pi.StandardErrorEncoding=Encoding.UTF8;
        pi.EnvironmentVariables["PYTHONUTF8"]="1";
        engine=new Process{StartInfo=pi,EnableRaisingEvents=true};
        engine.OutputDataReceived+=(s,e)=>{if(e.Data!=null)Ui(()=>Receive(e.Data));};
        engine.ErrorDataReceived+=(s,e)=>{if(!String.IsNullOrWhiteSpace(e.Data))lastError=e.Data;};
        engine.Exited+=(s,e)=>Ui(()=>{finished=true;ready=false;send.Enabled=listen.Enabled=false;board.EngineStopped();
            status.Text="השיחה הסתיימה";if(closing)Close();else if(engine.ExitCode!=0)
            {Append("מערכת",String.IsNullOrWhiteSpace(lastError)?"מנוע השיחה נעצר. בדוק אם כבר פתוחה שיחה.":lastError);}});
        try{engine.Start();engine.BeginOutputReadLine();engine.BeginErrorReadLine();}
        catch(Exception e){finished=true;status.Text="ההפעלה נכשלה";Append("מערכת",e.Message);}
    }
    void Write(string line)
    {
        if(finished || engine==null)return;
        try{var b=Encoding.UTF8.GetBytes(line+"\n");var stream=engine.StandardInput.BaseStream;stream.Write(b,0,b.Length);stream.Flush();}
        catch(IOException){status.Text="החיבור למנוע השיחה נסגר";}
        catch(InvalidOperationException){status.Text="מנוע השיחה אינו פעיל";}
    }
    void Submit()
    {
        string message=entry.Text.Trim();
        if(!ready||message.Length==0)return;
        Write("desktop:text:"+Convert.ToBase64String(Encoding.UTF8.GetBytes(message)));entry.Clear();entry.Focus();
    }
    void Toggle(){if(ready&&!closing)Write("desktop:listen");}
    void Append(string speaker,string message)
    {
        history.Select(history.TextLength,0);history.SelectionAlignment=HorizontalAlignment.Right;
        using(var bold=new Font(history.Font.FontFamily,10,FontStyle.Bold)){
            history.SelectionFont=bold;history.SelectionColor=teal;history.AppendText(speaker+"\n");}
        history.SelectionFont=history.Font;history.SelectionColor=ink;history.AppendText(message+"\n\n");
        history.SelectionStart=history.TextLength;history.ScrollToCaret();
    }
    void Receive(string line)
    {
        if(!line.StartsWith("@bdalak\t")){if(line.IndexOf("ANOTHER VOICE LINE",StringComparison.Ordinal)>=0)lastError="כבר פעילה שיחה אחרת.";return;}
        var fields=line.Split('\t');if(fields.Length!=3)return;
        string value;try{value=Encoding.UTF8.GetString(Convert.FromBase64String(fields[2]));}catch(FormatException){return;}
        switch(fields[1]){
        case "ready": ready=true; continuous.Enabled=send.Enabled=listen.Enabled=true; status.Text=value;if(board.MonitorOpen)Write("desktop:monitor-tasks");if(details)entry.Focus();else board.Focus();break;
        case "monitor-command":if(value=="manage")board.Manage();else board.SetMonitor(value=="open");break;
        case "workloads":board.SetWorkloads(value);break;
        case "activity":board.SetActivity(value);break;
        case "tasks":board.SetTasks(value);break;
        case "continuous":continuous.Text=value=="on"?"הפסק שיחה רציפה":"שיחה רציפה";break;
        case "state":recording=value=="מקשיב"||value=="מתמלל";status.Text=value;listen.Text=value=="מקשיב"?"סיים הקלטה":"התחל להקשיב";break;
        case "engine":if(!recording&&ready)status.Text=value;break;
        case "user":recording=false;listen.Text="התחל להקשיב";Append("אתה",value);break;
        case "assistant":Append("BDALAK",value);break;
        case "permission":OpenDetails(true);Append("נדרש אישור",value);break;
        case "error":OpenDetails(true);recording=false;status.Text="דרושה תשומת לב";Append("מערכת",value);break;
        }
    }
    protected override void WndProc(ref Message m)
    {if(m.Msg==0x0312 && m.WParam.ToInt32()==TalkKey){Toggle();return;}base.WndProc(ref m);}
    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if(hotkey){UnregisterHotKey(Handle,TalkKey);hotkey=false;}
        if(!finished && engine!=null){
            e.Cancel=true;if(closing)return;closing=true;ready=false;listen.Enabled=send.Enabled=false;
            status.Text="סוגר את השיחה…";Write("desktop:quit");
            var deadline=new System.Windows.Forms.Timer{Interval=15000};
            deadline.Tick+=(s,t)=>{deadline.Stop();deadline.Dispose();try{if(!engine.HasExited)engine.Kill();}catch(InvalidOperationException){}};
            deadline.Start();
        }
        base.OnFormClosing(e);
    }
    [STAThread]static void Main()
    {
        bool first;using(var singleton=new Mutex(true,@"Local\BdalakNativeDesktop",out first)){
            if(!first){foreach(Process p in Process.GetProcessesByName(Process.GetCurrentProcess().ProcessName)){
                if(p.MainWindowHandle!=IntPtr.Zero){ShowWindow(p.MainWindowHandle,9);SetForegroundWindow(p.MainWindowHandle);break;}}return;}
            SetProcessDPIAware();Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new BdalakWindow());
        }
    }
}
