using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Text;


namespace Holobot
{
    // One interpreter per table. Only requested decisions and the human's view cross the pipe.
    public sealed class MatchPipe : IDisposable
    {
        readonly ConcurrentQueue<string> replies = new ConcurrentQueue<string>();
        readonly ConcurrentQueue<string> errors = new ConcurrentQueue<string>();
        Process child;
        public bool Received(out string line) { return replies.TryDequeue(out line); }
        public bool Fault(out string line) { return errors.TryDequeue(out line); }

        public void Open(string root, string cardFile, bool windows)
        {
            string engine = Path.Combine(root, "Simulator");
            string python = windows ? Path.Combine(root, "Tools", "Python", "python.exe") : "python3";
            var info = new ProcessStartInfo {
                FileName = python, WorkingDirectory = engine,
                Arguments = "-B -u \"" + Path.Combine(engine, "desktop_bridge.py") + "\" \"" + cardFile + "\"",
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            child = new Process { StartInfo = info, EnableRaisingEvents = true };
            child.OutputDataReceived += (s, e) => { if (e.Data != null) replies.Enqueue(e.Data); };
            child.ErrorDataReceived += (s, e) => { if (e.Data != null) errors.Enqueue(e.Data); };
            child.Exited += (s, e) => errors.Enqueue("The match process closed. Restart the match to reconnect.");
            child.Start();
            child.BeginOutputReadLine();
            child.BeginErrorReadLine();
        }

        public void Send(string request) { child.StandardInput.WriteLine(request); child.StandardInput.Flush(); }
        public void Dispose()
        {
            if (child == null) return;
            try {
                if (!child.HasExited) {
                    child.StandardInput.Close();
                    if (!child.WaitForExit(500)) child.Kill();
                }
            } catch (InvalidOperationException) { }
            finally { child.Dispose(); child = null; }
        }
    }
}
