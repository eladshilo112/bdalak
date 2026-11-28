using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;

// One sampler, called serially from a worker thread while the panel is visible.
sealed class HostMonitor
{
    [StructLayout(LayoutKind.Sequential)]
    sealed class MemoryStatus {
        public uint length=(uint)Marshal.SizeOf(typeof(MemoryStatus)), load;
        public ulong total, available, totalPage, availablePage, totalVirtual, availableVirtual, extended;
    }
    [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx([In,Out] MemoryStatus status);
    [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out long idle,out long kernel,out long user);
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct ProcessEntry {
        public uint size,usage,id;
        public UIntPtr heap;
        public uint module,threads,parent;
        public int priority;
        public uint flags;
        [MarshalAs(UnmanagedType.ByValTStr,SizeConst=260)] public string name;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct ProcessMemory {
        public uint size,faults;
        public UIntPtr peakWorking,working,pagedPeak,paged,nonPagedPeak,nonPaged,pagefile,pagefilePeak;
    }
    [DllImport("kernel32.dll")] static extern IntPtr CreateToolhelp32Snapshot(uint flags,uint pid);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern bool Process32First(IntPtr snapshot,ref ProcessEntry entry);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern bool Process32Next(IntPtr snapshot,ref ProcessEntry entry);
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access,bool inherit,uint pid);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll")] static extern bool GetProcessTimes(IntPtr handle,out long born,out long ended,out long kernel,out long user);
    [DllImport("kernel32.dll")] static extern bool K32GetProcessMemoryInfo(IntPtr handle,ref ProcessMemory memory,uint size);
    sealed class CpuReading { public long born,ticks; }
    sealed class Row { public string name; public long bytes; public double? cpu; public int count; }
    Dictionary<int,CpuReading> previous=new Dictionary<int,CpuReading>();
    long previousTotal, previousIdle;
    public object Sample() {
        var mem=new MemoryStatus();
        if(!GlobalMemoryStatusEx(mem))throw new InvalidOperationException("קריאת הזיכרון נכשלה");
        long idle,kernel,user;
        if(!GetSystemTimes(out idle,out kernel,out user))throw new InvalidOperationException("קריאת המעבד נכשלה");
        long total=kernel+user, delta=previousTotal==0?0:total-previousTotal;
        double? cpu=delta>0?(double?)Math.Max(0,Math.Min(100,100.0*(delta-(idle-previousIdle))/delta)):null;
        var current=new Dictionary<int,CpuReading>();
        var groups=new Dictionary<string,Row>(StringComparer.OrdinalIgnoreCase);
        var snapshot=CreateToolhelp32Snapshot(2,0);
        if(snapshot==new IntPtr(-1))throw new InvalidOperationException("קריאת התהליכים נכשלה");
        try {
            var entry=new ProcessEntry{size=(uint)Marshal.SizeOf(typeof(ProcessEntry))};
            var memory=new ProcessMemory{size=(uint)Marshal.SizeOf(typeof(ProcessMemory))};
            if(Process32First(snapshot,ref entry))do{
                var handle=OpenProcess(0x1000,false,entry.id); // PROCESS_QUERY_LIMITED_INFORMATION
                if(handle==IntPtr.Zero)continue;
                try{
                    if(!K32GetProcessMemoryInfo(handle,ref memory,memory.size))continue;
                    string name=System.IO.Path.GetFileNameWithoutExtension(entry.name);
                    Row row;
                    if(!groups.TryGetValue(name,out row))groups[name]=row=new Row{name=name};
                    row.bytes+=(long)memory.working.ToUInt64();row.count++;
                    long born,ended,processKernel,processUser;
                    if(!GetProcessTimes(handle,out born,out ended,out processKernel,out processUser))continue;
                    int id=(int)entry.id;
                    var reading=new CpuReading{born=born,ticks=processKernel+processUser};
                    current[id]=reading;
                    CpuReading old;
                    if(delta>0 && previous.TryGetValue(id,out old) && old.born==reading.born && reading.ticks>=old.ticks)
                        row.cpu=(row.cpu??0)+100.0*(reading.ticks-old.ticks)/delta;
                }finally{CloseHandle(handle);}
            }while(Process32Next(snapshot,ref entry));
        }finally{CloseHandle(snapshot);}
        previous=current;previousTotal=total;previousIdle=idle;
        Func<Row,object> pack=r=>new{name=r.name,bytes=r.bytes,cpu=r.cpu,count=r.count};
        return new{time=DateTime.Now.ToString("HH:mm:ss"),cpu=cpu,total=mem.total,available=mem.available,
            byMemory=groups.Values.OrderByDescending(r=>r.bytes).Take(5).Select(pack).ToArray(),
            byCpu=groups.Values.Where(r=>r.cpu.HasValue).OrderByDescending(r=>r.cpu).ThenByDescending(r=>r.bytes).Take(5).Select(pack).ToArray()};
    }
}
