# -*- coding: utf-8 -*-
"""一键修复并隔离自检 WhoLocks 的两个问题：

29【高】未勾选“包含子文件夹”（TopOnly）时，第二层全局句柄扫描只用 IsUnderRoot 前缀匹配，
        仍把深层文件（如 D:\\A\\B\\test.txt）的占用者列进顶层结果。
49【一般】句柄扫描循环看到 _cancel 直接返回 true，未把 result.Cancelled 置为 true，
        空结果时界面状态栏/结果标题/空状态面板都显示成“没有检测到占用进程”。

用法：python 一键修复.py
幂等：已修复的文件跳过修改直接自检。
自检方式：调用 Windows 自带 csc.exe 在临时目录编译测试程序（绝不覆盖 dist/WhoLocks.exe），
用真实文件锁子进程、真实句柄扫描取消流程和 MainForm.FinishScan 验证断言，结束后自动清理。
"""

import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "src")

WL_REPL = [
    (
        '''            // ---------- 3. 全局句柄表检测 ----------
            if (!result.Cancelled)
            {
                _progress(58, "第二层检测：正在扫描系统句柄表……");
                try
                {
                    result.HandleOk = HandleScan(opt, map, result.Log);
                }
                catch (Exception ex)
                {
                    result.Log.Add("句柄表扫描失败：" + ex.Message);
                    result.HandleOk = false;
                }
                if (!result.HandleOk)
                    result.Log.Add("句柄表扫描未完成（常见原因：未以管理员身份运行、系统限制）。");
            }''',
        '''            if (_cancel) result.Cancelled = true;

            // ---------- 3. 全局句柄表检测 ----------
            if (!result.Cancelled)
            {
                _progress(58, "第二层检测：正在扫描系统句柄表……");
                try
                {
                    result.HandleOk = HandleScan(opt, map, result.Log);
                }
                catch (Exception ex)
                {
                    result.Log.Add("句柄表扫描失败：" + ex.Message);
                    result.HandleOk = false;
                }
                if (!result.HandleOk)
                    result.Log.Add("句柄表扫描未完成（常见原因：未以管理员身份运行、系统限制）。");
            }

            // 句柄循环中途遇到取消会直接返回，必须把取消状态同步到结果里
            if (_cancel) result.Cancelled = true;''',
    ),
    (
        '''            _progress(100, "完成");
            return result;''',
        '''            _progress(100, result.Cancelled ? "已取消" : "完成");
            return result;''',
    ),
    (
        '''                        else if (!IsUnderRoot(dos, rootNorm)) continue;''',
        '''                        else if (opt.TopOnly)
                        {
                            // 只查顶层：句柄路径也必须是根目录本身或其直接子项，不能是深层文件
                            if (!IsTopLevelUnderRoot(dos, rootNorm)) continue;
                        }
                        else if (!IsUnderRoot(dos, rootNorm)) continue;''',
    ),
    (
        '''        private static LockProc GetOrAdd(Dictionary<int, LockProc> map, int pid)''',
        '''        private static bool IsTopLevelUnderRoot(string dosPath, string rootNorm)
        {
            if (!IsUnderRoot(dosPath, rootNorm)) return false;
            if (string.Equals(dosPath, rootNorm, StringComparison.OrdinalIgnoreCase)) return true;
            string prefix = rootNorm.EndsWith("\\\\", StringComparison.Ordinal) ? rootNorm : rootNorm + "\\\\";
            string rel = dosPath.Substring(prefix.Length);
            return rel.IndexOf('\\\\') < 0 && rel.IndexOf('/') < 0;
        }

        private static LockProc GetOrAdd(Dictionary<int, LockProc> map, int pid)''',
    ),
]

