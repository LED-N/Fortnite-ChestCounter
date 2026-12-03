namespace ChestCounter;

internal static class ReplayFolders
{
    public static string DefaultDemos()
    {
        const string game = "FortniteGame";
        if (!OperatingSystem.IsLinux())
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), game, "Saved", "Demos");
        }

        var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        var dataHome = Path.Combine(home, ".local", "share");
        var epicDemos = EpicDemos(dataHome);
        if (Directory.Exists(epicDemos))
            return epicDemos;

        var xdgDataHome = Environment.GetEnvironmentVariable("XDG_DATA_HOME");
        if (!string.IsNullOrEmpty(xdgDataHome) && Path.IsPathFullyQualified(xdgDataHome))
        {
            var xdgDemos = EpicDemos(xdgDataHome);
            if (Directory.Exists(xdgDemos))
                return xdgDemos;
        }

        var steamCompat = Environment.GetEnvironmentVariable("STEAM_COMPAT_DATA_PATH");
        var prefixes = new[]
        {
            Environment.GetEnvironmentVariable("WINEPREFIX"),
            string.IsNullOrWhiteSpace(steamCompat) ? null : Path.Combine(steamCompat, "pfx"),
            Path.Combine(home, ".wine"),
        };

        foreach (var prefix in prefixes)
        {
            if (string.IsNullOrWhiteSpace(prefix))
                continue;

            var users = Path.Combine(prefix, "drive_c", "users");
            if (!Directory.Exists(users))
                continue;

            try
            {
                var folders = Directory.EnumerateDirectories(users)
                    .Select(user => Path.Combine(user, "AppData", "Local", game, "Saved", "Demos"))
                    .Where(Directory.Exists)
                    .Take(2)
                    .ToArray();
                if (folders.Length == 1)
                    return folders[0];
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        return epicDemos;
    }

    public static bool IsMissingLegacyDefault(string path) =>
        OperatingSystem.IsLinux() &&
        path == Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".wine",
            "drive_c", "users", Environment.UserName, "AppData", "Local", "FortniteGame", "Saved", "Demos") &&
        !Directory.Exists(path);

    private static string EpicDemos(string dataHome) =>
        Path.Combine(dataHome, "com.epicgames.eglv2", "compat", "compatdata", "Fortnite", "pfx",
            "drive_c", "users", "steamuser", "AppData", "Local", "FortniteGame", "Saved", "Demos");
}
