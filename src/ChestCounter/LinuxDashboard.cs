using System.Diagnostics;
using System.Text.Json;

namespace ChestCounter;

internal sealed class LinuxDashboard : IDisposable
{
    private readonly Process _process;

    private LinuxDashboard(Process process) => _process = process;

    public static LinuxDashboard? Start(string url, string title, string closeQuestion, Action onExit)
    {
        var start = new ProcessStartInfo("/usr/bin/python3")
        {
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
        };
        start.ArgumentList.Add(Path.Combine(AppContext.BaseDirectory, "linux-dashboard.py"));

        LinuxDashboard? dashboard = null;
        try
        {
            var process = Process.Start(start) ?? throw new InvalidOperationException("Could not start the dashboard.");
            dashboard = new LinuxDashboard(process);
            process.StandardInput.WriteLine(JsonSerializer.Serialize(new { url, title, closeQuestion }));
            var reply = process.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(5)).GetAwaiter().GetResult();
            if (reply != "ready")
                throw new InvalidOperationException(reply ?? "The dashboard exited before opening.");

            process.Exited += (_, _) => onExit();
            process.EnableRaisingEvents = true;
            return dashboard;
        }
        catch (Exception ex) when (ex is IOException or System.ComponentModel.Win32Exception or InvalidOperationException or TimeoutException)
        {
            dashboard?.Dispose();
            Console.Error.WriteLine(ex.Message);
            return null;
        }
    }

    public void Dispose()
    {
        try
        {
            _process.StandardInput.Close();
            if (!_process.WaitForExit(1000))
                _process.Kill();
        }
        catch (IOException) { }
        catch (InvalidOperationException) { }
        finally { _process.Dispose(); }
    }
}
