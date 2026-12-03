using System.Diagnostics;
using System.Text.Json;

namespace ChestCounter;

// The GTK window runs on its own event loop. The pipe carries display state only.
public static class NativeOverlay
{
    private static Process? _process;
    private static OverlayView? _view;
    private static string _style = "hud";
    private static int _size = 100;
    private static int _opacity = 100;
    private static bool _visible;
    private static bool _locked;
    private static Action<bool>? _onLockChanged;

    public static string[] Styles => ["hud", "classic"];
    public static string? Error { get; private set; }
    public static bool IsRunning => _process is { HasExited: false };
    public static bool IsVisible => IsRunning && _visible;
    public static bool IsLocked => IsRunning && _locked;

    public static void Start(int? x, int? y, bool locked, Action<int, int> onMoved, Action<bool> onLockChanged)
    {
        Stop();
        Error = null;
        _visible = true;
        _locked = locked;
        _onLockChanged = onLockChanged;
        var start = new ProcessStartInfo("/usr/bin/python3")
        {
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
        };
        start.ArgumentList.Add(Path.Combine(AppContext.BaseDirectory, "linux-overlay.py"));
        start.ArgumentList.Add((x ?? -1).ToString(System.Globalization.CultureInfo.InvariantCulture));
        start.ArgumentList.Add((y ?? -1).ToString(System.Globalization.CultureInfo.InvariantCulture));
        // A local copy of GTK Layer Shell can accompany the Linux build.
        var layerShellLib = Path.Combine(AppContext.BaseDirectory, "wayland", "lib");
        if (Directory.Exists(layerShellLib))
        {
            Prepend("LD_LIBRARY_PATH", layerShellLib);
            Prepend("GI_TYPELIB_PATH", Path.Combine(layerShellLib, "girepository-1.0"));
        }

        void Prepend(string name, string path)
        {
            start.Environment.TryGetValue(name, out var existing);
            start.Environment[name] = string.IsNullOrEmpty(existing) ? path : path + Path.PathSeparator + existing;
        }

        try
        {
            var process = Process.Start(start) ?? throw new InvalidOperationException("Could not start the overlay.");
            _process = process;
            // Send the initial lock and visibility state before GTK maps the window.
            Send();
            var output = process.StandardOutput;
            var reply = output.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(3)).GetAwaiter().GetResult();
            if (reply != "ready")
                throw new InvalidOperationException(reply ?? "The GTK overlay exited before opening.");

            _ = ReadMoves(output, onMoved);
        }
        catch (Exception ex) when (ex is IOException or System.ComponentModel.Win32Exception or InvalidOperationException or TimeoutException)
        {
            Error = "Linux overlay: " + ex.Message;
            Console.Error.WriteLine(Error);
            Stop();
        }
    }

    private static async Task ReadMoves(StreamReader output, Action<int, int> onMoved)
    {
        try
        {
            while (await output.ReadLineAsync() is { } line)
            {
                if (line.Split(' ') is ["moved", var left, var top] &&
                    int.TryParse(left, out var x) && int.TryParse(top, out var y))
                    onMoved(x, y);
            }
        }
        catch (IOException) { }
        catch (ObjectDisposedException) { }
    }

    public static void Stop()
    {
        if (_process is not { } process)
            return;
        _process = null;
        try
        {
            process.StandardInput.Close();
            if (!process.WaitForExit(500))
                process.Kill();
        }
        catch (IOException) { }
        catch (InvalidOperationException) { }
        finally { process.Dispose(); }
    }

    public static void SetStyle(string style) { _style = style; Send(); }

    public static void SetAppearance(int sizePercent, int opacityPercent)
    {
        _size = OverlayAppearance.ClampSize(sizePercent);
        _opacity = OverlayAppearance.ClampOpacity(opacityPercent);
        Send();
    }

    public static void Update(OverlayView view) { _view = view; Send(); }

    public static void Toggle() { _visible = !_visible; Send(); }

    public static void ToggleLock()
    {
        _locked = !_locked;
        Send();
        _onLockChanged?.Invoke(_locked);
    }

    private static void Send()
    {
        if (!IsRunning)
            return;
        try
        {
            _process!.StandardInput.WriteLine(JsonSerializer.Serialize(new
            {
                view = _view, style = _style, size = _size, opacity = _opacity,
                visible = _visible, locked = _locked,
                header = L.T("COFFRES", "CHESTS", "COFRES"),
                lastLabel = L.T("Dernière", "Last", "Última"),
                sessionLabel = L.T("Session", "Session", "Sesión"),
                squadLabel = OverlayModel.SquadLabel,
                chestSvg = ReportWriter.HudChestSvg,
            }));
        }
        catch (IOException)
        {
            Error = "Linux overlay: the GTK window closed. Switch the overlay off and back on to reopen it.";
        }
    }
}
