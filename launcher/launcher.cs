// HoDol_Onmal_AI_v<버전>.exe: 같은 폴더의 runtime\pythonw.exe 로 onmal 을 실행하는 작은 실행기(상대 경로, 폴더째 이동 가능)
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class Launcher
{
    // 업데이트가 새 버전이 켜진 것을 확인하기 전에 꺼졌으면 _update\backup.txt 에 보관 위치가 남아 있다 → 이전 버전으로 되돌림.
    // _update\lock 을 업데이트 실행기가 잡고 있으면 진행 중이므로 건드리지 않는다.
    static void Recover(string dir)
    {
        string upd = Path.Combine(dir, "_update"), note = Path.Combine(upd, "backup.txt"), cur = Path.Combine(dir, "onmal");
        for (int i = 0; i < 60 && File.Exists(note); i++)
        {
            try
            {
                using (new FileStream(Path.Combine(upd, "lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None))
                {
                    if (!File.Exists(note)) return;
                    string old = Path.Combine(dir, File.ReadAllText(note).Trim());
                    if (Directory.Exists(old) && !(Directory.Exists(cur) && File.Exists(Path.Combine(upd, "started.txt"))))
                    {
                        if (Directory.Exists(cur)) Directory.Move(cur, old + "_중단본_" + DateTime.Now.ToString("HHmmss"));
                        Directory.Move(old, cur);
                    }
                    File.Delete(note);
                    return;
                }
            }
            catch (Exception) { if (Directory.Exists(cur)) return; }
            System.Threading.Thread.Sleep(500);          // 바꾸는 중이거나 백신이 잡고 있음
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(dir, "runtime", "pythonw.exe");
        if (!File.Exists(py))
        {
            MessageBox.Show("runtime 폴더를 찾을 수 없습니다.\n\n프로그램 폴더 전체를 함께 복사했는지 확인하세요.\n\n" + py,
                "HoDol Onmal AI", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        Recover(dir);
        var psi = new ProcessStartInfo(py, "-m onmal")
        {
            WorkingDirectory = dir,
            UseShellExecute = false,
            CreateNoWindow = true
        };
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        psi.EnvironmentVariables["PYTHONHOME"] = "";          // 외부 파이썬 환경 영향 차단
        psi.EnvironmentVariables["PYTHONPATH"] = "";
        try { Process.Start(psi); }
        catch (Exception e)
        {
            MessageBox.Show("실행하지 못했습니다.\n\n" + e.Message, "HoDol Onmal AI", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
        return 0;
    }
}
