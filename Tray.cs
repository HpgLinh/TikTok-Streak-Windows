// Biên dịch bằng .NET Framework có sẵn trên Windows. Không cần quyền quản trị.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using System.Globalization;
using System.Collections.Generic;

sealed class StreakTray : ApplicationContext {
    const string Title = "TikTok Streak";
    const string TaskName = "TikTokStreak-Daily";
    const string StopName = @"Local\TikTokStreak.Tray.Close";
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Pause = Path.Combine(Root, ".paused");
    static readonly string Exe = Path.Combine(Root, @".venv\Scripts\pythonw.exe");
    static readonly string Status = Path.Combine(Root, ".tray-status");
    readonly NotifyIcon tray = new NotifyIcon();
    readonly ContextMenuStrip menu = new ContextMenuStrip();
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly EventWaitHandle stop = new EventWaitHandle(false, EventResetMode.ManualReset, StopName);
    readonly ToolStripMenuItem title, next, last, count, toggle;
    readonly Icon active = MakeIcon(Color.FromArgb(255,101,37),Color.FromArgb(255,220,94));
    readonly Icon paused = MakeIcon(Color.FromArgb(143,154,171),Color.White);
    readonly Icon busy = MakeIcon(Color.FromArgb(8,193,201),Color.White);
    readonly Icon error = MakeIcon(Color.FromArgb(239,53,80),Color.White);
    string summary, details;
    bool enabled;
    int ticks;

    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr icon);
    static Icon MakeIcon(Color body, Color core) {
        using (var bmp = new Bitmap(64,64))
        using (var g = Graphics.FromImage(bmp))
        using (var outer = new GraphicsPath())
        using (var inner = new GraphicsPath())
        using (var navy = new SolidBrush(Color.FromArgb(25,32,52)))
        using (var a = new SolidBrush(body))
        using (var b = new SolidBrush(core)) {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.FillEllipse(navy,0,0,64,64);
            outer.AddBezier(30,5,30,19,10,22,11,39);
            outer.AddBezier(11,39,12,64,51,65,53,39);
            outer.AddBezier(53,39,54,30,49,24,46,20);
            outer.AddBezier(46,20,46,27,41,29,39,29);
            outer.AddBezier(39,29,43,18,36,9,30,5);
            inner.AddBezier(31,29,29,38,21,39,22,47);
            inner.AddBezier(22,47,23,60,42,59,42,47);
            inner.AddBezier(42,47,42,39,35,33,31,29);
            g.FillPath(a,outer); g.FillPath(b,inner);
            IntPtr h = bmp.GetHicon();
            try { using(var icon=Icon.FromHandle(h)) return (Icon)icon.Clone(); }
            finally { DestroyIcon(h); }
        }
    }

    static dynamic GetTask(string name) {
        dynamic service = Activator.CreateInstance(Type.GetTypeFromProgID("Schedule.Service",true));
        service.Connect();
        dynamic task = service.GetFolder(@"\").GetTask(name);
        if (name == TaskName) {
            dynamic actions = task.Definition.Actions;
            if ((int)actions.Count != 1 ||
                !String.Equals((string)actions[1].Path, Exe, StringComparison.OrdinalIgnoreCase) ||
                !String.Equals((string)actions[1].Arguments, "\"" + Path.Combine(Root,"main.py") + "\" --send",StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Tác vụ không trỏ tới đúng bản cài. Hãy kiểm tra Task Scheduler.");
        }
        return task;
    }
    static void Change(dynamic task, bool on, string flag) {
        bool wasPaused = File.Exists(flag);
        if (!on) File.WriteAllText(flag, DateTime.Now.ToString("s"));
        try {
            task.Enabled = on;
            if ((bool)task.Enabled != on) throw new IOException("Windows chưa cập nhật lịch.");
            if (on && File.Exists(flag)) File.Delete(flag);
        } catch {
            if (!on && !wasPaused && (bool)task.Enabled) File.Delete(flag);
            throw;
        }
    }
    ToolStripMenuItem Item(string caption, Action act) {
        var item = new ToolStripMenuItem(caption);
        if (act == null) item.Enabled = false;
        else item.Click += delegate {
            try { act(); } catch(Exception e) { MessageBox.Show(e.Message,Title,MessageBoxButtons.OK,MessageBoxIcon.Warning); }
        };
        menu.Items.Add(item);
        return item;
    }
    void OpenText(string file) {
        string path=Path.Combine(Root,file);
        if (!File.Exists(path)) throw new FileNotFoundException("Không tìm thấy " + file);
        Process.Start(Path.Combine(Environment.SystemDirectory,"notepad.exe"),"\""+path+"\"");
    }
    void ShowStatus() {
        Refresh();
        MessageBox.Show(summary+"\n\n"+details,Title,MessageBoxButtons.OK,MessageBoxIcon.Information);
    }
    void Toggle() {
        bool desired = !enabled;
        if (desired && MessageBox.Show("Bật gửi tin Hi thật cho các cuộc trò chuyện trong friends.txt?\n\nHãy kiểm tra danh sách bằng chế độ quét thử trước. Windows có thể chạy bù sau khi bật.",
            Title, MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        dynamic task = GetTask(TaskName);
        Change(task,desired,Pause);
        Refresh();
        tray.ShowBalloonTip(2800,Title,desired ? "Đã bật lịch gửi hằng ngày." : "Đã tắt lịch. Lượt đang chạy sẽ dừng trước tin tiếp theo.",ToolTipIcon.Info);
    }
    void Refresh() {
        try {
            dynamic t=GetTask(TaskName);
            enabled = (bool)t.Enabled && !File.Exists(Pause);
            int state=(int)t.State;
            int result=(int)t.LastTaskResult;
            bool running=state==4 || state==2;
            bool never=result==267011 || ((DateTime)t.LastRunTime).Year<2001;
            bool problem=!running && !never && result!=0;
            DateTime when=(DateTime)t.NextRunTime;
            string time=when.Year>2000 ? when.ToString("HH:mm · dd/MM/yyyy") : "Chờ Windows cập nhật";
            string outcome=result==0 ? "Hoàn tất" : result==2 ? "Đã dừng an toàn, xem nhật ký" : "Cần kiểm tra nhật ký (mã "+result+")";
            summary=!enabled ? "Đã tắt lịch" : running ? "Đang chạy" : problem ? "Lịch bật · Cần kiểm tra" : "Lịch đang bật";
            title.Text=Title+"  •  "+summary;
            next.Text=enabled ? "Lần tới  "+time : "Lịch 00:05 đã tắt";
            last.Text=running ? "Đang xử lý danh sách" : never ? "Chưa chạy theo lịch" :
                "Lần trước  "+((DateTime)t.LastRunTime).ToString("HH:mm dd/MM")+" · "+outcome;
            string list=Path.Combine(Root,"friends.txt");
            if (File.Exists(list)) {
                var names=File.ReadAllLines(list).Select(x=>x.Trim()).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
                count.Text=names.Count(x=>x.StartsWith("@"))+" cá nhân  ·  "+
                    names.Count(x=>x.StartsWith("group:",StringComparison.OrdinalIgnoreCase))+" nhóm";
            } else count.Text="Thiếu friends.txt";
            toggle.Enabled=true;
            toggle.Text=enabled ? "Tắt lịch gửi" : "Bật lịch gửi";
            tray.Icon=!enabled ? paused : running ? busy : problem ? error : active;
            tray.Text=Title+" • "+summary+" • 00:05";
        } catch(Exception ex) {
            summary="Không đọc được lịch";
            title.Text=Title+"  •  "+summary;
            next.Text="Kiểm tra Windows Task Scheduler";
            last.Text=ex.Message.Split('\n')[0];
            count.Text=""; toggle.Enabled=false; tray.Icon=error; tray.Text=Title+" • "+summary;
        }
        details=next.Text+"\n"+last.Text+"\n"+count.Text+"\n\nXem nhật ký để biết kết quả từng cuộc trò chuyện.";
        try {
            string data=Process.GetCurrentProcess().Id+"\n"+title.Text+"\n"+details+"\n"+toggle.Text;
            if (!File.Exists(Status) || File.ReadAllText(Status)!=data) File.WriteAllText(Status,data);
        } catch(IOException) { }
    }
    StreakTray() {
        stop.Reset();
        menu.Font=SystemFonts.MessageBoxFont;
        title=Item(Title,ShowStatus);
        title.Font=new Font(menu.Font,FontStyle.Bold);
        next=Item("",null); last=Item("",null); count=Item("",null);
        menu.Items.Add(new ToolStripSeparator());
        toggle=Item("Bật / tắt lịch gửi",Toggle);
        Item("Đăng nhập và quét thử…",delegate {
            var info = new ProcessStartInfo(Path.Combine(Root,@".venv\Scripts\python.exe"),"-X utf8 \""+Path.Combine(Root,"menu.py")+"\"");
            info.WorkingDirectory=Root; info.UseShellExecute=true; Process.Start(info);
        });
        Item("Xem trạng thái",ShowStatus);
        Item("Xem nhật ký",delegate { OpenText("tiktok_streak.log"); });
        Item("Sửa danh sách",delegate { OpenText("friends.txt"); });
        menu.Items.Add(new ToolStripSeparator());
        Item("Gỡ cài đặt…",delegate {
            var info=new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe"),
                "-NoProfile -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File \""+Path.Combine(Root,"uninstall.ps1")+"\"");
            info.WorkingDirectory=Environment.SystemDirectory;
            info.UseShellExecute=false; info.CreateNoWindow=true; Process.Start(info);
        });
        Item("Thoát biểu tượng (giữ nguyên lịch)",delegate { ExitThread(); });
        menu.Opening += delegate { Refresh(); };
        tray.ContextMenuStrip=menu;
        tray.DoubleClick += delegate { ShowStatus(); };
        Refresh();
        tray.Visible=true;
        timer.Interval=1000;
        timer.Tick += delegate {
            if (stop.WaitOne(0)) ExitThread();
            else if (++ticks % 15 == 0) Refresh();
        };
        timer.Start();
    }
    protected override void ExitThreadCore() {
        timer.Stop(); timer.Dispose(); tray.Visible=false; tray.Dispose(); menu.Dispose();
        active.Dispose(); paused.Dispose(); busy.Dispose(); error.Dispose(); stop.Dispose();
        try { File.Delete(Status); } catch(IOException) {}
        base.ExitThreadCore();
    }
    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        if(args.Length==1 && args[0]=="--make-icon") {
            using(var icon=MakeIcon(Color.FromArgb(255,101,37),Color.FromArgb(255,220,94)))
            using(var stream=File.Create(Path.Combine(Root,"streak.ico"))) icon.Save(stream);
            return 0;
        }
        if(args.Length==1 && args[0]=="--quit") {
            EventWaitHandle e;
            if (EventWaitHandle.TryOpenExisting(StopName,out e)) { using(e) e.Set(); }
            return 0;
        }
        bool first;
        using(var mutex=new Mutex(true,@"Local\TikTokStreak.Tray",out first)) {
            if(!first) return 0;
            try { Application.Run(new StreakTray()); }
            finally { mutex.ReleaseMutex(); }
        }
        return 0;
    }
}