UI_REPL = [
    (
        '''            if (found)
            {
                _lblResultHead.Text = "找到 " + res.Procs.Count + " 个占用进程";
                _lblResultSub.Text = (res.RootIsFile ? "检查单个文件" : "扫描 " + res.FileCount + " 项") +
                                     " · 用时 " + sec.ToString("0.0") + " 秒 · " +
                                     (res.Elevated ? "管理员权限" : "普通权限");
                _lblStatus.Text = "找到 " + res.Procs.Count + " 个占用进程";
                _lblStatus.ForeColor = Theme.Blue;
            }
            else
            {
                _lblResultHead.Text = "没有检测到占用进程";
                _lblResultSub.Text = (res.RootIsFile ? "检查单个文件" : "扫描 " + res.FileCount + " 项") +
                                     " · 用时 " + sec.ToString("0.0") + " 秒 · " +
                                     (res.Elevated ? "管理员权限" : "普通权限");
                _lblStatus.Text = res.Cancelled ? "已取消" : "没有检测到占用进程";
                _lblStatus.ForeColor = Theme.TextGray;
            }''',
        '''            if (res.Cancelled)
            {
                // 扫描中途被取消：结果不完整，不能给出“没有占用”结论
                _lblResultHead.Text = found ? ("扫描已取消（已找到 " + res.Procs.Count + " 个占用进程）") : "扫描已取消";
                _lblResultSub.Text = "扫描未完成，结果可能不完整 · 用时 " + sec.ToString("0.0") + " 秒";
                _lblStatus.Text = "已取消（扫描未完成）";
                _lblStatus.ForeColor = Theme.TextGray;
                _lblEmpty.Text = "扫描已取消";
                _lblEmpty.ForeColor = Theme.TextGray;
                _lblEmptySub.Text = "扫描尚未完成，不能据此判断没有程序占用。可重新扫描或点「重新检测」。";
            }
            else if (found)
            {
                _lblResultHead.Text = "找到 " + res.Procs.Count + " 个占用进程";
                _lblResultSub.Text = (res.RootIsFile ? "检查单个文件" : "扫描 " + res.FileCount + " 项") +
                                     " · 用时 " + sec.ToString("0.0") + " 秒 · " +
                                     (res.Elevated ? "管理员权限" : "普通权限");
                _lblStatus.Text = "找到 " + res.Procs.Count + " 个占用进程";
                _lblStatus.ForeColor = Theme.Blue;
            }
            else
            {
                _lblResultHead.Text = "没有检测到占用进程";
                _lblResultSub.Text = (res.RootIsFile ? "检查单个文件" : "扫描 " + res.FileCount + " 项") +
                                     " · 用时 " + sec.ToString("0.0") + " 秒 · " +
                                     (res.Elevated ? "管理员权限" : "普通权限");
                _lblStatus.Text = "没有检测到占用进程";
                _lblStatus.ForeColor = Theme.TextGray;
                _lblEmpty.Text = "没有检测到占用进程";
                _lblEmpty.ForeColor = Theme.Ok;
                _lblEmptySub.Text = "可能已经自己释放了，可以再试一次复制操作确认。\\n" +
                                    "也可能是内核驱动级占用（杀软驱动等），这类无法精确定位。";
            }''',
    ),
]


