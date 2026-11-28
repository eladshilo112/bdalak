using System;
using System.Diagnostics;
using System.Drawing;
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
    const int TalkKey=1505;
    readonly Color ink=Color.FromArgb(35,46,50), teal=Color.FromArgb(13,95,87);
    readonly Label title=new Label(), status=new Label(), hint=new Label();
    readonly RichTextBox history=new RichTextBox();
    readonly TextBox entry=new TextBox();
    readonly Button listen=new Button(), send=new Button();
    readonly string root=AppDomain.CurrentDomain.BaseDirectory;
    Process engine;
    bool ready,hotkey,recording,closing,finished;
    string lastError="";
    float scale;
    int Px(int logical){return (int)Math.Round(logical*scale);}

    BdalakWindow()
    {
        Text="בדלאק"; StartPosition=FormStartPosition.CenterScreen;
        AutoScaleMode=AutoScaleMode.None;
        using(var graphics=Graphics.FromHwnd(IntPtr.Zero)){scale=graphics.DpiX/96f;}
        Size=new Size(Px(760),Px(610)); MinimumSize=new Size(Px(540),Px(420));
        Font=new Font("Segoe UI",11); RightToLeft=RightToLeft.Yes;
        BackColor=Color.FromArgb(243,246,243); ForeColor=ink;
        title.Text="בדלאק"; title.Font=new Font("Segoe UI",24,FontStyle.Bold);
        title.TextAlign=ContentAlignment.MiddleRight;
        status.Text="מפעיל את השיחה…"; status.ForeColor=teal; status.TextAlign=ContentAlignment.MiddleLeft;
        status.AccessibleName="מצב בדלאק"; status.Name="VoiceStatus";
        hint.Text="לחיצה על ‎Ctrl + Home‎ מתחילה האזנה. בדלאק עונה אחרי הפסקה בדיבור.";
        hint.TextAlign=ContentAlignment.MiddleRight; hint.ForeColor=Color.FromArgb(60,78,78);
        history.ReadOnly=true; history.BackColor=Color.White; history.ForeColor=ink;
        history.BorderStyle=BorderStyle.FixedSingle; history.DetectUrls=false;
        history.RightToLeft=RightToLeft.Yes; history.SelectionAlignment=HorizontalAlignment.Right;
        history.Font=new Font("Segoe UI",13); history.AccessibleName="היסטוריית השיחה"; history.Name="ConversationHistory";
        entry.Multiline=true; entry.AcceptsReturn=false; entry.RightToLeft=RightToLeft.Yes; entry.TextAlign=HorizontalAlignment.Left;
        entry.Font=new Font("Segoe UI",13); entry.Name="MessageInput"; entry.AccessibleName="הודעה לבדלאק";
        entry.KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Enter && !e.Shift){e.SuppressKeyPress=true;Submit();}};
        listen.Text="התחל להקשיב"; send.Text="שלח"; listen.Name="ListenButton"; send.Name="SendButton";
        foreach(Button b in new[]{listen,send}){b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;b.Cursor=Cursors.Hand;b.Enabled=false;}
        listen.BackColor=teal;listen.ForeColor=Color.White;send.BackColor=Color.FromArgb(221,232,228);send.ForeColor=ink;
        listen.Click+=(s,e)=>Toggle();send.Click+=(s,e)=>Submit();
        Controls.AddRange(new Control[]{title,status,hint,history,entry,listen,send});
        Resize+=(s,e)=>Arrange(); Shown+=(s,e)=>{Arrange();StartEngine();};
    }
    void Arrange()
    {
        int w=ClientSize.Width,h=ClientSize.Height,p=Px(24);
        title.SetBounds(w-Px(220)-p,Px(12),Px(220),Px(51));status.SetBounds(p,Px(20),Math.Max(Px(160),w-Px(285)),Px(35));
        hint.SetBounds(p,Px(64),w-p*2,Px(32));history.SetBounds(p,Px(104),w-2*p,Math.Max(Px(58),h-Px(243)));
        entry.SetBounds(p,h-Px(125),w-p*2,Px(56));listen.SetBounds(w-p-Px(148),h-Px(56),Px(148),Px(37));send.SetBounds(p,h-Px(56),Px(95),Px(37));
    }
    void Ui(Action a){if(IsDisposed||!IsHandleCreated)return;try{BeginInvoke(a);}catch(InvalidOperationException){}}
    void StartEngine()
    {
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
        engine.Exited+=(s,e)=>Ui(()=>{finished=true;ready=false;send.Enabled=listen.Enabled=false;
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
        case "ready": ready=true; send.Enabled=listen.Enabled=true; status.Text=value;entry.Focus();break;
        case "state":recording=value=="מקשיב"||value=="מתמלל";status.Text=value;listen.Text=value=="מקשיב"?"סיים הקלטה":"התחל להקשיב";break;
        case "engine":if(!recording&&ready)status.Text=value;break;
        case "user":recording=false;listen.Text="התחל להקשיב";Append("אתה",value);break;
        case "assistant":Append("בדלאק",value);break;
        case "permission":Append("נדרש אישור",value);break;
        case "error":recording=false;status.Text="דרושה תשומת לב";Append("מערכת",value);break;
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
