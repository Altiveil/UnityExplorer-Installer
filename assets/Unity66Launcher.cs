using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal static class Unity66Launcher
{
    private static void Log(string root, string message)
    {
        try { File.AppendAllText(Path.Combine(root, ".ue-installer", "launch.log"), message + "\n", Encoding.UTF8); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool DefineDosDevice(uint flags, string name, string target);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern uint QueryDosDevice(string name, StringBuilder target, int length);

    [STAThread]
    private static int Main()
    {
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
        string drive = null, target = "\\??\\" + root;
        Mutex gameLock = null;
        bool locked = false;
        try
        {
            string key;
            using (var hash = SHA256.Create()) key = BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(root.ToUpperInvariant()))).Replace("-", "");
            gameLock = new Mutex(false, "Local\\Altiveil.UnityExplorer.Game." + key);
            try { locked = gameLock.WaitOne(0); }
            catch (AbandonedMutexException) { locked = true; }
            if (!locked) throw new InvalidOperationException("This launcher is already running.");
            string name = File.ReadAllText(Path.Combine(root, ".ue-installer", "launch-target.txt"), Encoding.UTF8).Trim();
            if (name != Path.GetFileName(name) || !name.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) ||
                !File.Exists(Path.Combine(root, name)) || Array.Exists(name.ToCharArray(), c => c > 127))
                throw new InvalidOperationException("Invalid launch target. Reinstall the compatibility launcher.");
            // Conservative: never launch another game with the same executable name concurrently.
            if (Process.GetProcessesByName(Path.GetFileNameWithoutExtension(name)).Length != 0)
                throw new InvalidOperationException("The game is already running. Close it before launching again.");
            using (var allocation = new Mutex(false, "Local\\Altiveil.UnityExplorer.DriveAllocation"))
            {
                bool acquired = false;
                try
                {
                    try { acquired = allocation.WaitOne(10000); }
                    catch (AbandonedMutexException) { acquired = true; }
                    if (!acquired) throw new TimeoutException("Drive allocation is busy.");
                    for (char letter = 'Z'; letter >= 'D'; --letter)
                    {
                        string candidate = letter + ":";
                        var buffer = new StringBuilder(32768);
                        if (QueryDosDevice(candidate, buffer, buffer.Capacity) != 0) continue;
                        if (Marshal.GetLastWin32Error() != 2) continue;
                        if (!DefineDosDevice(9, candidate, target)) continue;
                        drive = candidate;
                        break;
                    }
                    if (drive == null) throw new InvalidOperationException("No unused drive letter is available.");
                }
                finally { if (acquired) allocation.ReleaseMutex(); }
            }
            var start = new ProcessStartInfo(Path.Combine(drive + "\\", name));
            start.WorkingDirectory = drive + "\\";
            start.UseShellExecute = false;
            var forwarded = QuoteArguments(Environment.GetCommandLineArgs());
#if !BEPINEX
            start.Arguments = string.IsNullOrEmpty(forwarded)
                ? "--melonloader.hideconsole --melonloader.disablestartscreen"
                : "--melonloader.hideconsole --melonloader.disablestartscreen " + forwarded;
#else
            start.Arguments = forwarded;
#endif
            using (var game = Process.Start(start))
            {
                if (game == null) throw new InvalidOperationException("Failed to start game process.");
                Log(root, DateTimeOffset.Now.ToString("o") + "\nPID=" + game.Id + "\nAlias=" + drive);
                game.WaitForExit();
                return game.ExitCode;
            }
        }
        catch (Exception error)
        {
            try
            {
                if (!string.IsNullOrEmpty(root))
                {
                    var detail = (error.Message ?? "").Replace("\r", " ").Replace("\n", " ");
                    Log(root, DateTimeOffset.Now.ToString("o") + " Launcher failed: " + error.GetType().FullName + ": " + detail);
                }
            }
            catch { }
            MessageBox.Show(error.Message, "Altiveil UnityExplorer Launcher", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        finally
        {
            // EXACT_MATCH_ON_REMOVE: never remove a mapping with another owner's target.
            if (drive != null && !DefineDosDevice(15, drive, target))
                Log(root, "Alias cleanup failed: " + new Win32Exception(Marshal.GetLastWin32Error()).Message);
            if (locked) gameLock.ReleaseMutex();
            if (gameLock != null) gameLock.Dispose();
        }
    }

    private static string QuoteArguments(string[] args)
    {
        if (args == null || args.Length <= 1) return "";
        var sb = new StringBuilder();
        for (int i = 1; i < args.Length; i++)
        {
            if (i > 1) sb.Append(' ');
            sb.Append(QuoteArgument(args[i]));
        }
        return sb.ToString();
    }

    private static string QuoteArgument(string arg)
    {
        if (arg.Length != 0 && arg.IndexOfAny(new[] { ' ', '\t', '\r', '\n', '\v', '"' }) == -1) return arg;
        var sb = new StringBuilder();
        sb.Append('"');
        int backslashes = 0;
        foreach (char c in arg)
        {
            if (c == '\\') { backslashes++; }
            else if (c == '"') { sb.Append('\\', backslashes * 2 + 1).Append('"'); backslashes = 0; }
            else { if (backslashes > 0) { sb.Append('\\', backslashes); backslashes = 0; } sb.Append(c); }
        }
        if (backslashes > 0) sb.Append('\\', backslashes * 2);
        sb.Append('"');
        return sb.ToString();
    }
}
