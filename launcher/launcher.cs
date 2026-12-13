// StacyOnmalAI.exe: 같은 폴더의 runtime\pythonw.exe 로 onmal 을 실행하는 작은 실행기(상대 경로, 폴더째 이동 가능)
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class Launcher
{
    [STAThread]
    static int Main(string[] args)
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(dir, "runtime", "pythonw.exe");
        if (!File.Exists(py))
        {
            MessageBox.Show("runtime 폴더를 찾을 수 없습니다.\n\n프로그램 폴더 전체를 함께 복사했는지 확인하세요.\n\n" + py,
                "Stacy Onmal AI", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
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
            MessageBox.Show("실행하지 못했습니다.\n\n" + e.Message, "Stacy Onmal AI", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
        return 0;
    }
}
