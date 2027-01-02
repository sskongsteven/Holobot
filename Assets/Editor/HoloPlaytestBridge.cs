using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Holobot;
using TMPro;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Holobot.EditorTools
{
    /// <summary>
    /// Lightweight Editor-only bridge (excluded from player builds) that lets an assistant
    /// inspect live Unity Play-mode UI, simulate real UI hover/click events, read Console logs,
    /// and capture Game View PNG screenshots via Temp/HoloPlaytest/.
    /// </summary>
    [InitializeOnLoad]
    public static class HoloPlaytestBridge
    {
        [Serializable]
        class CommandPayload
        {
            public string id = "";
            public string action = "";
            public string target = "";
            public string button = "";
            public int index = -1;
            public float delaySeconds = 0f;
        }

        [Serializable]
        class HeartbeatPayload
        {
            public string utc;
            public bool isPlaying;
            public bool isPaused;
            public bool isCompiling;
            public string scene;
            public int screenWidth;
            public int screenHeight;
            public int errorCount;
            public int warningCount;
        }

        [Serializable]
        class LogEntry
        {
            public string utc;
            public string type;
            public string message;
            public string stack;
        }

        [Serializable]
        class ButtonSnapshot
        {
            public int index;
            public string name;
            public string path;
            public string label;
            public string kind;
            public bool interactable;
            public float x, y, w, h;
        }

        [Serializable]
        class HandSnapshot
        {
            public int index;
            public int handIndex;
            public string handKey;
            public string cardId;
            public bool canSelect;
            public bool canDrag;
            public bool keepElevated;
            public bool auraOn;
        }

        [Serializable]
        class SlotSnapshot
        {
            public string slotKey;
            public string zoneLabel;
            public bool isOshi;
            public bool occupied;
            public bool auraOn;
            public string hp;
            public string damagePreview;
            public string badges;
        }

        [Serializable]
        class PileSnapshot
        {
            public string pileKey;
            public string title;
            public bool ownSide;
            public string count;
            public bool auraOn;
        }

        [Serializable]
        class TextSnapshot
        {
            public string path;
            public string text;
        }

        [Serializable]
        class ResultPayload
        {
            public string id;
            public string action;
            public bool ok;
            public string message;
            public string screenshotPath;
            public bool isPlaying;
            public int screenWidth;
            public int screenHeight;
            public List<ButtonSnapshot> buttons = new List<ButtonSnapshot>();
            public List<HandSnapshot> hand = new List<HandSnapshot>();
            public List<SlotSnapshot> slots = new List<SlotSnapshot>();
            public List<PileSnapshot> piles = new List<PileSnapshot>();
            public List<TextSnapshot> texts = new List<TextSnapshot>();
            public List<LogEntry> logs = new List<LogEntry>();
        }

        static readonly string BridgeDir;
        static readonly string ShotsDir;
        static readonly string CmdPath;
        static readonly string ResPath;
        static readonly string HeartbeatPath;

        static readonly List<LogEntry> RecentLogs = new List<LogEntry>();
        static double lastHeartbeatTime;
        static double lastPollTime;
        static GameObject lastHoveredObject;

        // Deferred screenshot state (waits for ScreenCapture to flush PNG at end of frame)
        static bool pendingScreenshot;
        static string pendingShotId;
        static string pendingShotFile;
        static DateTime pendingShotStartUtc;
        static double pendingShotDeadline;

        // Deferred action timer (e.g., wait 0.35s for hover animation before screenshot)
        static CommandPayload delayedCmd;
        static double delayedCmdRunAt;

        static HoloPlaytestBridge()
        {
            string projectRoot = Directory.GetParent(Application.dataPath).FullName;
            BridgeDir = Path.Combine(projectRoot, "Temp", "HoloPlaytest");
            ShotsDir = Path.Combine(BridgeDir, "shots");
            CmdPath = Path.Combine(BridgeDir, "cmd.json");
            ResPath = Path.Combine(BridgeDir, "res.json");
            HeartbeatPath = Path.Combine(BridgeDir, "heartbeat.json");

            try
            {
                Directory.CreateDirectory(BridgeDir);
                Directory.CreateDirectory(ShotsDir);
            }
            catch { }

            EditorApplication.update -= OnEditorUpdate;
            EditorApplication.update += OnEditorUpdate;
            EditorApplication.playModeStateChanged -= OnPlayModeChanged;
            EditorApplication.playModeStateChanged += OnPlayModeChanged;
            Application.logMessageReceived -= OnLogMessage;
            Application.logMessageReceived += OnLogMessage;

            WriteHeartbeat();
        }

        [MenuItem("Holobot/Playtest Bridge/Status")]
        static void MenuStatus()
        {
            Debug.Log("[HoloPlaytestBridge] Active. Listening at: " + BridgeDir);
        }

        static void OnPlayModeChanged(PlayModeStateChange change)
        {
            if (change == PlayModeStateChange.EnteredPlayMode)
            {
                Application.runInBackground = true;
            }
            WriteHeartbeat();
        }

        static void OnLogMessage(string condition, string stackTrace, LogType type)
        {
            if (condition != null && condition.StartsWith("[HoloPlaytestBridge]"))
                return;

            RecentLogs.Add(new LogEntry
            {
                utc = DateTime.UtcNow.ToString("HH:mm:ss.fff"),
                type = type.ToString(),
                message = condition ?? "",
                stack = (type == LogType.Error || type == LogType.Exception) && !string.IsNullOrEmpty(stackTrace)
                    ? stackTrace.Substring(0, Math.Min(400, stackTrace.Length))
                    : ""
            });
            if (RecentLogs.Count > 120)
                RecentLogs.RemoveRange(0, RecentLogs.Count - 120);
        }

        static void OnEditorUpdate()
        {
            double now = EditorApplication.timeSinceStartup;

            if (now - lastHeartbeatTime >= 1.0)
            {
                lastHeartbeatTime = now;
                WriteHeartbeat();
            }

            // Finish pending screenshot once file is written
            if (pendingScreenshot)
            {
                RepaintGameView();
                bool ready = false;
                try
                {
                    if (File.Exists(pendingShotFile))
                    {
                        var fi = new FileInfo(pendingShotFile);
                        if (fi.Length > 1024 && fi.LastWriteTimeUtc >= pendingShotStartUtc.AddSeconds(-1))
                            ready = true;
                    }
                }
                catch { }

                if (ready)
                {
                    pendingScreenshot = false;
                    var res = BaseResult(pendingShotId, "screenshot", true, "Captured Game View screenshot.");
                    res.screenshotPath = pendingShotFile;
                    WriteResult(res);
                }
                else if (now >= pendingShotDeadline)
                {
                    pendingScreenshot = false;
                    var res = BaseResult(pendingShotId, "screenshot", false,
                        "Timed out waiting for ScreenCapture PNG. Ensure the Unity Game View tab is open and visible.");
                    res.screenshotPath = pendingShotFile;
                    WriteResult(res);
                }
                return;
            }

            if (delayedCmd != null)
            {
                if (now < delayedCmdRunAt)
                {
                    if (EditorApplication.isPlaying) RepaintGameView();
                    return;
                }
                var run = delayedCmd;
                delayedCmd = null;
                ExecuteCommand(run);
                return;
            }

            if (now - lastPollTime < 0.08) return;
            lastPollTime = now;

            if (!File.Exists(CmdPath)) return;

            string raw = null;
            try
            {
                raw = File.ReadAllText(CmdPath, Encoding.UTF8);
                File.Delete(CmdPath);
            }
            catch
            {
                return;
            }

            if (string.IsNullOrWhiteSpace(raw)) return;

            CommandPayload cmd;
            try
            {
                cmd = JsonUtility.FromJson<CommandPayload>(raw);
            }
            catch (Exception ex)
            {
                WriteResult(BaseResult("invalid", "parse", false, "Invalid JSON: " + ex.Message));
                return;
            }

            if (cmd == null || string.IsNullOrEmpty(cmd.action))
            {
                WriteResult(BaseResult("invalid", "parse", false, "Missing action field."));
                return;
            }

            if (cmd.delaySeconds > 0f)
            {
                delayedCmd = cmd;
                delayedCmdRunAt = now + cmd.delaySeconds;
                return;
            }

            ExecuteCommand(cmd);
        }

        static void ExecuteCommand(CommandPayload cmd)
        {
            string action = (cmd.action ?? "").Trim().ToLowerInvariant();
            try
            {
                switch (action)
                {
                    case "ping":
                    {
                        var res = BaseResult(cmd.id, action, true, "Bridge alive.");
                        res.logs = RecentLogs.Skip(Math.Max(0, RecentLogs.Count - 30)).ToList();
                        WriteResult(res);
                        break;
                    }
                    case "clear_logs":
                    {
                        RecentLogs.Clear();
                        WriteResult(BaseResult(cmd.id, action, true, "Cleared buffered logs."));
                        break;
                    }
                    case "enter_play":
                    {
                        if (!EditorApplication.isPlaying)
                        {
                            var active = EditorSceneManager.GetActiveScene();
                            if (string.IsNullOrEmpty(active.path) || !active.path.EndsWith("MatchTable.unity", StringComparison.OrdinalIgnoreCase))
                            {
                                if (File.Exists("Assets/Scenes/MatchTable.unity"))
                                    EditorSceneManager.OpenScene("Assets/Scenes/MatchTable.unity");
                            }
                            WriteResult(BaseResult(cmd.id, action, true, "Entering Play mode..."));
                            EditorApplication.isPlaying = true;
                        }
                        else
                        {
                            Application.runInBackground = true;
                            WriteResult(BaseResult(cmd.id, action, true, "Already in Play mode."));
                        }
                        break;
                    }
                    case "exit_play":
                    {
                        WriteResult(BaseResult(cmd.id, action, true, "Exiting Play mode..."));
                        if (EditorApplication.isPlaying)
                            EditorApplication.isPlaying = false;
                        break;
                    }
                    case "refresh":
                    {
                        WriteResult(BaseResult(cmd.id, action, true, "Refreshing AssetDatabase..."));
                        AssetDatabase.Refresh();
                        break;
                    }
                    case "inspect":
                    {
                        var res = BuildInspectSnapshot(cmd.id);
                        WriteResult(res);
                        break;
                    }
                    case "screenshot":
                    {
                        if (!EditorApplication.isPlaying)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Unity is not in Play mode."));
                            break;
                        }
                        Application.runInBackground = true;
                        Directory.CreateDirectory(ShotsDir);
                        string safeName = SanitizeFileName(string.IsNullOrEmpty(cmd.target) ? ("shot_" + DateTime.UtcNow.ToString("HHmmss")) : cmd.target);
                        if (!safeName.EndsWith(".png", StringComparison.OrdinalIgnoreCase)) safeName += ".png";
                        string outFile = Path.Combine(ShotsDir, safeName);
                        try { if (File.Exists(outFile)) File.Delete(outFile); } catch { }

                        pendingScreenshot = true;
                        pendingShotId = cmd.id;
                        pendingShotFile = outFile;
                        pendingShotStartUtc = DateTime.UtcNow;
                        pendingShotDeadline = EditorApplication.timeSinceStartup + 3.5;

                        FocusAndRepaintGameView();
                        ScreenCapture.CaptureScreenshot(outFile, 1);
                        RepaintGameView();
                        break;
                    }
                    case "click_button":
                    {
                        var btn = FindButton(cmd.target, cmd.index);
                        if (btn == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Button not found: " + cmd.target));
                            break;
                        }
                        if (!btn.interactable)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Button is disabled: " + (btn.label != null ? btn.label.text : btn.name)));
                            break;
                        }
                        SimulateClick(btn.gameObject, btn.GetComponent<RectTransform>(), PointerEventData.InputButton.Left);
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Clicked button: " + (btn.label != null ? btn.label.text : btn.name)));
                        break;
                    }
                    case "hover_button":
                    {
                        var btn = FindButton(cmd.target, cmd.index);
                        if (btn == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Button not found: " + cmd.target));
                            break;
                        }
                        SimulateHover(btn.gameObject, btn.GetComponent<RectTransform>());
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Hovered button: " + (btn.label != null ? btn.label.text : btn.name)));
                        break;
                    }
                    case "hover_hand":
                    {
                        var card = FindHandCard(cmd.target, cmd.index);
                        if (card == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Hand card not found: " + cmd.target + " idx=" + cmd.index));
                            break;
                        }
                        SimulateHover(card.gameObject, card.slotRoot != null ? card.slotRoot : card.GetComponent<RectTransform>());
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Hovered hand card #" + card.handIndex + " (" + card.cardId + ")"));
                        break;
                    }
                    case "click_hand":
                    {
                        var card = FindHandCard(cmd.target, cmd.index);
                        if (card == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Hand card not found: " + cmd.target + " idx=" + cmd.index));
                            break;
                        }
                        var mb = ParseMouseButton(cmd.button);
                        SimulateClick(card.gameObject, card.slotRoot != null ? card.slotRoot : card.GetComponent<RectTransform>(), mb);
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Clicked (" + mb + ") hand card #" + card.handIndex + " (" + card.cardId + ")"));
                        break;
                    }
                    case "hover_slot":
                    {
                        var slot = FindSlot(cmd.target);
                        if (slot == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Stage slot not found: " + cmd.target));
                            break;
                        }
                        SimulateHover(slot.gameObject, slot.root != null ? slot.root : slot.GetComponent<RectTransform>());
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Hovered slot: " + slot.slotKey));
                        break;
                    }
                    case "click_slot":
                    {
                        var slot = FindSlot(cmd.target);
                        if (slot == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Stage slot not found: " + cmd.target));
                            break;
                        }
                        var mb = ParseMouseButton(cmd.button);
                        SimulateClick(slot.gameObject, slot.root != null ? slot.root : slot.GetComponent<RectTransform>(), mb);
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Clicked (" + mb + ") slot: " + slot.slotKey));
                        break;
                    }
                    case "click_pile":
                    {
                        var pile = FindPile(cmd.target);
                        if (pile == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "Pile not found: " + cmd.target));
                            break;
                        }
                        SimulateClick(pile.gameObject, pile.root != null ? pile.root : pile.GetComponent<RectTransform>(), PointerEventData.InputButton.Left);
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Clicked pile: " + pile.pileKey));
                        break;
                    }
                    case "click_ui":
                    {
                        GameObject go = null;
                        var relays = UnityEngine.Object.FindObjectsByType<HoloPointerRelay>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
                        var rel = relays.FirstOrDefault(r => r != null && IsEffectivelyVisible(r.gameObject) &&
                            (string.Equals(r.gameObject.name, cmd.target, StringComparison.OrdinalIgnoreCase) ||
                             GetHierarchyPath(r.transform).IndexOf(cmd.target, StringComparison.OrdinalIgnoreCase) >= 0));
                        if (rel != null) go = rel.gameObject;
                        if (go == null)
                        {
                            var triggers = UnityEngine.Object.FindObjectsByType<EventTrigger>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
                            var trig = triggers.FirstOrDefault(t => t != null && IsEffectivelyVisible(t.gameObject) &&
                                (string.Equals(t.gameObject.name, cmd.target, StringComparison.OrdinalIgnoreCase) ||
                                 GetHierarchyPath(t.transform).IndexOf(cmd.target, StringComparison.OrdinalIgnoreCase) >= 0));
                            if (trig != null) go = trig.gameObject;
                        }
                        if (go == null)
                        {
                            var uiBtn = UnityEngine.Object.FindObjectsByType<Button>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                                .FirstOrDefault(b => b != null && IsEffectivelyVisible(b.gameObject) &&
                                    (string.Equals(b.gameObject.name, cmd.target, StringComparison.OrdinalIgnoreCase) ||
                                     GetHierarchyPath(b.transform).IndexOf(cmd.target, StringComparison.OrdinalIgnoreCase) >= 0));
                            if (uiBtn != null) go = uiBtn.gameObject;
                        }
                        if (go == null)
                        {
                            WriteResult(BaseResult(cmd.id, action, false, "UI element not found: " + cmd.target));
                            break;
                        }
                        SimulateClick(go, go.GetComponent<RectTransform>(), PointerEventData.InputButton.Left);
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Clicked UI element: " + GetHierarchyPath(go.transform)));
                        break;
                    }
                    case "unhover":
                    {
                        ClearHover();
                        RepaintGameView();
                        WriteResult(BaseResult(cmd.id, action, true, "Cleared hover."));
                        break;
                    }
                    default:
                        WriteResult(BaseResult(cmd.id, action, false, "Unknown action: " + action));
                        break;
                }
            }
            catch (Exception ex)
            {
                WriteResult(BaseResult(cmd.id, action, false, ex.GetType().Name + ": " + ex.Message));
            }
        }

        static ResultPayload BuildInspectSnapshot(string id)
        {
            var res = BaseResult(id, "inspect", true, EditorApplication.isPlaying ? "Live Play-mode snapshot." : "Editor (not playing).");
            res.logs = RecentLogs.Skip(Math.Max(0, RecentLogs.Count - 40)).ToList();
            if (!EditorApplication.isPlaying) return res;

            var buttons = UnityEngine.Object.FindObjectsByType<HoloButton>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            int bi = 0;
            foreach (var b in buttons)
            {
                if (b == null || !IsEffectivelyVisible(b.gameObject)) continue;
                var rt = b.GetComponent<RectTransform>();
                Vector2 pos = GetScreenCenter(rt);
                Vector2 sz = rt != null ? rt.rect.size : Vector2.zero;
                res.buttons.Add(new ButtonSnapshot
                {
                    index = bi++,
                    name = b.gameObject.name,
                    path = GetHierarchyPath(b.transform),
                    label = CleanText(b.label != null ? b.label.text : ""),
                    kind = b.kind.ToString(),
                    interactable = b.interactable,
                    x = Mathf.Round(pos.x),
                    y = Mathf.Round(pos.y),
                    w = Mathf.Round(sz.x),
                    h = Mathf.Round(sz.y),
                });
            }

            var handCards = UnityEngine.Object.FindObjectsByType<HoloHandCardView>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .OrderBy(c => c.handIndex)
                .ToList();
            int hi = 0;
            foreach (var c in handCards)
            {
                if (c == null || !IsEffectivelyVisible(c.gameObject)) continue;
                res.hand.Add(new HandSnapshot
                {
                    index = hi++,
                    handIndex = c.handIndex,
                    handKey = c.handKey ?? "",
                    cardId = c.cardId ?? "",
                    canSelect = c.canSelect,
                    canDrag = c.canDrag,
                    keepElevated = c.keepElevated,
                    auraOn = c.auraImage != null && c.auraImage.enabled && c.auraImage.gameObject.activeInHierarchy
                });
            }

            var slots = UnityEngine.Object.FindObjectsByType<HoloStageSlotView>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .OrderBy(s => s.slotKey, StringComparer.Ordinal)
                .ToList();
            foreach (var s in slots)
            {
                if (s == null || !IsEffectivelyVisible(s.gameObject)) continue;
                var badgeList = new List<string>();
                for (int i = 0; i < s.supportBadgeBgs.Count && i < s.supportBadgeLabels.Count; i++)
                {
                    if (s.supportBadgeBgs[i] != null && s.supportBadgeBgs[i].gameObject.activeInHierarchy && s.supportBadgeLabels[i] != null)
                        badgeList.Add(CleanText(s.supportBadgeLabels[i].text));
                }
                res.slots.Add(new SlotSnapshot
                {
                    slotKey = s.slotKey ?? "",
                    zoneLabel = s.zoneLabel ?? "",
                    isOshi = s.isOshi,
                    occupied = s.cardFace != null && s.cardFace.enabled && s.cardFace.gameObject.activeInHierarchy,
                    auraOn = s.auraImage != null && s.auraImage.enabled && s.auraImage.gameObject.activeInHierarchy,
                    hp = (s.hpBarGroup != null && s.hpBarGroup.activeInHierarchy && s.hpLabel != null) ? CleanText(s.hpLabel.text) : "",
                    damagePreview = (s.damagePreviewBg != null && s.damagePreviewBg.gameObject.activeInHierarchy && s.damagePreviewLabel != null)
                        ? CleanText(s.damagePreviewLabel.text) : "",
                    badges = string.Join(",", badgeList)
                });
            }

            var piles = UnityEngine.Object.FindObjectsByType<HoloPileView>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .OrderBy(p => p.pileKey, StringComparer.Ordinal)
                .ToList();
            foreach (var p in piles)
            {
                if (p == null || !IsEffectivelyVisible(p.gameObject)) continue;
                res.piles.Add(new PileSnapshot
                {
                    pileKey = p.pileKey ?? "",
                    title = p.title ?? "",
                    ownSide = p.ownSide,
                    count = p.countLabel != null ? CleanText(p.countLabel.text) : "",
                    auraOn = p.auraImage != null && p.auraImage.enabled && p.auraImage.gameObject.activeInHierarchy
                });
            }

            // Capture key HUD, banner, preview, and modal texts (excluding individual slot/button duplicates)
            var allTexts = UnityEngine.Object.FindObjectsByType<TextMeshProUGUI>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            foreach (var t in allTexts)
            {
                if (t == null || !t.enabled || string.IsNullOrWhiteSpace(t.text) || !IsEffectivelyVisible(t.gameObject)) continue;
                if (t.GetComponentInParent<HoloButton>() != null) continue;
                if (t.GetComponentInParent<HoloStageSlotView>() != null) continue;
                if (t.GetComponentInParent<HoloPileView>() != null) continue;
                string txt = CleanText(t.text);
                if (string.IsNullOrEmpty(txt)) continue;
                res.texts.Add(new TextSnapshot
                {
                    path = GetHierarchyPath(t.transform),
                    text = txt.Length > 200 ? txt.Substring(0, 200) + "..." : txt
                });
            }

            return res;
        }

        static HoloButton FindButton(string target, int index)
        {
            var visible = UnityEngine.Object.FindObjectsByType<HoloButton>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(b => b != null && IsEffectivelyVisible(b.gameObject))
                .ToList();
            if (index >= 0 && index < visible.Count && string.IsNullOrEmpty(target))
                return visible[index];
            if (string.IsNullOrEmpty(target))
                return null;

            // 1) Exact match on label or name
            var matches = visible.Where(b =>
                string.Equals(CleanText(b.label != null ? b.label.text : ""), target, StringComparison.OrdinalIgnoreCase) ||
                string.Equals(b.gameObject.name, target, StringComparison.OrdinalIgnoreCase)).ToList();

            // 2) Substring match on label or path
            if (matches.Count == 0)
            {
                matches = visible.Where(b =>
                    CleanText(b.label != null ? b.label.text : "").IndexOf(target, StringComparison.OrdinalIgnoreCase) >= 0 ||
                    GetHierarchyPath(b.transform).IndexOf(target, StringComparison.OrdinalIgnoreCase) >= 0).ToList();
            }

            if (matches.Count == 0) return null;
            if (index >= 0 && index < matches.Count) return matches[index];
            return matches[0];
        }

        static HoloHandCardView FindHandCard(string target, int index)
        {
            var visible = UnityEngine.Object.FindObjectsByType<HoloHandCardView>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(c => c != null && IsEffectivelyVisible(c.gameObject))
                .OrderBy(c => c.handIndex)
                .ToList();
            if (index >= 0 && index < visible.Count)
                return visible[index];
            if (!string.IsNullOrEmpty(target))
            {
                var byKey = visible.FirstOrDefault(c =>
                    string.Equals(c.handKey, target, StringComparison.OrdinalIgnoreCase) ||
                    string.Equals(c.cardId, target, StringComparison.OrdinalIgnoreCase));
                if (byKey != null) return byKey;
            }
            return null;
        }

        static HoloStageSlotView FindSlot(string target)
        {
            if (string.IsNullOrEmpty(target)) return null;
            var visible = UnityEngine.Object.FindObjectsByType<HoloStageSlotView>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(s => s != null && IsEffectivelyVisible(s.gameObject))
                .ToList();
            return visible.FirstOrDefault(s => string.Equals(s.slotKey, target, StringComparison.OrdinalIgnoreCase))
                ?? visible.FirstOrDefault(s => (s.slotKey ?? "").IndexOf(target, StringComparison.OrdinalIgnoreCase) >= 0);
        }

        static HoloPileView FindPile(string target)
        {
            if (string.IsNullOrEmpty(target)) return null;
            var visible = UnityEngine.Object.FindObjectsByType<HoloPileView>(FindObjectsInactive.Exclude, FindObjectsSortMode.None)
                .Where(p => p != null && IsEffectivelyVisible(p.gameObject))
                .ToList();
            return visible.FirstOrDefault(p => string.Equals(p.pileKey, target, StringComparison.OrdinalIgnoreCase))
                ?? visible.FirstOrDefault(p => (p.pileKey ?? "").IndexOf(target, StringComparison.OrdinalIgnoreCase) >= 0);
        }

        static void SimulateHover(GameObject go, RectTransform rt)
        {
            if (lastHoveredObject != null && lastHoveredObject != go)
                ClearHover();
            var ped = BuildPointerData(rt, PointerEventData.InputButton.Left);
            ExecuteEvents.Execute(go, ped, ExecuteEvents.pointerEnterHandler);
            lastHoveredObject = go;
        }

        static void ClearHover()
        {
            if (lastHoveredObject != null)
            {
                var ped = BuildPointerData(lastHoveredObject.GetComponent<RectTransform>(), PointerEventData.InputButton.Left);
                ExecuteEvents.Execute(lastHoveredObject, ped, ExecuteEvents.pointerExitHandler);
                lastHoveredObject = null;
            }
        }

        static void SimulateClick(GameObject go, RectTransform rt, PointerEventData.InputButton mb)
        {
            var ped = BuildPointerData(rt, mb);
            ExecuteEvents.Execute(go, ped, ExecuteEvents.pointerDownHandler);
            ExecuteEvents.Execute(go, ped, ExecuteEvents.pointerUpHandler);
            ExecuteEvents.Execute(go, ped, ExecuteEvents.pointerClickHandler);
        }

        static PointerEventData BuildPointerData(RectTransform rt, PointerEventData.InputButton mb)
        {
            var es = EventSystem.current;
            var ped = new PointerEventData(es)
            {
                button = mb,
                clickCount = 1,
                position = GetScreenCenter(rt)
            };
            return ped;
        }

        static Vector2 GetScreenCenter(RectTransform rt)
        {
            if (rt == null) return new Vector2(Screen.width * 0.5f, Screen.height * 0.5f);
            var canvas = rt.GetComponentInParent<Canvas>();
            Camera cam = (canvas != null && canvas.renderMode != RenderMode.ScreenSpaceOverlay) ? canvas.worldCamera : null;
            Vector3 worldCenter = rt.TransformPoint(rt.rect.center);
            return RectTransformUtility.WorldToScreenPoint(cam, worldCenter);
        }

        static bool IsEffectivelyVisible(GameObject go)
        {
            if (go == null || !go.activeInHierarchy) return false;
            var groups = go.GetComponentsInParent<CanvasGroup>(false);
            for (int i = 0; i < groups.Length; i++)
            {
                if (groups[i] != null && groups[i].alpha <= 0.05f) return false;
            }
            return true;
        }

        static string GetHierarchyPath(Transform t)
        {
            var parts = new List<string>();
            while (t != null && parts.Count < 6)
            {
                parts.Add(t.name);
                t = t.parent;
            }
            parts.Reverse();
            return string.Join("/", parts);
        }

        static string CleanText(string s)
        {
            if (string.IsNullOrEmpty(s)) return "";
            // Strip simple TMP rich-text tags for clean JSON readability
            var sb = new StringBuilder(s.Length);
            bool inTag = false;
            for (int i = 0; i < s.Length; i++)
            {
                char ch = s[i];
                if (ch == '<') { inTag = true; continue; }
                if (ch == '>') { inTag = false; continue; }
                if (!inTag) sb.Append(ch == '\n' || ch == '\r' ? ' ' : ch);
            }
            return sb.ToString().Trim();
        }

        static PointerEventData.InputButton ParseMouseButton(string b)
        {
            if (string.Equals(b, "right", StringComparison.OrdinalIgnoreCase))
                return PointerEventData.InputButton.Right;
            return PointerEventData.InputButton.Left;
        }

        static string SanitizeFileName(string name)
        {
            var sb = new StringBuilder(name.Length);
            foreach (char c in name)
                sb.Append(char.IsLetterOrDigit(c) || c == '_' || c == '-' || c == '.' ? c : '_');
            return sb.ToString();
        }

        static void FocusAndRepaintGameView()
        {
            try
            {
                var gvType = typeof(Editor).Assembly.GetType("UnityEditor.GameView");
                if (gvType != null)
                {
                    var win = EditorWindow.GetWindow(gvType, false, null, false);
                    if (win != null) win.Repaint();
                }
            }
            catch { }
        }

        static void RepaintGameView()
        {
            try
            {
                EditorApplication.QueuePlayerLoopUpdate();
                FocusAndRepaintGameView();
            }
            catch { }
        }

        static ResultPayload BaseResult(string id, string action, bool ok, string message)
        {
            return new ResultPayload
            {
                id = id ?? "",
                action = action ?? "",
                ok = ok,
                message = message ?? "",
                isPlaying = EditorApplication.isPlaying,
                screenWidth = Screen.width,
                screenHeight = Screen.height
            };
        }

        static void WriteHeartbeat()
        {
            try
            {
                Directory.CreateDirectory(BridgeDir);
                int errs = 0, warns = 0;
                for (int i = 0; i < RecentLogs.Count; i++)
                {
                    if (RecentLogs[i].type == "Error" || RecentLogs[i].type == "Exception") errs++;
                    else if (RecentLogs[i].type == "Warning") warns++;
                }
                var hb = new HeartbeatPayload
                {
                    utc = DateTime.UtcNow.ToString("O"),
                    isPlaying = EditorApplication.isPlaying,
                    isPaused = EditorApplication.isPaused,
                    isCompiling = EditorApplication.isCompiling,
                    scene = EditorSceneManager.GetActiveScene().name,
                    screenWidth = Screen.width,
                    screenHeight = Screen.height,
                    errorCount = errs,
                    warningCount = warns
                };
                string tmp = HeartbeatPath + ".tmp";
                File.WriteAllText(tmp, JsonUtility.ToJson(hb), Encoding.UTF8);
                if (File.Exists(HeartbeatPath)) File.Delete(HeartbeatPath);
                File.Move(tmp, HeartbeatPath);
            }
            catch { }
        }

        static void WriteResult(ResultPayload res)
        {
            try
            {
                Directory.CreateDirectory(BridgeDir);
                string tmp = ResPath + ".tmp";
                File.WriteAllText(tmp, JsonUtility.ToJson(res, true), Encoding.UTF8);
                if (File.Exists(ResPath)) File.Delete(ResPath);
                File.Move(tmp, ResPath);
            }
            catch { }
        }
    }
}