def _patch(path, repls, markers):
    raw = open(path, "rb").read()
    crlf = b"\r\n" in raw
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8").replace("\r\n", "\n")
    for old, new in repls:
        if new in text:
            continue
        if text.count(old) != 1:
            raise RuntimeError("%s 片段匹配数不是 1（实际 %d），未修改：\n%s"
                               % (os.path.basename(path), text.count(old), old[:90]))
        text = text.replace(old, new)
    if not all(m in text for m in markers):
        raise RuntimeError("%s 修补后缺少预期标记" % path)
    out = text.replace("\n", "\r\n") if crlf else text
    data = (b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8")
    if data != raw:
        with open(path, "wb") as f:
            f.write(data)
        print("[已修补] %s" % os.path.basename(path))
    else:
        print("[跳过] %s 已包含修复" % os.path.basename(path))


def apply_patches():
    _patch(os.path.join(SRC, "WhoLocks.cs"), WL_REPL, ["IsTopLevelUnderRoot(dos, rootNorm)", "if (_cancel) result.Cancelled = true;"])
    _patch(os.path.join(SRC, "MainForm.cs"), UI_REPL, ["扫描未完成，结果可能不完整"])


def _find_csc():
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for rel in (r"Microsoft.NET\Framework64\v4.0.30319\csc.exe",
                r"Microsoft.NET\Framework\v4.0.30319\csc.exe"):
        p = os.path.join(windir, rel)
        if os.path.isfile(p):
            return p
    raise RuntimeError("找不到系统自带 csc.exe，无法编译自检")


HARNESS_CS = r"""using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Diagnostics;
using System.Windows.Forms;

namespace WhoLocksTest
{
    class Harness
    {
        static string LabelText(object ctrl)
        {
            return (string)ctrl.GetType().GetProperty("Text").GetValue(ctrl, null);
        }

        static Process StartLocker(string file)
        {
            var p = new Process { StartInfo = new ProcessStartInfo(Process.GetCurrentProcess().MainModule.FileName, "child \"" + file + "\"") { UseShellExecute = false, RedirectStandardOutput = true } };
            p.Start(); p.StandardOutput.ReadLine();
            return p;
        }

        [STAThread]
        static int Main(string[] args)
        {
            try
            {
                if (args.Length >= 2 && args[0] == "child")
                {
                    using (var fs = new FileStream(args[1], FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None))
                    {
                        Console.WriteLine("LOCKED"); Console.Out.Flush();
                        Thread.Sleep(60000);
                    }
                    return 0;
                }

                // 29 单元规则：TopOnly 只匹配根目录及直接子项
                var mTop = typeof(WhoLocks.ScanEngine).GetMethod("IsTopLevelUnderRoot", BindingFlags.Static | BindingFlags.NonPublic);
                Func<string, string, bool> topOk = (p, r) => (bool)mTop.Invoke(null, new object[] { p, r });
                if (!topOk(@"D:\A\top.txt", @"D:\A") || !topOk(@"D:\A", @"D:\A")) throw new Exception("top-level file should match");
                if (topOk(@"D:\A\B\test.txt", @"D:\A")) throw new Exception("deep file should not match TopOnly");
                if (topOk(@"D:\AB\test.txt", @"D:\A")) throw new Exception("sibling prefix should not match");
                if (topOk(@"D:\B\test.txt", @"D:\")) throw new Exception("drive root deep file should not match");
                if (!topOk(@"D:\top.txt", @"D:\")) throw new Exception("drive root top file should match");
                Console.WriteLine("[自检通过] 29 IsTopLevelUnderRoot 路径层数规则正确");

                string root = Path.Combine(Path.GetTempPath(), "wholocks_fix_test_" + Guid.NewGuid().ToString("N"));
                string aDir = Path.Combine(root, "A");
                string bDir = Path.Combine(aDir, "B");
                Directory.CreateDirectory(bDir);
                string deepFile = Path.Combine(bDir, "test.txt");
                string topFile = Path.Combine(aDir, "top.txt");
                File.WriteAllText(deepFile, "deep");
                File.WriteAllText(topFile, "top");

                var locker = StartLocker(deepFile);
                try
                {
                    var optTop = new WhoLocks.ScanOptions { Root = aDir, RootIsFile = false, TopOnly = true, IncludeSections = false };
                    var resTop = new WhoLocks.ScanEngine(null).Scan(optTop);
                    var optRec = new WhoLocks.ScanOptions { Root = aDir, RootIsFile = false, TopOnly = false, IncludeSections = false };
                    var resRec = new WhoLocks.ScanEngine(null).Scan(optRec);
                    if (resTop.Procs.Any(p => p.Pid == locker.Id)) throw new Exception("29 TopOnly still listed deep file locker");
                    if (!resRec.Procs.Any(p => p.Pid == locker.Id)) throw new Exception("control TopOnly=false failed to find deep file locker (handle scan broken?)");
                    Console.WriteLine("[自检通过] 29 真实句柄扫描：顶层模式忽略深层占用，递归模式仍能检测到同一深层占用");
                }
                finally { try { locker.Kill(); } catch { } try { locker.WaitForExit(5000); } catch { } }

                var lockerTop = StartLocker(topFile);
                try
                {
                    var resTopOnly = new WhoLocks.ScanEngine(null).Scan(new WhoLocks.ScanOptions { Root = aDir, RootIsFile = false, TopOnly = true, IncludeSections = false });
                    if (!resTopOnly.Procs.Any(p => p.Pid == lockerTop.Id)) throw new Exception("TopOnly should still find locker of top-level file");
                    Console.WriteLine("[自检通过] 29 TopOnly 对顶层文件自身的占用仍能正常检出");
                }
                finally { try { lockerTop.Kill(); } catch { } try { lockerTop.WaitForExit(5000); } catch { } }

                // 49：在第二层句柄扫描刚启动时取消
                WhoLocks.ScanEngine eng2 = null;
                eng2 = new WhoLocks.ScanEngine((pct, msg) => {
                    if (msg != null && msg.Contains("正在扫描系统句柄表")) eng2.Cancel();
                });
                var opt = new WhoLocks.ScanOptions { Root = aDir, RootIsFile = false, TopOnly = true, IncludeSections = false };
                var res2 = eng2.Scan(opt);
                if (!res2.Cancelled) throw new Exception("49 result.Cancelled is still false after handle-scan cancel");

                var form = new WhoLocks.MainForm(new string[0]);
                try
                {
                    var mi = typeof(WhoLocks.MainForm).GetMethod("FinishScan", BindingFlags.Instance | BindingFlags.NonPublic);
                    var fHead = typeof(WhoLocks.MainForm).GetField("_lblResultHead", BindingFlags.Instance | BindingFlags.NonPublic);
                    var fSt = typeof(WhoLocks.MainForm).GetField("_lblStatus", BindingFlags.Instance | BindingFlags.NonPublic);
                    var fEmpty = typeof(WhoLocks.MainForm).GetField("_lblEmpty", BindingFlags.Instance | BindingFlags.NonPublic);
                    mi.Invoke(form, new object[] { res2, null });
                    string head = LabelText(fHead.GetValue(form));
                    string st = LabelText(fSt.GetValue(form));
                    string empty = LabelText(fEmpty.GetValue(form));
                    if (head.Contains("没有检测到占用进程") || st.Contains("没有检测到占用进程") || empty.Contains("没有检测到占用进程"))
                        throw new Exception("49 cancelled UI still says no-lock-found: " + head + "/" + st + "/" + empty);
                    if (!head.Contains("取消") || !st.Contains("取消")) throw new Exception("49 cancelled UI missing cancel label");

                    // 对照：正常未取消且无占用时仍显示无占用，且状态能恢复
                    var okRes = new WhoLocks.ScanResult { Cancelled = false };
                    mi.Invoke(form, new object[] { okRes, null });
                    if (LabelText(fHead.GetValue(form)) != "没有检测到占用进程" || LabelText(fEmpty.GetValue(form)) != "没有检测到占用进程")
                        throw new Exception("normal empty scan label regressed");
                }
                finally { form.Dispose(); }
                Console.WriteLine("[自检通过] 49 句柄扫描取消后 result.Cancelled=true，标题/状态栏/空状态均显示已取消且可恢复正常对照");
                try { Directory.Delete(root, true); } catch { }
                Console.WriteLine("SELFTEST_OK");
                return 0;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("SELFTEST_FAIL: " + ex);
                return 2;
            }
        }
    }
}
"""


def selftest():
    csc = _find_csc()
    with tempfile.TemporaryDirectory(prefix="wholocks_selftest_") as td:
        hp = os.path.join(td, "Harness.cs")
        with open(hp, "wb") as f:
            f.write(b"\xef\xbb\xbf" + HARNESS_CS.encode("utf-8"))
        exe = os.path.join(td, "wl_selftest.exe")
        cmd = [csc, "/nologo", "/target:exe", "/platform:anycpu", "/codepage:65001",
               "/main:WhoLocksTest.Harness", "/out:" + exe,
               "/reference:System.dll", "/reference:System.Core.dll", "/reference:System.Drawing.dll",
               "/reference:System.Windows.Forms.dll",
               os.path.join(SRC, "WhoLocks.cs"), os.path.join(SRC, "MainForm.cs"),
               os.path.join(SRC, "DragDropSupport.cs"), os.path.join(SRC, "AssemblyInfo.cs"), hp]
        r = subprocess.run(cmd, capture_output=True, timeout=180)
        out = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
        if r.returncode != 0:
            raise RuntimeError("C# 自检编译失败：\n" + out)
        r2 = subprocess.run([exe], capture_output=True, timeout=150)
        stdout = r2.stdout.decode("utf-8", "replace")
        stderr = r2.stderr.decode("utf-8", "replace")
        if r2.returncode != 0 or "SELFTEST_OK" not in stdout:
            raise RuntimeError("C# 自检执行失败：\n%s\n%s" % (stdout, stderr))
        for line in stdout.splitlines():
            if line.startswith("[自检通过]"):
                print(line)


def main():
    apply_patches()
    selftest()
    print("\n全部修复与隔离自检已完成（测试产物均在临时目录并已清理，dist/WhoLocks.exe 未改动）。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print("\n修复或自检失败: %s" % e)
        sys.exit(1)
