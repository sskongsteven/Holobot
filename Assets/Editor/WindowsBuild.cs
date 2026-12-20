using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

public static class WindowsBuild
{
    const string ScenePath = "Assets/Scenes/MatchTable.unity";
    [MenuItem("Holobot/Build Windows demo")]
    public static void Build()
    {
        PlayerSettings.productName = "Holobot";
        PlayerSettings.companyName = "Holobot";
        PlayerSettings.defaultScreenWidth = 1440;
        PlayerSettings.defaultScreenHeight = 810;
        PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
        PlayerSettings.resizableWindow = true;
        PlayerSettings.SetScriptingBackend(UnityEditor.Build.NamedBuildTarget.Standalone, ScriptingImplementation.Mono2x);
        string path = "Builds/Windows/Holobot.exe";
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        var report = BuildPipeline.BuildPlayer(new [] {ScenePath}, path, BuildTarget.StandaloneWindows64, BuildOptions.None);
        if (report.summary.result != BuildResult.Succeeded) throw new BuildFailedException(report.summary.result.ToString());
        Debug.Log("Windows demo is ready in " + Path.GetFullPath(Path.GetDirectoryName(path)));
    }
}

// Runs for builds from Build Profiles as well as the Holobot menu.
public class CopyMatchRuntime : IPostprocessBuildWithReport
{
    public int callbackOrder { get { return 0; } }
    public void OnPostprocessBuild(BuildReport report)
    {
        if (report.summary.platform != BuildTarget.StandaloneWindows64) return;
        var root = Directory.GetParent(Application.dataPath).FullName;
        var output = Path.GetDirectoryName(Path.GetFullPath(report.summary.outputPath));
        foreach (var folder in new [] {"Simulator/engine","Simulator/examples","Simulator/rl","Simulator/rl_v2","Simulator/data","Tools/Python"})
            CopyTree(Path.Combine(root,folder),Path.Combine(output,folder));
        File.Copy(Path.Combine(root,"Simulator/desktop_bridge.py"),Path.Combine(output,"Simulator/desktop_bridge.py"),true);
    }

    static void CopyTree(string source, string target)
    {
        Directory.CreateDirectory(target);
        foreach (var file in Directory.GetFiles(source)) File.Copy(file,Path.Combine(target,Path.GetFileName(file)),true);
        foreach (var folder in Directory.GetDirectories(source)) {
            var name=Path.GetFileName(folder);
            if (name!="__pycache__") CopyTree(folder, Path.Combine(target,name));
        }
    }
}
