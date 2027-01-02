using System;
using System.Collections.Generic;
using System.Linq;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Holobot
{
    public sealed partial class MatchTable
    {
        sealed class CardActionGroup
        {
            public string groupKey;
            public string shortLabel;
            public bool spSkill;
            public int art;
            public readonly List<int> optionIndices = new List<int>();
        }

        TableState pendingBoard;
        int eventIndex, pickedArt;
        float eventStart;
        string artSource;

        // Drag state
        string dragHandKey;
        RectTransform dragGhostRoot;
        Image dragGhostImage;

        // Midline Round End Phase Medallion + Contextual Cardless Action Pill Bar (no right sidebar!)
        HoloButton endPhaseButton;
        RectTransform midlineActionBar;
        RectTransform midlineActionRow;
        RectTransform aimArcLayer;

        // Misclick Guard state for Midline End Phase orb
        bool endPhaseArmed;
        float endPhaseArmExpire;

        // Two-Step Target Mode (e.g. Right/Left Click -> "Baton Pass" / "Bloom" / "Art 1" -> Click glowing board target!)
        string targetModeSource;
        string targetModeLabel;
        readonly Dictionary<string, int> targetModeTargets = new Dictionary<string, int>();
        bool TargetModeActive { get { return !string.IsNullOrEmpty(targetModeSource) && targetModeTargets.Count > 0; } }

        // Compact Frosted Short-Word Card Action Menu (Left-Click & Right-Click)
        GameObject contextMenuBackdrop;
        RectTransform contextMenuPanel;
        TextMeshProUGUI contextMenuTitle;
        RectTransform contextMenuListRoot;
        string contextMenuKey;

        bool ContextMenuOpen { get { return contextMenuBackdrop != null && contextMenuBackdrop.activeSelf; } }

        // Combat, Card-Movement, Bloom Burst & Aiming-Arc Overlay
        RectTransform eventOverlayRoot;
        readonly List<Image> movingCheerPool = new List<Image>();
        RectTransform flyingCardRoot;
        Image flyingCardShadow;
        Image flyingCardFace;
        Image bloomBurstRing;
        readonly List<RectTransform> multiCardPool = new List<RectTransform>();
        readonly List<Image> multiCardFaces = new List<Image>();
        readonly List<Image> attackTrailDots = new List<Image>();
        readonly List<Image> aimTrailDots = new List<Image>();
        RectTransform floatingDamagePill;
        Image floatingDamageBg;
        Image floatingDamageRim;
        TextMeshProUGUI floatingDamageText;

        // Deck Search / Draft Picker Modal
        GameObject searchModalBackdrop;
        TextMeshProUGUI searchTitleLabel;
        TextMeshProUGUI searchPromptLabel;
        TextMeshProUGUI searchHintLabel;
        RectTransform searchGridContent;
        RectTransform searchFooterRoot;

        // Item 4: Single-Window Batch Cheer Transfer Modal (Mococo / Fuwawa / Sora / etc.)
        GameObject cheerTransferBackdrop;
        Image cheerTransferTriggerThumb;
        TextMeshProUGUI cheerTransferTitle;
        TextMeshProUGUI cheerTransferSubtitle;
        TextMeshProUGUI cheerTransferDestHeader;
        TextMeshProUGUI cheerTransferSrcHeader;
        RectTransform cheerTransferTargetsRow;
        TextMeshProUGUI cheerTransferSummaryLabel;
        HoloButton cheerTransferMoveAllBtn;
        HoloButton cheerTransferResetBtn;
        RectTransform cheerTransferSourcesRoot;
        HoloButton cheerTransferSkipBtn;
        HoloButton cheerTransferConfirmBtn;
        string cheerTransferSelectedTarget = "";
        int cheerTransferBoundVersion = -1;
        readonly Dictionary<string, int> cheerTransferCounts = new Dictionary<string, int>();

        bool PickerOpen
        {
            get
            {
                return state != null && !state.botPending && !state.gameOver && !string.IsNullOrEmpty(state.picker);
            }
        }

        bool CheerTransferOpen
        {
            get
            {
                return state != null && !state.botPending && !state.gameOver && !PickerOpen &&
                       state.cheerTransfer != null && state.cheerTransfer.targets != null &&
                       state.cheerTransfer.targets.Length > 0;
            }
        }

        bool IsForcedBoardTargetSelection()
        {
            if (state == null || busy || state.botPending || state.gameOver || PickerOpen || CheerTransferOpen ||
                confirmReset || deckModalOpen || CardDetailOpen || !string.IsNullOrEmpty(archive))
                return false;
            if (TargetModeActive) return true;
            if (state.options == null || state.options.Length == 0) return false;
            bool hasPhaseEnd = Array.Exists(state.options, o => !string.IsNullOrEmpty(o.phaseEnd));
            return !hasPhaseEnd && availableCards.Any(k => k.StartsWith("own/") || k.StartsWith("opponent/"));
        }

        BoardEvent CurrentEvent { get { return pendingBoard.boardEvents[eventIndex]; } }

        int CurrentCheerVolleyCount()
        {
            if (pendingBoard == null || pendingBoard.boardEvents == null || eventIndex >= pendingBoard.boardEvents.Length)
                return 1;
            if (pendingBoard.boardEvents[eventIndex].kind != "cheer") return 1;
            int cnt = 1;
            while (eventIndex + cnt < pendingBoard.boardEvents.Length &&
                   cnt < movingCheerPool.Count &&
                   pendingBoard.boardEvents[eventIndex + cnt].kind == "cheer")
                cnt++;
            return cnt;
        }

        float EventSeconds
        {
            get
            {
                float mult = botSpeedMode == 1 ? 0.5f : 1f;
                switch (CurrentEvent.kind)
                {
                    case "attack": return 0.86f * mult;
                    case "effect_damage": return 0.64f * mult;
                    case "heal": return 0.60f * mult;
                    case "die_roll": return 0.80f * mult;
                    case "mill": return 0.68f * mult;
                    case "reveal": return 1.02f * mult;
                    case "support": return 0.94f * mult;
                    case "forced_mulligan": return botSpeedMode == 2 ? 1.15f : (botSpeedMode == 1 ? 1.65f : 2.10f);
                    case "return_to_deck": return 0.62f * mult;
                    case "cheer":
                    {
                        int v = CurrentCheerVolleyCount();
                        return (0.40f + Mathf.Min(0.28f, (v - 1) * 0.055f)) * mult;
                    }
                    case "bloom": return 0.72f * mult;
                    case "down": return 0.44f * mult;
                    case "deploy": return 0.62f * mult;
                    case "move":
                    case "swap": return 0.40f * mult;
                    case "draw": return 0.36f * mult;
                    case "holopower": return 0.44f * mult;
                    default: return 0.42f * mult;
                }
            }
        }

        void DisarmEndPhase()
        {
            endPhaseArmed = false;
            endPhaseArmExpire = 0f;
        }

        void CancelTargetMode()
        {
            targetModeSource = null;
            targetModeLabel = null;
            targetModeTargets.Clear();
            CloseArtPicker();
            selectedCards.Clear();
            RefreshChoices();
        }

        void EnterTargetMode(string sourceKey, string label, Dictionary<string, int> targetMap)
        {
            CloseContextMenu();
            DisarmEndPhase();
            targetModeSource = sourceKey;
            targetModeLabel = label;
            targetModeTargets.Clear();
            foreach (var kv in targetMap) targetModeTargets[kv.Key] = kv.Value;
            selectedCards.Clear();
            selectedCards.Add(sourceKey);
            RefreshChoices();
            uiDirty = true;
        }

        void BuildMidlineActionBar()
        {
            // Floating contextual pill bar docked cleanly ON the horizontal midline corridor (zero card overlap!).
            // ONLY visible for cardless/global decisions (Mulligan, First/Second, Finish Setup, Roll, Cheer Cost, Target Cancel, Rematch).
            midlineActionBar = theme.CreateFrostedPanel("MidlineActionBar", tableFrame, HoloTheme.GlassModalTint, true, true);
            midlineActionBar.anchorMin = new Vector2(0f, 1f);
            midlineActionBar.anchorMax = new Vector2(0f, 1f);
            midlineActionBar.pivot = new Vector2(0f, 0.5f);
            midlineActionBar.anchoredPosition = new Vector2(1086f, -450f);
            midlineActionBar.sizeDelta = new Vector2(260f, 40f);

            var csf = midlineActionBar.gameObject.AddComponent<ContentSizeFitter>();
            csf.horizontalFit = ContentSizeFitter.FitMode.PreferredSize;
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            var hlg = midlineActionBar.gameObject.AddComponent<HorizontalLayoutGroup>();
            hlg.spacing = 8f;
            hlg.padding = new RectOffset(10, 10, 5, 5);
            hlg.childAlignment = TextAnchor.MiddleCenter;
            hlg.childControlWidth = true;
            hlg.childControlHeight = true;
            hlg.childForceExpandWidth = false;
            hlg.childForceExpandHeight = false;

            midlineActionRow = midlineActionBar;
            midlineActionBar.gameObject.SetActive(false);
        }

        void BuildEventOverlay()
        {
            eventOverlayRoot = HoloTheme.CreateRect("EventOverlay", tableFrame);
            HoloTheme.Stretch(eventOverlayRoot);

            // Target Mode smooth curved aiming arc beads (parented to aimArcLayer BEHIND midline HUD pills!)
            RectTransform arcParent = aimArcLayer != null ? aimArcLayer : eventOverlayRoot;
            for (int i = 0; i < 14; i++)
            {
                var dot = theme.CreateImage("AimDot_" + i, arcParent, theme.Pill, HoloTheme.AuraEligible, true, false);
                float sz = Mathf.Lerp(6f, 12f, i / 13f);
                dot.rectTransform.sizeDelta = new Vector2(sz, sz);
                dot.gameObject.SetActive(false);
                aimTrailDots.Add(dot);
            }

            // Flying animated card rig (Draw, Deploy, Bloom, Support showcase, Move, Swap, Down)
            flyingCardRoot = HoloTheme.CreateRect("FlyingCardAnim", eventOverlayRoot);
            flyingCardRoot.sizeDelta = new Vector2(102f, 142f);

            bloomBurstRing = theme.CreateImage("BloomBurst", flyingCardRoot, theme.RoundMedallionRim, HoloTheme.AuraEligible, false, false);
            bloomBurstRing.preserveAspect = true;
            bloomBurstRing.rectTransform.sizeDelta = new Vector2(140f, 140f);
            bloomBurstRing.gameObject.SetActive(false);

            flyingCardShadow = theme.CreateImage("Shadow", flyingCardRoot, theme.PanelShadow,
                new Color(0.02f, 0.14f, 0.28f, 0.42f), true, false);
            HoloTheme.Stretch(flyingCardShadow.rectTransform, -10f, -12f, -10f, -8f);

            flyingCardFace = theme.CreateImage("Face", flyingCardRoot, null, Color.white, false, false);
            flyingCardFace.preserveAspect = true;
            HoloTheme.Stretch(flyingCardFace.rectTransform);
            flyingCardRoot.gameObject.SetActive(false);

            // Point 13: 7-card pool for Mulligan (all hand cards fly to Deck -> 7 fresh cards deal from Deck to Hand!)
            for (int i = 0; i < 7; i++)
            {
                var mRoot = HoloTheme.CreateRect("MultiCard_" + i, eventOverlayRoot);
                mRoot.sizeDelta = new Vector2(88f, 122f);
                var mShad = theme.CreateImage("Shadow", mRoot, theme.PanelShadow,
                    new Color(0.02f, 0.14f, 0.28f, 0.34f), true, false);
                HoloTheme.Stretch(mShad.rectTransform, -7f, -9f, -7f, -5f);
                var mFace = theme.CreateImage("Face", mRoot, null, Color.white, false, false);
                mFace.preserveAspect = true;
                HoloTheme.Stretch(mFace.rectTransform);
                mRoot.gameObject.SetActive(false);
                multiCardPool.Add(mRoot);
                multiCardFaces.Add(mFace);
            }

            for (int i = 0; i < 8; i++)
            {
                var ch = theme.CreateImage("MovingCheer_" + i, eventOverlayRoot, null, Color.white, false, false);
                ch.preserveAspect = true;
                ch.rectTransform.sizeDelta = new Vector2(44f, 54f);
                ch.gameObject.SetActive(false);
                movingCheerPool.Add(ch);
            }

            for (int i = 0; i < 12; i++)
            {
                var dot = theme.CreateImage("AttackMote_" + i, eventOverlayRoot, theme.Pill, HoloTheme.AuraSelected, true, false);
                dot.rectTransform.sizeDelta = new Vector2(9f, 9f);
                dot.gameObject.SetActive(false);
                attackTrailDots.Add(dot);
            }

            floatingDamageBg = theme.CreateImage("FloatingDamagePill", eventOverlayRoot, theme.ButtonCapsule,
                HoloTheme.CardStatCapsule, true, false);
            floatingDamagePill = floatingDamageBg.rectTransform;
            floatingDamagePill.sizeDelta = new Vector2(142f, 38f);

            floatingDamageRim = theme.CreateImage("Rim", floatingDamagePill, theme.ButtonCapsuleRim, HoloTheme.AuraSelected, true, false);
            HoloTheme.Stretch(floatingDamageRim.rectTransform);

            floatingDamageText = theme.CreateText("Text", floatingDamagePill, "−50 HP", 17.5f,
                HoloTheme.AuraSelected, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(floatingDamageText.rectTransform, 6f, 0f, 6f, 0f);
            floatingDamagePill.gameObject.SetActive(false);

            // Drag-and-drop floating ghost card
            dragGhostRoot = HoloTheme.CreateRect("DragGhostCard", eventOverlayRoot);
            dragGhostRoot.sizeDelta = new Vector2(104f, 145f);
            var ghostShadow = theme.CreateImage("Shadow", dragGhostRoot, theme.PanelShadow,
                new Color(0.02f, 0.16f, 0.32f, 0.42f), true, false);
            HoloTheme.Stretch(ghostShadow.rectTransform, -10f, -12f, -10f, -8f);
            dragGhostImage = theme.CreateImage("Face", dragGhostRoot, null, new Color(1f, 1f, 1f, 0.94f), false, false);
            dragGhostImage.preserveAspect = true;
            HoloTheme.Stretch(dragGhostImage.rectTransform);
            dragGhostRoot.gameObject.SetActive(false);
        }

        void BuildContextMenu()
        {
            var backdrop = theme.CreateImage("ContextMenuBackdrop", tableFrame, null, new Color(0f, 0f, 0f, 0.01f), false, true);
            HoloTheme.Stretch(backdrop.rectTransform);
            contextMenuBackdrop = backdrop.gameObject;

            var dismissBtn = backdrop.gameObject.AddComponent<Button>();
            dismissBtn.transition = Selectable.Transition.None;
            dismissBtn.onClick.AddListener(() => { CloseContextMenu(); uiDirty = true; });

            // Shadow & GlassSurface inside CreateFrostedPanel now have LayoutElement.ignoreLayout = true,
            // so the frosted glass card hugs the compact menu tightly with zero floating blank bar!
            contextMenuPanel = theme.CreateFrostedPanel("CardContextMenu", contextMenuBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            contextMenuPanel.anchorMin = new Vector2(0.5f, 0.5f);
            contextMenuPanel.anchorMax = new Vector2(0.5f, 0.5f);
            contextMenuPanel.pivot = new Vector2(0f, 1f);
            contextMenuPanel.sizeDelta = new Vector2(236f, 60f);

            var panelVlg = contextMenuPanel.gameObject.AddComponent<VerticalLayoutGroup>();
            panelVlg.spacing = 6f;
            panelVlg.padding = new RectOffset(12, 12, 10, 12);
            panelVlg.childControlWidth = true;
            panelVlg.childControlHeight = true;
            panelVlg.childForceExpandWidth = true;
            panelVlg.childForceExpandHeight = false;

            var panelCsf = contextMenuPanel.gameObject.AddComponent<ContentSizeFitter>();
            panelCsf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            contextMenuTitle = theme.CreateText("CtxTitle", contextMenuPanel, HoloLoc.T("ctx.actions"), 13.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            var titleLe = contextMenuTitle.gameObject.AddComponent<LayoutElement>();
            titleLe.minHeight = 20f;
            titleLe.preferredHeight = 20f;

            var div = theme.CreateImage("CtxDiv", contextMenuPanel, null, new Color(0.55f, 0.78f, 0.95f, 0.45f), false, false);
            var divLe = div.gameObject.AddComponent<LayoutElement>();
            divLe.minHeight = 1f;
            divLe.preferredHeight = 1f;

            contextMenuListRoot = HoloTheme.CreateRect("CtxActions", contextMenuPanel);
            var listVlg = contextMenuListRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            listVlg.spacing = 6f;
            listVlg.childControlWidth = true;
            listVlg.childControlHeight = true;
            listVlg.childForceExpandWidth = true;
            listVlg.childForceExpandHeight = false;

            contextMenuBackdrop.SetActive(false);
        }

        void CloseContextMenu()
        {
            contextMenuKey = null;
            if (contextMenuBackdrop != null) contextMenuBackdrop.SetActive(false);
        }

        string ShortCardTitleForKey(string key)
        {
            if (state == null || string.IsNullOrEmpty(key)) return HoloLoc.T("ctx.actions");
            string cid = CardIdForKey(key);
            CardInfo info;
            if (!string.IsNullOrEmpty(cid) && catalog.TryGetValue(cid, out info))
                return HoloLoc.CardDisplayName(info, cid);
            string z = key.Contains("/") ? key.Substring(key.IndexOf('/') + 1) : key;
            return HoloLoc.ZoneLabel(z);
        }

        string CardIdForKey(string key)
        {
            if (state == null || string.IsNullOrEmpty(key)) return "";
            if (key.StartsWith("hand/"))
            {
                int idx;
                if (int.TryParse(key.Substring(5), out idx) && state.human.hand != null && idx >= 0 && idx < state.human.hand.Length)
                    return state.human.hand[idx];
            }
            else if (key == "own/Oshi") return state.human.oshi ?? "";
            else if (key == "opponent/Oshi") return state.bot.oshi ?? "";
            else if (key.StartsWith("own/") || key.StartsWith("opponent/"))
            {
                Side s = key.StartsWith("own/") ? state.human : state.bot;
                string z = key.Substring(key.IndexOf('/') + 1);
                Slot sl = s.slots != null ? s.slots.FirstOrDefault(x => x.zone == z) : null;
                if (sl != null) return sl.number ?? "";
            }
            return "";
        }

        string InferActionKind(Choice opt)
        {
            if (!string.IsNullOrEmpty(opt.actionKind)) return opt.actionKind;
            if (opt.art > 0) return "attack";
            if (opt.spSkill) return "sp_oshi_skill";
            string lbl = opt.label ?? "";
            if (lbl.StartsWith("Baton Pass")) return "baton_pass";
            if (lbl.StartsWith("Bloom")) return "bloom";
            if (lbl.StartsWith("Collab")) return "collab";
            if (lbl.StartsWith("Deploy")) return "deploy";
            if (lbl.StartsWith("Set Center")) return "choose_center";
            if (lbl.StartsWith("Set ")) return "place_back";
            if (lbl.StartsWith("Promote")) return "promote_center";
            if (lbl.StartsWith("Play ")) return "play_support";
            if (lbl.StartsWith("Attach Life")) return "attach_life";
            if (lbl.StartsWith("Attach Cheer")) return "attach_cheer";
            if (lbl.StartsWith("Attach")) return "attach_support";
            if (lbl.StartsWith("Use SP")) return "sp_oshi_skill";
            if (lbl.StartsWith("Use Oshi")) return "oshi_skill";
            if (lbl.StartsWith("Use Stage")) return "stage_skill";
            if (lbl.StartsWith("Move Cheer")) return "reattach";
            if (lbl.StartsWith("Move to Back")) return "move_back";
            if (lbl.StartsWith("Choose opposing")) return "swap";
            return lbl;
        }

        string ShortVerbForOption(Choice opt, string clickedKey)
        {
            string kind = InferActionKind(opt);
            switch (kind)
            {
                case "attack":
                {
                    CardInfo card = AttackerCard(clickedKey);
                    string dmg = (card != null && card.arts != null && opt.art >= 1 && opt.art <= card.arts.Length)
                        ? (" · " + card.arts[opt.art - 1].printed_damage)
                        : "";
                    return HoloLoc.F("art.numbered", opt.art) + dmg;
                }
                case "baton_pass":
                    return clickedKey == "own/Center" ? HoloLoc.T("ctx.baton_pass") : HoloLoc.T("ctx.swap_to_center");
                case "bloom": return HoloLoc.T("ctx.bloom");
                case "collab": return HoloLoc.T("ctx.collab");
                case "deploy": return HoloLoc.T("ctx.deploy");
                case "choose_center": return HoloLoc.T("ctx.set_center");
                case "place_back": return HoloLoc.T("ctx.set_back");
                case "promote_center": return HoloLoc.T("ctx.to_center");
                case "play_support":
                    return (opt.cards != null && opt.cards.Length >= 2) ? HoloLoc.T("ctx.play_archive_cheer") : HoloLoc.T("ctx.play");
                case "attach_support": return HoloLoc.T("ctx.attach");
                case "oshi_skill": return HoloLoc.T("ctx.oshi_skill");
                case "sp_oshi_skill": return HoloLoc.T("ctx.sp_skill");
                case "stage_skill": return HoloLoc.T("ctx.stage_skill");
                case "reattach":
                {
                    string pr = state != null ? (state.prompt ?? "") : "";
                    string bc = state != null ? (state.effectBannerCard ?? "") : "";
                    if (string.Equals(bc, "hBP08-012", StringComparison.OrdinalIgnoreCase) ||
                        pr.IndexOf("hBP08-012", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        CardInfo cInfo;
                        string cname = (!string.IsNullOrEmpty(opt.number) && catalog.TryGetValue(opt.number, out cInfo))
                            ? HoloLoc.CardDisplayName(cInfo, opt.number) : HoloLoc.T("type.cheer");
                        return HoloLoc.F("ctx.return_item", cname);
                    }
                    return HoloLoc.T("ctx.move_cheer");
                }
                case "recover_cheer":
                {
                    CardInfo cInfo;
                    string cname = (!string.IsNullOrEmpty(opt.number) && catalog.TryGetValue(opt.number, out cInfo))
                        ? HoloLoc.CardDisplayName(cInfo, opt.number) : HoloLoc.T("ev.a_card");
                    return HoloLoc.F("ctx.attach_item", cname);
                }
                case "move_back": return HoloLoc.T("ctx.to_back");
                case "swap":
                {
                    string pr = state != null ? (state.prompt ?? "") : "";
                    string bc = state != null ? (state.effectBannerCard ?? "") : "";
                    if (string.Equals(bc, "hBP08-037", StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(bc, "hBP08-092", StringComparison.OrdinalIgnoreCase) ||
                        pr.IndexOf("hBP08-037", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        pr.IndexOf("hBP08-092", StringComparison.OrdinalIgnoreCase) >= 0)
                        return HoloLoc.T("ctx.deal_20");
                    if (string.Equals(bc, "hSD01-001", StringComparison.OrdinalIgnoreCase) ||
                        string.Equals(bc, "hBP01-108", StringComparison.OrdinalIgnoreCase) ||
                        pr.IndexOf("hSD01-001", StringComparison.OrdinalIgnoreCase) >= 0 ||
                        pr.IndexOf("hBP01-108", StringComparison.OrdinalIgnoreCase) >= 0)
                        return HoloLoc.T("ctx.swap_center");
                    return HoloLoc.T("ctx.select_target");
                }
                case "green_target": return HoloLoc.T("ctx.select_target");
                case "attach_cheer":
                case "attach_life":
                case "send_top": return HoloLoc.T("ctx.attach_cheer");
                case "pick": return HoloLoc.T("ctx.select");
                default:
                {
                    string raw = opt.label ?? HoloLoc.T("ctx.actions");
                    int cut = raw.IndexOf(" ·");
                    if (cut > 0) raw = raw.Substring(0, cut);
                    cut = raw.IndexOf(" →");
                    if (cut > 0) raw = raw.Substring(0, cut);
                    if (raw.Length > 22) raw = raw.Substring(0, 20) + "…";
                    return raw;
                }
            }
        }

        List<CardActionGroup> BuildGroupedCardActions(string key)
        {
            var groups = new List<CardActionGroup>();
            var byKey = new Dictionary<string, CardActionGroup>();
            if (state == null || state.options == null) return groups;

            for (int i = 0; i < state.options.Length; i++)
            {
                var opt = state.options[i];
                if (!string.IsNullOrEmpty(opt.phaseEnd)) continue;
                if (opt.cards == null || Array.IndexOf(opt.cards, key) < 0) continue;

                // For Attack, only show attack options on the attacker itself (opt.cards[0]), not on opponent's slot when clicking opponent
                if (opt.art > 0 && opt.cards.Length > 0 && opt.cards[0] != key) continue;

                string akind = InferActionKind(opt);
                bool isReturnCheer = akind == "reattach" && !string.IsNullOrEmpty(opt.number) &&
                    (string.Equals(state.effectBannerCard, "hBP08-012", StringComparison.OrdinalIgnoreCase) ||
                     (state.prompt != null && state.prompt.IndexOf("hBP08-012", StringComparison.OrdinalIgnoreCase) >= 0));
                string gKey = opt.art > 0 ? ("attack_" + opt.art)
                    : ((akind == "recover_cheer" || isReturnCheer) && !string.IsNullOrEmpty(opt.number) ? (akind + "_" + opt.number) : akind);
                CardActionGroup g;
                if (!byKey.TryGetValue(gKey, out g))
                {
                    g = new CardActionGroup
                    {
                        groupKey = gKey,
                        shortLabel = ShortVerbForOption(opt, key),
                        spSkill = opt.spSkill,
                        art = opt.art
                    };
                    byKey[gKey] = g;
                    groups.Add(g);
                }
                // Deduplicate identical recover_cheer / return-cheer options (e.g., 2 White Cheers on same host)
                if ((akind == "recover_cheer" || isReturnCheer) && g.optionIndices.Count > 0)
                    continue;
                g.optionIndices.Add(i);
            }

            // Enrich Art group labels with live pre-attack buffed damage preview (Tools, Effects, Art self-buffs, Weakness!)
            foreach (var g in groups)
            {
                if (g.art <= 0 || g.optionIndices.Count == 0) continue;
                int minDmg = int.MaxValue, maxDmg = int.MinValue, baseDmg = 0;
                bool anyRand = false;
                foreach (int oi in g.optionIndices)
                {
                    var o = state.options[oi];
                    int pd = o.previewDamage > 0 || o.baseDamage > 0 ? o.previewDamage : 0;
                    if (o.baseDamage > 0) baseDmg = o.baseDamage;
                    if (pd < minDmg) minDmg = pd;
                    if (pd > maxDmg) maxDmg = pd;
                    if (o.hasRandomBonus) anyRand = true;
                }
                if (minDmg <= maxDmg && (maxDmg > 0 || baseDmg > 0))
                {
                    bool buffed = maxDmg > baseDmg;
                    bool debuffed = maxDmg < baseDmg;
                    string numStr = minDmg == maxDmg ? minDmg.ToString() : (minDmg + "–" + maxDmg);
                    if (anyRand) numStr += "~";
                    string arrow = buffed ? " ↑" : (debuffed ? " ↓" : "");
                    g.shortLabel = HoloLoc.F("art.numbered", g.art) + " · " + numStr + arrow;
                }
            }
            return groups;
        }

        bool TryGetArtDamagePreviewForTarget(string targetKey, int targetRemainingHp, out string badgeText, out bool lethal)
        {
            badgeText = null;
            lethal = false;
            if (!TargetModeActive || state == null || state.options == null) return false;
            int optIdx;
            if (!targetModeTargets.TryGetValue(targetKey, out optIdx) || optIdx < 0 || optIdx >= state.options.Length)
                return false;
            var opt = state.options[optIdx];
            if (opt.art <= 0) return false;

            int dmg = opt.previewDamage;
            lethal = targetRemainingHp > 0 && dmg >= targetRemainingHp;
            string suffix = opt.hasRandomBonus ? "~" : "";
            if (lethal)
                badgeText = HoloLoc.F("badge.dmg_ko", dmg, suffix);
            else if (opt.weaknessBonus > 0)
                badgeText = HoloLoc.F("badge.dmg_weak", dmg, suffix, opt.weaknessBonus);
            else
                badgeText = HoloLoc.F("badge.dmg_hp", dmg, suffix);
            return true;
        }

        string GetTargetModeMidlineText()
        {
            if (!TargetModeActive || state == null || state.options == null) return null;
            // If hovering a legal Art target (or if all legal Art targets share a breakdown), show exact damage formula!
            if (hoveredSlot != null)
            {
                string hovKey = "opponent/" + hoveredSlot.zone;
                int oi;
                if (targetModeTargets.TryGetValue(hovKey, out oi) && oi >= 0 && oi < state.options.Length)
                {
                    var o = state.options[oi];
                    if (o.art > 0 && !string.IsNullOrEmpty(o.damageBreakdown))
                        return HoloLoc.F("art.numbered", o.art) + " → " + HoloLoc.ZoneLabel(hoveredSlot.zone) + "  |  " + o.damageBreakdown;
                }
            }
            foreach (var kv in targetModeTargets)
            {
                var o = state.options[kv.Value];
                if (o.art > 0 && !string.IsNullOrEmpty(o.damageBreakdown))
                    return targetModeLabel + " · " + o.damageBreakdown;
                break;
            }
            return HoloLoc.F("midline.target_hint", targetModeLabel);
        }

        void OpenCardContextMenu(string key, PointerEventData eventData)
        {
            OpenCardContextMenuInternal(key, eventData, true);
        }

        void OpenCardContextMenuInternal(string key, PointerEventData eventData, bool showWhenEmpty)
        {
            if (confirmReset || deckModalOpen || PickerOpen || CardDetailOpen || !string.IsNullOrEmpty(archive) || state == null)
                return;

            bool canAct = !busy && !state.botPending && !state.gameOver;
            var groups = canAct ? BuildGroupedCardActions(key) : new List<CardActionGroup>();

            string inspectCid = "";
            Slot inspectSlot = null;
            bool inspectOwn = false;
            string inspectZone = "";
            bool isHandKey = !string.IsNullOrEmpty(key) && key.StartsWith("hand/");
            bool canInspectStage = !isHandKey && (key.StartsWith("own/") || key.StartsWith("opponent/")) &&
                                   TryResolveStageKeyInfo(key, out inspectCid, out inspectSlot, out inspectOwn, out inspectZone);

            if (!isHandKey && !canInspectStage)
                return;

            if (groups.Count == 0 && (!showWhenEmpty || !canAct))
            {
                CloseContextMenu();
                uiDirty = true;
                return;
            }

            StopHandDrag();
            DisarmEndPhase();

            contextMenuKey = key;
            for (int i = contextMenuListRoot.childCount - 1; i >= 0; i--)
                Destroy(contextMenuListRoot.GetChild(i).gameObject);

            contextMenuTitle.text = ShortCardTitleForKey(key);

            if (groups.Count == 0)
            {
                var emptyLbl = theme.CreateText("NoAction", contextMenuListRoot, HoloLoc.T("ctx.no_actions"),
                    12.5f, HoloTheme.InkSecondary, FontStyles.Italic, TextAlignmentOptions.MidlineLeft, false);
                var le = emptyLbl.gameObject.AddComponent<LayoutElement>();
                le.minHeight = 24f;
                le.preferredHeight = 24f;
            }
            else
            {
                foreach (var g in groups)
                {
                    var group = g;
                    Sprite spIcon = group.spSkill ? TableSprite("SP_OshiSkill") : null;
                    HoloButtonKind kind = group.spSkill ? HoloButtonKind.WarmAction :
                        (group.art > 0 ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral);
                    string btnText = group.shortLabel;
                    var btn = HoloButton.Create(theme, "CtxGrp_" + group.groupKey, contextMenuListRoot, btnText,
                        kind, 13.5f, spIcon);
                    btn.label.enableAutoSizing = true;
                    btn.label.fontSizeMin = 10f;
                    btn.label.fontSizeMax = 13.5f;
                    var le = btn.gameObject.AddComponent<LayoutElement>();
                    le.minHeight = 36f;
                    le.preferredHeight = 36f;
                    btn.onClick = () => ExecuteOrExpandActionGroup(key, group, eventData);
                }
            }

            PositionAndShowContextMenu(eventData);
            uiDirty = true;
        }

        void ExecuteOrExpandActionGroup(string sourceKey, CardActionGroup group, PointerEventData eventData)
        {
            bool isSupportCheerCost = group.groupKey == "play_support" && group.optionIndices.Count > 0 &&
                state.options[group.optionIndices[0]].cards != null &&
                state.options[group.optionIndices[0]].cards.Length >= 2;

            // Check if options map cleanly to distinct board targets (e.g. Baton Pass -> Back1..4, Bloom -> Debuts, Art -> Center/Collab).
            // Always enter Target Mode even when only 1 target exists so the player explicitly confirms their target!
            if (!isSupportCheerCost)
            {
                var targetMap = new Dictionary<string, int>();
                bool allDistinctTargets = true;
                foreach (int optIdx in group.optionIndices)
                {
                    Choice opt = state.options[optIdx];
                    string otherTarget = null;
                    if (opt.cards != null)
                    {
                        for (int c = 0; c < opt.cards.Length; c++)
                        {
                            if (opt.cards[c] != sourceKey)
                            {
                                otherTarget = opt.cards[c];
                                break;
                            }
                        }
                    }
                    if (string.IsNullOrEmpty(otherTarget) || targetMap.ContainsKey(otherTarget))
                    {
                        allDistinctTargets = false;
                        break;
                    }
                    targetMap[otherTarget] = optIdx;
                }

                if (allDistinctTargets && targetMap.Count >= 1)
                {
                    EnterTargetMode(sourceKey, group.shortLabel, targetMap);
                    return;
                }
            }

            if (!isSupportCheerCost && group.optionIndices.Count == 1)
            {
                CloseContextMenu();
                SubmitChoice(group.optionIndices[0]);
                return;
            }

            // Otherwise (e.g. Cheer archive cost for Live Staff, or multiple Cheer cards on same host),
            // expand into explicit sub-options + Cancel right inside the menu!
            for (int i = contextMenuListRoot.childCount - 1; i >= 0; i--)
                Destroy(contextMenuListRoot.GetChild(i).gameObject);

            contextMenuTitle.text = isSupportCheerCost ? HoloLoc.T("ctx.archive_1_cheer") : group.shortLabel;
            if (isSupportCheerCost && group.optionIndices.Count > 0 &&
                string.Equals(state.options[group.optionIndices[0]].number, "hBP07-091", StringComparison.OrdinalIgnoreCase))
            {
                int fanInArchive = 0;
                if (state.human != null && state.human.archive != null)
                {
                    foreach (string aid in state.human.archive)
                    {
                        CardInfo ac;
                        if (catalog.TryGetValue(aid, out ac) &&
                            string.Equals(ac.support_subtype, "Fan", StringComparison.OrdinalIgnoreCase))
                            fanInArchive++;
                    }
                }
                if (fanInArchive == 0)
                {
                    var warnLbl = theme.CreateText("LiveStaffWarn", contextMenuListRoot,
                        HoloLoc.T("ctx.no_fan_archive"), 11.5f, HoloTheme.Hex("#B45309"),
                        FontStyles.Italic, TextAlignmentOptions.MidlineLeft, false);
                    var wle = warnLbl.gameObject.AddComponent<LayoutElement>();
                    wle.minHeight = 20f;
                    wle.preferredHeight = 20f;
                }
            }
            var seenLabels = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (int optIdx in group.optionIndices)
            {
                Choice opt = state.options[optIdx];
                string subLabel = ShortSubOptionLabel(opt);
                if (isSupportCheerCost && !seenLabels.Add(subLabel))
                    continue;
                var btn = HoloButton.Create(theme, "CtxSub_" + optIdx, contextMenuListRoot, subLabel,
                    HoloButtonKind.Neutral, 13f);
                btn.label.enableAutoSizing = true;
                btn.label.fontSizeMin = 10f;
                btn.label.fontSizeMax = 13f;
                var le = btn.gameObject.AddComponent<LayoutElement>();
                le.minHeight = 34f;
                le.preferredHeight = 34f;
                int captured = optIdx;
                btn.onClick = () =>
                {
                    CloseContextMenu();
                    SubmitChoice(captured);
                };
            }

            var cancelBtn = HoloButton.Create(theme, "CtxSub_Cancel", contextMenuListRoot, HoloLoc.T("ctx.cancel"),
                HoloButtonKind.Subtle, 12.8f);
            var cle = cancelBtn.gameObject.AddComponent<LayoutElement>();
            cle.minHeight = 30f;
            cle.preferredHeight = 30f;
            cancelBtn.onClick = CloseContextMenu;

            PositionAndShowContextMenu(eventData);
        }

        string ShortSubOptionLabel(Choice opt)
        {
            string raw = opt.label ?? "Choose";
            if (InferActionKind(opt) == "play_support" && raw.IndexOf(" · ") >= 0)
            {
                string[] parts = raw.Split(new[] { " · " }, StringSplitOptions.RemoveEmptyEntries);
                if (parts.Length >= 3)
                {
                    string zone = parts[1].Trim();
                    string cheer = parts[2].Trim();
                    int hash = cheer.IndexOf('#');
                    if (hash >= 0) cheer = cheer.Substring(0, hash).Trim();
                    if (cheer.EndsWith(" Cheer", StringComparison.OrdinalIgnoreCase))
                        cheer = cheer.Substring(0, cheer.Length - 6).Trim();
                    return HoloLoc.F("ctx.archive_cheer_zone", HoloLoc.ColorName(cheer), HoloLoc.ZoneLabel(zone));
                }
            }
            if (!string.IsNullOrEmpty(opt.number))
            {
                CardInfo ci;
                if (catalog.TryGetValue(opt.number, out ci))
                    return HoloLoc.CardDisplayName(ci, opt.number);
            }
            int arrow = raw.LastIndexOf("→");
            if (arrow >= 0 && arrow + 1 < raw.Length)
                return raw.Substring(arrow + 1).Trim();
            int dot = raw.LastIndexOf("·");
            if (dot >= 0 && dot + 1 < raw.Length)
                return raw.Substring(dot + 1).Trim();
            return raw.Length > 24 ? raw.Substring(0, 22) + "…" : raw;
        }

        void PositionAndShowContextMenu(PointerEventData eventData)
        {
            contextMenuBackdrop.SetActive(true);
            Canvas.ForceUpdateCanvases();
            LayoutRebuilder.ForceRebuildLayoutImmediate(contextMenuPanel);

            Camera evCam = (eventData != null && eventData.pressEventCamera != null) ? eventData.pressEventCamera : uiCamera;
            Vector2 localPt = Vector2.zero;
            if (eventData != null)
                RectTransformUtility.ScreenPointToLocalPointInRectangle(tableFrame, eventData.position, evCam, out localPt);

            float menuW = contextMenuPanel.rect.width > 10f ? contextMenuPanel.rect.width : 214f;
            float menuH = contextMenuPanel.rect.height > 10f ? contextMenuPanel.rect.height : 100f;
            bool isHandMenu = !string.IsNullOrEmpty(contextMenuKey) && contextMenuKey.StartsWith("hand/");
            float px = localPt.x + (isHandMenu ? 26f : 14f);
            float py = isHandMenu ? (localPt.y + menuH + 44f) : (localPt.y + 14f);
            if (px + menuW > 786f) px = localPt.x - menuW - (isHandMenu ? 26f : 14f);
            if (px < -786f) px = -786f;
            if (py - menuH < -432f) py = -432f + menuH;
            if (py > 438f) py = 438f;
            contextMenuPanel.anchoredPosition = new Vector2(px, py);
        }

        void BuildSearchModal()
        {
            // Positioned over the Widescreen Playmat (x = 266..1588) so the Left Card Preview stays 100% uncovered!
            var backdrop = theme.CreateImage("SearchModalBackdrop", tableFrame, null,
                new Color(0.04f, 0.16f, 0.30f, 0.38f), false, true);
            HoloTheme.PlaceTopLeft(backdrop.rectTransform, 266f, 62f, 1322f, 826f);
            searchModalBackdrop = backdrop.gameObject;

            var dialog = theme.CreateFrostedPanel("SearchDialog", searchModalBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(720f, 680f);

            var topBar = theme.CreateImage("SkyAccentTop", dialog, null,
                new Color(HoloTheme.SkyPrimary.r, HoloTheme.SkyPrimary.g, HoloTheme.SkyPrimary.b, 0.72f), false, false);
            HoloTheme.PlaceTopLeft(topBar.rectTransform, 22f, 10f, 676f, 3f);

            searchTitleLabel = theme.CreateText("PickerTitle", dialog, HoloLoc.T("search.title_default"), 21f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            searchTitleLabel.enableAutoSizing = true;
            searchTitleLabel.fontSizeMin = 14f;
            searchTitleLabel.fontSizeMax = 21f;
            HoloTheme.PlaceTopLeft(searchTitleLabel.rectTransform, 22f, 20f, 676f, 34f);

            searchPromptLabel = theme.CreateText("PickerPrompt", dialog, "", 13.5f, HoloTheme.InkSecondary,
                FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
            HoloTheme.PlaceTopLeft(searchPromptLabel.rectTransform, 22f, 54f, 676f, 40f);

            var viewport = HoloTheme.CreateRect("GridViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 20f, 100f, 680f, 466f);
            viewport.gameObject.AddComponent<RectMask2D>();
            viewport.gameObject.AddComponent<Image>().color = Color.clear;

            searchGridContent = HoloTheme.CreateRect("GridContent", viewport);
            searchGridContent.anchorMin = new Vector2(0f, 1f);
            searchGridContent.anchorMax = new Vector2(1f, 1f);
            searchGridContent.pivot = new Vector2(0.5f, 1f);
            searchGridContent.sizeDelta = Vector2.zero;

            var grid = searchGridContent.gameObject.AddComponent<GridLayoutGroup>();
            grid.cellSize = new Vector2(154f, 222f);
            grid.spacing = new Vector2(14f, 14f);
            grid.padding = new RectOffset(8, 8, 6, 10);
            grid.constraint = GridLayoutGroup.Constraint.FixedColumnCount;
            grid.constraintCount = 4;

            var csf = searchGridContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            var sr = viewport.gameObject.AddComponent<ScrollRect>();
            sr.viewport = viewport;
            sr.content = searchGridContent;
            sr.horizontal = false;
            sr.vertical = true;
            sr.scrollSensitivity = 42f;
            sr.movementType = ScrollRect.MovementType.Clamped;

            searchFooterRoot = HoloTheme.CreateRect("FooterControls", dialog);
            HoloTheme.PlaceTopLeft(searchFooterRoot, 22f, 576f, 676f, 54f);
            var footerLayout = searchFooterRoot.gameObject.AddComponent<HorizontalLayoutGroup>();
            footerLayout.spacing = 12f;
            footerLayout.childAlignment = TextAnchor.MiddleRight;
            footerLayout.childControlWidth = true;
            footerLayout.childControlHeight = false;
            footerLayout.childForceExpandWidth = false;

            searchHintLabel = theme.CreateText("SearchInspectHint", dialog,
                HoloLoc.T("search.hint"), 11.2f, HoloTheme.InkSecondary,
                FontStyles.Italic, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(searchHintLabel.rectTransform, 22f, 640f, 676f, 22f);

            searchModalBackdrop.SetActive(false);
        }

        void ReceiveBoard(TableState next)
        {
            CloseArtPicker();
            CloseContextMenu();
            CancelTargetMode();
            DisarmEndPhase();
            float botDelay = botSpeedMode == 2 ? 0.04f : (botSpeedMode == 1 ? 0.14f : 0.34f);
            nextBotTime = Time.realtimeSinceStartup + botDelay;
            bool hasForcedMulligan = next.boardEvents != null && Array.Exists(next.boardEvents, ev => ev.kind == "forced_mulligan");
            bool skipAnim = !hasForcedMulligan && botSpeedMode == 2 && state != null && state.botPending;
            if (!skipAnim && state != null && next.boardEvents != null && next.boardEvents.Length > 0)
            {
                pendingBoard = next;
                busy = true;
                eventIndex = 0;
                eventStart = Time.realtimeSinceStartup;
                selectedCards.Clear();
                uiDirty = true;
            }
            else
            {
                ApplyBoard(next);
            }
        }

        void ApplyBoard(TableState next)
        {
            StopHandDrag();
            state = next;
            pendingBoard = null;
            busy = false;
            attached.Clear();
            foreach (Side side in new[] { state.human, state.bot })
            {
                if (side != null && side.slots != null)
                {
                    foreach (Slot slot in side.slots)
                        attached[slot] = AttachedCheer.Read(slot, catalog);
                }
            }

            archive = "";
            renderedArchiveKey = "";
            selectedCards.Clear();
            RefreshChoices();
            uiDirty = true;

            if (!state.botPending && !state.gameOver && state.options != null &&
                state.options.Length == 1 &&
                (state.options[0].inspect || InferActionKind(state.options[0]) == "choose_penalty"))
            {
                SubmitChoice(0);
            }
        }

        void AdvancePlayback()
        {
            if (Time.realtimeSinceStartup - eventStart < EventSeconds) return;
            eventIndex += (CurrentEvent.kind == "cheer") ? CurrentCheerVolleyCount() : 1;
            if (eventIndex >= pendingBoard.boardEvents.Length)
            {
                HideEventVisuals();
                ApplyBoard(pendingBoard);
                float postDelay = botSpeedMode == 2 ? 0.04f : (botSpeedMode == 1 ? 0.08f : 0.16f);
                nextBotTime = Mathf.Max(nextBotTime, Time.realtimeSinceStartup + postDelay);
            }
            else
            {
                eventStart = Time.realtimeSinceStartup;
                uiDirty = true;
            }
        }

        string EventDescription()
        {
            var e = CurrentEvent;
            string who = e.source.StartsWith("own/") ? state.humanName : state.botName;
            string rawFrom = e.source.Contains("/") ? e.source.Split('/')[1] : e.source;
            string rawTo = e.target.Contains("/") ? e.target.Split('/')[1] : e.target;
            string from = HoloLoc.ZoneLabel(rawFrom);
            string to = HoloLoc.ZoneLabel(rawTo);
            CardInfo cardInfo;
            string cardName = (!string.IsNullOrEmpty(e.number) && catalog.TryGetValue(e.number, out cardInfo))
                ? HoloLoc.CardDisplayName(cardInfo, e.number) : "";

            switch (e.kind)
            {
                case "attack": return HoloLoc.F("ev.attack", who, e.art, from, to);
                case "effect_damage": return HoloLoc.F("ev.effect_damage", who, e.damage, to);
                case "heal": return HoloLoc.F("ev.heal", who, e.damage, to);
                case "die_roll":
                    return (e.art > 0 && e.art != e.damage)
                        ? HoloLoc.F("ev.die_roll_mod", who, e.damage, e.art)
                        : HoloLoc.F("ev.die_roll", who, e.damage);
                case "mill": return HoloLoc.F("ev.mill", who, cardName.Length > 0 ? cardName : HoloLoc.T("ev.top_card"));
                case "cheer": return HoloLoc.F("ev.cheer", who, cardName.Length > 0 ? cardName : HoloLoc.T("type.cheer"), to);
                case "draw": return e.damage > 1 ? HoloLoc.F("ev.draw_many", who, e.damage) : HoloLoc.F("ev.draw_one", who);
                case "holopower": return e.damage > 1 ? HoloLoc.F("ev.holopower_many", who, e.damage) : HoloLoc.F("ev.holopower_one", who);
                case "reveal":
                {
                    string shown = cardName.Length > 0 ? cardName : HoloLoc.T("ev.a_card");
                    return rawTo == "Hand" ? HoloLoc.F("ev.reveal_hand", who, shown) : HoloLoc.F("ev.reveal", who, shown);
                }
                case "deploy": return HoloLoc.F("ev.deploy", who, cardName.Length > 0 ? cardName : HoloLoc.T("type.holomem"), to);
                case "bloom": return HoloLoc.F("ev.bloom", who, cardName.Length > 0 ? cardName : HoloLoc.T("type.holomem"), to);
                case "support": return HoloLoc.F("ev.support", who, cardName.Length > 0 ? cardName : HoloLoc.T("type.support"));
                case "move": return HoloLoc.F("ev.move", who, from, to);
                case "swap": return HoloLoc.F("ev.swap", who, from, to);
                case "down": return HoloLoc.F("ev.down", cardName.Length > 0 ? cardName : from);
                case "forced_mulligan": return HoloLoc.F("ev.forced_mulligan", who, e.damage);
                default: return who + " · " + e.kind;
            }
        }

        bool TryGetPointInRect(RectTransform container, string key, out Vector2 localPoint)
        {
            localPoint = Vector2.zero;
            if (container == null) return false;
            RectTransform targetRt;
            if (!anchorTransforms.TryGetValue(key, out targetRt) || targetRt == null) return false;
            // Use geometric rect center (not pivot!) so top-left-pivoted docks like own/Hand resolve to their true center!
            Vector3 worldCenter = targetRt.TransformPoint(targetRt.rect.center);
            Vector2 screenPt = RectTransformUtility.WorldToScreenPoint(uiCamera, worldCenter);
            return RectTransformUtility.ScreenPointToLocalPointInRectangle(container, screenPt, uiCamera, out localPoint);
        }

        bool TryGetOverlayPoint(string key, out Vector2 localPoint)
        {
            return TryGetPointInRect(eventOverlayRoot, key, out localPoint);
        }

        void HideEventVisuals()
        {
            for (int i = 0; i < movingCheerPool.Count; i++)
                movingCheerPool[i].gameObject.SetActive(false);
            for (int i = 0; i < multiCardPool.Count; i++)
                multiCardPool[i].gameObject.SetActive(false);
            if (flyingCardRoot != null) flyingCardRoot.gameObject.SetActive(false);
            if (bloomBurstRing != null) bloomBurstRing.gameObject.SetActive(false);
            if (floatingDamagePill != null) floatingDamagePill.gameObject.SetActive(false);
            for (int i = 0; i < attackTrailDots.Count; i++)
                attackTrailDots[i].gameObject.SetActive(false);
        }

        void HideAimArc()
        {
            for (int i = 0; i < aimTrailDots.Count; i++)
                aimTrailDots[i].gameObject.SetActive(false);
        }

        void UpdateAimingArc()
        {
            if (!TargetModeActive || busy || ContextMenuOpen || PickerOpen || confirmReset || deckModalOpen || CardDetailOpen)
            {
                HideAimArc();
                return;
            }

            RectTransform arcContainer = aimArcLayer != null ? aimArcLayer : eventOverlayRoot;
            Vector2 from;
            if (!TryGetPointInRect(arcContainer, targetModeSource, out from))
            {
                HideAimArc();
                return;
            }

            Vector2 cursorPt;
            if (!RectTransformUtility.ScreenPointToLocalPointInRectangle(arcContainer, Input.mousePosition, uiCamera, out cursorPt))
            {
                HideAimArc();
                return;
            }

            // Snap smoothly to any legal target under the cursor for crisp magnetic feel;
            // if cursor is outside the playmat with a single legal target, guide cleanly to that target instead of off-board.
            bool snapped = false;
            if (targetModeTargets.Count == 1 && !arcContainer.rect.Contains(cursorPt))
            {
                foreach (string tKey in targetModeTargets.Keys)
                {
                    Vector2 tPos;
                    if (TryGetPointInRect(arcContainer, tKey, out tPos))
                    {
                        cursorPt = tPos;
                        snapped = true;
                        break;
                    }
                }
            }
            if (!snapped)
            {
                foreach (string tKey in targetModeTargets.Keys)
                {
                    Vector2 tPos;
                    if (TryGetPointInRect(arcContainer, tKey, out tPos) && (tPos - cursorPt).sqrMagnitude < 76f * 76f)
                    {
                        cursorPt = tPos;
                        snapped = true;
                        break;
                    }
                }
            }

            Vector2 mid = (from + cursorPt) * 0.5f + new Vector2(0f, 52f);
            float pulse = 0.65f + 0.35f * Mathf.Sin(Time.unscaledTime * 6f);
            Color dotCol = snapped ? HoloTheme.AuraSelected : HoloTheme.AuraEligible;
            float phaseShift = (Time.unscaledTime * 1.4f) % 1f;

            for (int i = 0; i < aimTrailDots.Count; i++)
            {
                float u = ((i / (float)aimTrailDots.Count) + phaseShift * (1f / aimTrailDots.Count)) % 1f;
                float inv = 1f - u;
                Vector2 pt = inv * inv * from + 2f * inv * u * mid + u * u * cursorPt;
                aimTrailDots[i].gameObject.SetActive(true);
                aimTrailDots[i].rectTransform.anchoredPosition = pt;
                Color c = dotCol;
                c.a = Mathf.Clamp01((0.35f + 0.65f * u) * pulse);
                aimTrailDots[i].color = c;
            }
        }

        void UpdateBoardEventVisuals()
        {
            UpdateAimingArc();

            if (pendingBoard == null || pendingBoard.boardEvents == null || eventIndex >= pendingBoard.boardEvents.Length)
            {
                HideEventVisuals();
                return;
            }

            var e = CurrentEvent;
            Vector2 from, to;
            if (!TryGetOverlayPoint(e.source, out from) || !TryGetOverlayPoint(e.target, out to))
            {
                HideEventVisuals();
                return;
            }

            float t = Mathf.Clamp01((Time.realtimeSinceStartup - eventStart) / EventSeconds);
            float ease = Mathf.SmoothStep(0f, 1f, t);

            if (e.kind == "forced_mulligan" || e.kind == "return_to_deck")
            {
                for (int i = 0; i < movingCheerPool.Count; i++) movingCheerPool[i].gameObject.SetActive(false);
                for (int i = 0; i < attackTrailDots.Count; i++) attackTrailDots[i].gameObject.SetActive(false);
                flyingCardRoot.gameObject.SetActive(false);
                bloomBurstRing.gameObject.SetActive(false);

                Sprite backSp = TableSprite("BackB");
                if (e.kind == "return_to_deck")
                {
                    // Return N cards fanned from Hand -> Deck!
                    int nCards = Mathf.Clamp(e.damage > 0 ? e.damage : 1, 1, multiCardPool.Count);
                    floatingDamagePill.gameObject.SetActive(false);
                    for (int i = 0; i < multiCardPool.Count; i++)
                    {
                        if (i >= nCards)
                        {
                            multiCardPool[i].gameObject.SetActive(false);
                            continue;
                        }
                        float stagger = i * 0.07f;
                        float u = Mathf.Clamp01((t - stagger) / Mathf.Max(0.25f, 1f - nCards * 0.07f));
                        float k = Mathf.SmoothStep(0f, 1f, u);
                        Vector2 startPt = from + new Vector2((i - (nCards - 1) * 0.5f) * 52f, 0f);
                        Vector2 pos = Vector2.Lerp(startPt, to, k);
                        pos.y += Mathf.Sin(k * Mathf.PI) * (58f + (i % 3) * 14f);
                        multiCardPool[i].gameObject.SetActive(u > 0f && u < 0.99f);
                        multiCardFaces[i].sprite = backSp;
                        multiCardPool[i].anchoredPosition = pos;
                        float sc = Mathf.Lerp(0.95f, 0.72f, k);
                        multiCardPool[i].localScale = new Vector3(sc, sc, 1f);
                        multiCardPool[i].localRotation = Quaternion.Euler(0f, 0f, Mathf.Lerp((i - (nCards - 1) * 0.5f) * -6f, 0f, k));
                    }
                    return;
                }

                // Point 13: Full 7-card Mulligan flight!
                // Phase 1 (0.00..0.44): all 7 fanned hand cards fly from Hand -> Deck.
                // Phase 2 (0.44..0.54): brief shuffle pause at Deck.
                // Phase 3 (0.54..1.00): 7 fresh cards deal in staggered fan from Deck -> Hand!
                const int handCards = 7;
                for (int i = 0; i < multiCardPool.Count; i++)
                {
                    if (i >= handCards)
                    {
                        multiCardPool[i].gameObject.SetActive(false);
                        continue;
                    }
                    float fanOffset = (i - (handCards - 1) * 0.5f) * 56f;
                    float fanTilt = (i - (handCards - 1) * 0.5f) * -4.5f;
                    multiCardFaces[i].sprite = backSp;

                    if (t < 0.44f)
                    {
                        float delay = i * 0.028f;
                        float u = Mathf.Clamp01((t - delay) / 0.24f);
                        float k = Mathf.SmoothStep(0f, 1f, u);
                        Vector2 startPt = from + new Vector2(fanOffset, -Mathf.Abs(i - 3) * 3f);
                        Vector2 pos = Vector2.Lerp(startPt, to, k);
                        pos.y += Mathf.Sin(k * Mathf.PI) * (62f + (i % 3) * 14f);
                        multiCardPool[i].gameObject.SetActive(u < 0.99f);
                        multiCardPool[i].anchoredPosition = pos;
                        float sc = Mathf.Lerp(0.92f, 0.70f, k);
                        multiCardPool[i].localScale = new Vector3(sc, sc, 1f);
                        multiCardPool[i].localRotation = Quaternion.Euler(0f, 0f, Mathf.Lerp(fanTilt, 0f, k));
                    }
                    else if (t < 0.54f)
                    {
                        // Subtle deck shuffle fan pulse at Deck
                        multiCardPool[i].gameObject.SetActive(i < 3);
                        float shuf = Mathf.Sin((t - 0.44f) * Mathf.PI * 20f + i * 1.6f) * 10f;
                        multiCardPool[i].anchoredPosition = to + new Vector2(shuf, i * 2f);
                        multiCardPool[i].localScale = new Vector3(0.76f, 0.76f, 1f);
                        multiCardPool[i].localRotation = Quaternion.Euler(0f, 0f, shuf * 0.5f);
                    }
                    else
                    {
                        float delay = 0.54f + i * 0.036f;
                        float u = Mathf.Clamp01((t - delay) / 0.24f);
                        float k = Mathf.SmoothStep(0f, 1f, u);
                        Vector2 endPt = from + new Vector2(fanOffset, -Mathf.Abs(i - 3) * 3f);
                        Vector2 pos = Vector2.Lerp(to, endPt, k);
                        pos.y += Mathf.Sin(k * Mathf.PI) * (68f + (i % 3) * 12f);
                        multiCardPool[i].gameObject.SetActive(u > 0.005f);
                        multiCardPool[i].anchoredPosition = pos;
                        float sc = Mathf.Lerp(0.70f, 0.96f, k);
                        multiCardPool[i].localScale = new Vector3(sc, sc, 1f);
                        multiCardPool[i].localRotation = Quaternion.Euler(0f, 0f, Mathf.Lerp(0f, fanTilt, k));
                    }
                }

                floatingDamagePill.gameObject.SetActive(e.art == 1);
                if (e.art == 1)
                {
                    if (floatingDamageBg != null) floatingDamageBg.color = HoloTheme.ButtonWarmFill;
                    if (floatingDamageRim != null) floatingDamageRim.color = Color.white;
                    floatingDamageText.color = Color.white;
                    string who = e.source.StartsWith("own/") ? state.humanName : state.botName;
                    floatingDamageText.text = HoloLoc.F("ev.forced_mulligan", who, e.damage);
                    floatingDamagePill.anchoredPosition = new Vector2(127f, 68f);
                }
                return;
            }

            if (e.kind == "cheer")
            {
                flyingCardRoot.gameObject.SetActive(false);
                floatingDamagePill.gameObject.SetActive(false);
                for (int i = 0; i < attackTrailDots.Count; i++) attackTrailDots[i].gameObject.SetActive(false);

                // Point 7: Play consecutive batch Cheer transfers as a snappy staggered volley!
                int volley = CurrentCheerVolleyCount();
                float elapsed = Time.realtimeSinceStartup - eventStart;
                const float singleDur = 0.36f;
                const float stagger = 0.055f;

                for (int i = 0; i < movingCheerPool.Count; i++)
                {
                    if (i >= volley)
                    {
                        movingCheerPool[i].gameObject.SetActive(false);
                        continue;
                    }
                    var ev = pendingBoard.boardEvents[eventIndex + i];
                    Vector2 cFrom, cTo;
                    if (!TryGetOverlayPoint(ev.source, out cFrom) || !TryGetOverlayPoint(ev.target, out cTo))
                    {
                        movingCheerPool[i].gameObject.SetActive(false);
                        continue;
                    }
                    float localT = (elapsed - i * stagger) / singleDur;
                    if (localT < 0f || localT > 1.12f)
                    {
                        movingCheerPool[i].gameObject.SetActive(false);
                        continue;
                    }
                    float move = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(localT));
                    Vector2 pos = Vector2.Lerp(cFrom, cTo, move);
                    pos.y += Mathf.Sin(move * Mathf.PI) * (46f + (i % 3) * 12f);

                    CardInfo cheer;
                    if (!string.IsNullOrEmpty(ev.number) && catalog.TryGetValue(ev.number, out cheer) &&
                        cheer.colors != null && cheer.colors.Length > 0)
                    {
                        movingCheerPool[i].gameObject.SetActive(true);
                        movingCheerPool[i].sprite = ColourIconSprite(cheer.colors[0]);
                        movingCheerPool[i].rectTransform.anchoredPosition = pos;
                        float pop = 1f + 0.26f * Mathf.Sin(move * Mathf.PI);
                        movingCheerPool[i].rectTransform.localScale = new Vector3(pop, pop, 1f);
                    }
                    else
                    {
                        movingCheerPool[i].gameObject.SetActive(false);
                    }
                }
                return;
            }

            if (e.kind == "draw" || e.kind == "holopower" || e.kind == "reveal" || e.kind == "deploy" || e.kind == "bloom" ||
                e.kind == "move" || e.kind == "swap" || e.kind == "support" || e.kind == "down" || e.kind == "mill")
            {
                for (int i = 0; i < movingCheerPool.Count; i++) movingCheerPool[i].gameObject.SetActive(false);
                floatingDamagePill.gameObject.SetActive(false);
                for (int i = 0; i < attackTrailDots.Count; i++) attackTrailDots[i].gameObject.SetActive(false);

                flyingCardRoot.gameObject.SetActive(true);
                bloomBurstRing.gameObject.SetActive(false);
                flyingCardFace.color = Color.white;
                flyingCardRoot.localRotation = Quaternion.identity;

                Sprite faceSp = !string.IsNullOrEmpty(e.number) ? CardSprite(e.number) : TableSprite("BackB");
                Sprite backSp = TableSprite("BackB");

                if (e.kind == "draw" || e.kind == "holopower")
                {
                    // Point 2: Clean smooth glide from Deck/Power/Archive -> Hand (or Deck -> Power pre-game!)
                    Vector2 pos = Vector2.Lerp(from, to, ease);
                    pos.y += Mathf.Sin(ease * Mathf.PI) * (e.kind == "holopower" ? 36f : 52f);
                    flyingCardRoot.anchoredPosition = pos;
                    bool ownDraw = e.kind == "draw" && e.target.StartsWith("own/") && !string.IsNullOrEmpty(e.number);
                    flyingCardFace.sprite = (ownDraw && ease >= 0.42f) ? faceSp : backSp;
                    float sc = Mathf.Lerp(0.56f, 0.84f, Mathf.Sin(ease * Mathf.PI * 0.85f));
                    flyingCardRoot.localScale = new Vector3(sc, sc, 1f);
                    flyingCardRoot.localRotation = Quaternion.Euler(0f, 0f, Mathf.Lerp(-10f, 0f, ease));
                }
                else if (e.kind == "reveal" || e.kind == "support" || e.kind == "mill")
                {
                    // Point 9: Enlarge played Support / Revealed / Milled cards boldly in the exact Center of the Playmat (~2.25x)!
                    Vector2 showcase = new Vector2(127f, 10f);
                    float peakScale = 2.25f;
                    flyingCardFace.sprite = faceSp ?? backSp;
                    if (t < 0.24f)
                    {
                        float k = Mathf.SmoothStep(0f, 1f, t / 0.24f);
                        flyingCardRoot.anchoredPosition = Vector2.Lerp(from, showcase, k);
                        float sc = Mathf.Lerp(0.75f, peakScale, k);
                        flyingCardRoot.localScale = new Vector3(sc, sc, 1f);
                    }
                    else if (t < 0.74f)
                    {
                        flyingCardRoot.anchoredPosition = showcase;
                        flyingCardRoot.localScale = new Vector3(peakScale, peakScale, 1f);
                        bloomBurstRing.gameObject.SetActive(true);
                        float pulse = 0.5f + 0.5f * Mathf.Sin((t - 0.24f) * 14f);
                        bloomBurstRing.rectTransform.localScale = new Vector3(1.18f + pulse * 0.08f, 1.18f + pulse * 0.08f, 1f);
                        Color rc = e.kind == "reveal" ? HoloTheme.AuraSelected : HoloTheme.AuraEligible;
                        rc.a = 0.48f + pulse * 0.34f;
                        bloomBurstRing.color = rc;
                    }
                    else
                    {
                        float k = Mathf.SmoothStep(0f, 1f, (t - 0.74f) / 0.26f);
                        flyingCardRoot.anchoredPosition = Vector2.Lerp(showcase, to, k);
                        float sc = Mathf.Lerp(peakScale, 0.72f, k);
                        flyingCardRoot.localScale = new Vector3(sc, sc, 1f);
                        flyingCardFace.color = new Color(1f, 1f, 1f, 1f - k * 0.35f);
                    }
                }
                else if (e.kind == "deploy" || e.kind == "bloom")
                {
                    // Point 9: Deployed & Bloomed cards also showcase big & bold in the Center (2.05x) before landing on their slot!
                    Vector2 showcase = new Vector2(127f, 10f);
                    float peakScale = e.kind == "bloom" ? 2.15f : 1.95f;
                    flyingCardFace.sprite = faceSp ?? backSp;
                    if (t < 0.26f)
                    {
                        float k = Mathf.SmoothStep(0f, 1f, t / 0.26f);
                        flyingCardRoot.anchoredPosition = Vector2.Lerp(from, showcase, k);
                        float sc = Mathf.Lerp(0.75f, peakScale, k);
                        flyingCardRoot.localScale = new Vector3(sc, sc, 1f);
                    }
                    else if (t < 0.64f)
                    {
                        flyingCardRoot.anchoredPosition = showcase;
                        flyingCardRoot.localScale = new Vector3(peakScale, peakScale, 1f);
                        if (e.kind == "bloom")
                        {
                            bloomBurstRing.gameObject.SetActive(true);
                            float pulse = 0.5f + 0.5f * Mathf.Sin((t - 0.26f) * 16f);
                            bloomBurstRing.rectTransform.localScale = new Vector3(1.15f + pulse * 0.10f, 1.15f + pulse * 0.10f, 1f);
                            Color rc = HoloTheme.AuraEligible;
                            rc.a = 0.55f + pulse * 0.35f;
                            bloomBurstRing.color = rc;
                        }
                    }
                    else
                    {
                        float k = Mathf.SmoothStep(0f, 1f, (t - 0.64f) / 0.36f);
                        flyingCardRoot.anchoredPosition = Vector2.Lerp(showcase, to, k);
                        float sc = Mathf.Lerp(peakScale, 1.04f, k);
                        flyingCardRoot.localScale = new Vector3(sc, sc, 1f);
                        if (e.kind == "bloom" && k >= 0.45f)
                        {
                            float b = Mathf.Clamp01((k - 0.45f) / 0.55f);
                            bloomBurstRing.gameObject.SetActive(true);
                            float ringScale = Mathf.Lerp(0.7f, 1.95f, b);
                            bloomBurstRing.rectTransform.localScale = new Vector3(ringScale, ringScale, 1f);
                            Color rc = Color.Lerp(HoloTheme.AuraEligible, HoloTheme.AuraSelected, b);
                            rc.a = (1f - b) * 0.92f;
                            bloomBurstRing.color = rc;
                        }
                    }
                }
                else if (e.kind == "down")
                {
                    flyingCardFace.sprite = faceSp ?? backSp;
                    if (t < 0.30f)
                    {
                        float shake = Mathf.Sin(t * 95f) * 9f;
                        flyingCardRoot.anchoredPosition = from + new Vector2(shake, 0f);
                        flyingCardRoot.localScale = Vector3.one;
                    }
                    else
                    {
                        float k = Mathf.SmoothStep(0f, 1f, (t - 0.30f) / 0.70f);
                        Vector2 pos = Vector2.Lerp(from, to, k);
                        pos.y += Mathf.Sin(k * Mathf.PI) * 32f;
                        flyingCardRoot.anchoredPosition = pos;
                        float sc = Mathf.Lerp(1.0f, 0.52f, k);
                        flyingCardRoot.localScale = new Vector3(sc, sc, 1f);
                        flyingCardRoot.localRotation = Quaternion.Euler(0f, 0f, -k * 18f);
                        flyingCardFace.color = new Color(1f, 0.85f, 0.85f, 1f - k * 0.65f);
                    }
                }
                else
                {
                    // deploy, bloom, move, swap
                    flyingCardFace.sprite = faceSp ?? backSp;
                    float moveT = e.kind == "bloom" ? Mathf.Clamp01(t / 0.68f) : t;
                    float mEase = Mathf.SmoothStep(0f, 1f, moveT);
                    Vector2 pos = Vector2.Lerp(from, to, mEase);
                    pos.y += Mathf.Sin(mEase * Mathf.PI) * 46f;
                    flyingCardRoot.anchoredPosition = pos;
                    float sc = 1.0f + 0.16f * Mathf.Sin(mEase * Mathf.PI);
                    flyingCardRoot.localScale = new Vector3(sc, sc, 1f);

                    if (e.kind == "bloom" && t >= 0.58f)
                    {
                        float b = Mathf.Clamp01((t - 0.58f) / 0.42f);
                        bloomBurstRing.gameObject.SetActive(true);
                        float ringScale = Mathf.Lerp(0.6f, 1.85f, b);
                        bloomBurstRing.rectTransform.localScale = new Vector3(ringScale, ringScale, 1f);
                        Color rc = Color.Lerp(HoloTheme.AuraEligible, HoloTheme.AuraSelected, b);
                        rc.a = (1f - b) * 0.92f;
                        bloomBurstRing.color = rc;
                    }
                }
                return;
            }

            // Non-combat floating cues: effect_damage, heal, die_roll
            if (e.kind == "effect_damage" || e.kind == "heal" || e.kind == "die_roll")
            {
                for (int i = 0; i < movingCheerPool.Count; i++) movingCheerPool[i].gameObject.SetActive(false);
                flyingCardRoot.gameObject.SetActive(false);
                for (int i = 0; i < attackTrailDots.Count; i++) attackTrailDots[i].gameObject.SetActive(false);

                floatingDamagePill.gameObject.SetActive(true);
                float rise = Mathf.SmoothStep(0f, 1f, t);
                if (e.kind == "effect_damage")
                {
                    HoloStageSlotView tgtView;
                    if (stageViews.TryGetValue(e.target, out tgtView) && t < 0.55f)
                    {
                        float shake = Mathf.Sin(t * 75f) * (1f - t / 0.55f) * 8f;
                        tgtView.SetCombatOffset(new Vector2(shake, 0f));
                    }
                    if (floatingDamageBg != null) floatingDamageBg.color = new Color(0.55f, 0.08f, 0.14f, 0.96f);
                    if (floatingDamageRim != null) floatingDamageRim.color = new Color(1f, 0.72f, 0.72f, 0.95f);
                    floatingDamageText.color = Color.white;
                    floatingDamageText.text = "−" + e.damage + " HP";
                    floatingDamagePill.anchoredPosition = to + new Vector2(0f, 14f + rise * 32f);
                }
                else if (e.kind == "heal")
                {
                    if (floatingDamageBg != null) floatingDamageBg.color = new Color(0.05f, 0.44f, 0.28f, 0.96f);
                    if (floatingDamageRim != null) floatingDamageRim.color = new Color(0.56f, 0.96f, 0.74f, 0.95f);
                    floatingDamageText.color = Color.white;
                    floatingDamageText.text = "+" + e.damage + " HP";
                    floatingDamagePill.anchoredPosition = to + new Vector2(0f, 14f + rise * 32f);
                }
                else
                {
                    if (floatingDamageBg != null) floatingDamageBg.color = HoloTheme.SkyDeep;
                    if (floatingDamageRim != null) floatingDamageRim.color = HoloTheme.AuraSelected;
                    floatingDamageText.color = HoloTheme.AuraSelected;
                    floatingDamageText.text = (e.art > 0 && e.art != e.damage)
                        ? HoloLoc.F("ev.die_pill_mod", e.damage, e.art)
                        : HoloLoc.F("ev.die_pill", e.damage);
                    floatingDamagePill.anchoredPosition = new Vector2(127f, 36f + rise * 26f);
                }
                return;
            }

            // Attack animation: source lunge + energy stream + target shake + rising damage pill
            for (int i = 0; i < movingCheerPool.Count; i++) movingCheerPool[i].gameObject.SetActive(false);
            flyingCardRoot.gameObject.SetActive(false);

            HoloStageSlotView attackerView, defenderView;
            Vector2 dir = (to - from).normalized;
            if (stageViews.TryGetValue(e.source, out attackerView) && t < 0.45f)
            {
                float lunge = Mathf.Sin(Mathf.Clamp01(t / 0.45f) * Mathf.PI) * 20f;
                attackerView.SetCombatOffset(dir * lunge);
            }

            float travel = Mathf.Clamp01((t - 0.08f) / 0.36f);
            for (int i = 0; i < attackTrailDots.Count; i++)
            {
                float f = (i + 1) / (float)(attackTrailDots.Count + 1);
                bool show = f <= travel && t < 0.72f;
                attackTrailDots[i].gameObject.SetActive(show);
                if (show)
                {
                    attackTrailDots[i].rectTransform.anchoredPosition = Vector2.Lerp(from, to, f);
                    attackTrailDots[i].color = (i % 2 == 0) ? HoloTheme.AuraSelected : HoloTheme.AuraEligible;
                }
            }

            if (t >= 0.42f)
            {
                if (stageViews.TryGetValue(e.target, out defenderView) && t < 0.72f)
                {
                    float shake = Mathf.Sin((t - 0.42f) * 80f) * (1f - (t - 0.42f) / 0.30f) * 9f;
                    defenderView.SetCombatOffset(new Vector2(shake, 0f));
                }

                floatingDamagePill.gameObject.SetActive(true);
                if (floatingDamageBg != null) floatingDamageBg.color = HoloTheme.CardStatCapsule;
                if (floatingDamageRim != null) floatingDamageRim.color = HoloTheme.AuraSelected;
                floatingDamageText.color = HoloTheme.AuraSelected;
                float rise = (t - 0.42f) / 0.58f;
                floatingDamagePill.anchoredPosition = to + new Vector2(0f, 18f + rise * 30f);
                floatingDamageText.text = "−" + e.damage + " HP";
            }
            else
            {
                floatingDamagePill.gameObject.SetActive(false);
            }
        }

        CardFocusState FocusFor(string key)
        {
            if (confirmReset || deckModalOpen || !string.IsNullOrEmpty(archive) || state == null) return CardFocusState.None;
            if (pendingBoard != null)
            {
                if (CurrentEvent.source == key) return CardFocusState.Selected;
                if (CurrentEvent.target == key) return CardFocusState.Eligible;
            }
            if (busy) return CardFocusState.None;
            if (!string.IsNullOrEmpty(dragHandKey))
                return key == dragHandKey ? CardFocusState.Selected : (HasDrop(key) ? CardFocusState.Eligible : CardFocusState.None);
            if (TargetModeActive)
            {
                if (key == targetModeSource) return CardFocusState.Selected;
                return targetModeTargets.ContainsKey(key) ? CardFocusState.Eligible : CardFocusState.None;
            }
            if (ContextMenuOpen && contextMenuKey == key)
                return CardFocusState.Selected;
            if (selectedCards.Contains(key) || (state.draftSelected != null && Array.IndexOf(state.draftSelected, key) >= 0))
                return CardFocusState.Selected;
            return availableCards.Contains(key) ? CardFocusState.Eligible : CardFocusState.None;
        }

        void RefreshChoices()
        {
            if (state == null || state.options == null)
            {
                visibleOptions = new int[0];
                availableCards.Clear();
                return;
            }
            var options = state.options;
            visibleOptions = Enumerable.Range(0, options.Length)
                .Where(i => (pickedArt == 0 || options[i].art == pickedArt) &&
                            selectedCards.All(key => options[i].cards != null && Array.IndexOf(options[i].cards, key) >= 0))
                .ToArray();

            availableCards.Clear();
            if (TargetModeActive)
            {
                availableCards.Add(targetModeSource);
                foreach (string tk in targetModeTargets.Keys) availableCards.Add(tk);
                return;
            }

            foreach (int i in visibleOptions)
            {
                if (options[i].cards != null && options[i].cards.Length > 0)
                {
                    string ak = InferActionKind(options[i]);
                    // Only glow the initiating card (e.g. Center for Baton Pass, hand card for Bloom/Support, attacker for Art),
                    // so Backstage holomems do NOT glow solely as Baton Pass / Support targets before Target Mode!
                    if (options[i].art > 0 || ak == "baton_pass" || ak == "bloom" || ak == "attach_support" || ak == "play_support")
                        availableCards.Add(options[i].cards[0]);
                    else
                        availableCards.UnionWith(options[i].cards);
                }
            }
        }

        void CloseArtPicker()
        {
            artSource = null;
            pickedArt = 0;
        }

        void ClearCardFocus()
        {
            CancelTargetMode();
            uiDirty = true;
        }

        bool CanDismissSelection()
        {
            if (busy || confirmReset || state == null || state.options == null) return false;
            return TargetModeActive || selectedCards.Count > 0 || artSource != null ||
                   Array.Exists(state.options, option => option.cancelSelection);
        }

        void DismissSelection()
        {
            if (TargetModeActive || selectedCards.Count > 0 || artSource != null)
            {
                CancelTargetMode();
                uiDirty = true;
                return;
            }
            int cancel = Array.FindIndex(state.options, option => option.cancelSelection);
            if (cancel >= 0) SubmitChoice(cancel);
        }

        void SubmitChoice(int index)
        {
            if (busy || confirmReset || state == null || state.options == null || index < 0 || index >= state.options.Length)
                return;
            CloseContextMenu();
            CancelTargetMode();
            DisarmEndPhase();
            Send("{\"cmd\":\"choose\",\"version\":" + state.version + ",\"index\":" + index + "}");
        }

        void RightClickCardInspect(string key, PointerEventData eventData)
        {
            if (state == null || confirmReset || deckModalOpen || PickerOpen || CheerTransferOpen || CardDetailOpen || !string.IsNullOrEmpty(archive)) return;
            CloseContextMenu();
            if (key.StartsWith("own/") || key.StartsWith("opponent/"))
            {
                string cid;
                Slot sl;
                bool isOwn;
                string zn;
                if (TryResolveStageKeyInfo(key, out cid, out sl, out isOwn, out zn))
                    OpenCardDetailModal(key);
                return;
            }
            string cardId = CardIdForKey(key);
            if (!string.IsNullOrEmpty(cardId))
                OpenCardDetailModal("", cardId);
        }

        void ClickHandCard(string key, PointerEventData eventData)
        {
            if (state == null || confirmReset || deckModalOpen || PickerOpen || CheerTransferOpen || CardDetailOpen || !string.IsNullOrEmpty(archive)) return;

            bool canAct = !busy && !state.botPending && !state.gameOver;
            if (canAct)
            {
                DisarmEndPhase();

                // In Target Mode, clicking a legal hand target executes immediately; clicking source cancels.
                if (TargetModeActive)
                {
                    int targetOpt;
                    if (targetModeTargets.TryGetValue(key, out targetOpt))
                    {
                        SubmitChoice(targetOpt);
                        return;
                    }
                    CancelTargetMode();
                    uiDirty = true;
                    return;
                }

                // Direct 1-click for mulligan penalty card return picks
                if (state.options != null)
                {
                    int directPick = Array.FindIndex(state.options,
                        o => InferActionKind(o) == "pick" && o.cards != null && o.cards.Length == 1 && o.cards[0] == key);
                    if (directPick >= 0)
                    {
                        SubmitChoice(directPick);
                        return;
                    }
                }

                // Smart TCG Standard: Left-click opens the Action Menu if playable; otherwise opens Card Detail Modal!
                var groups = BuildGroupedCardActions(key);
                if (groups.Count > 0)
                {
                    OpenCardContextMenuInternal(key, eventData, false);
                    return;
                }
            }

            string detailCard = CardIdForKey(key);
            if (!string.IsNullOrEmpty(detailCard))
                OpenCardDetailModal("", detailCard);
        }

        void ClickStageCard(string key, PointerEventData eventData)
        {
            if (state == null || confirmReset || deckModalOpen || PickerOpen || CheerTransferOpen || CardDetailOpen || !string.IsNullOrEmpty(archive)) return;

            // Allow clicking any occupied face-up stage card or Oshi to inspect details + attachments even during bot turn or game over!
            if (busy || state.botPending || state.gameOver)
            {
                string cid;
                Slot sl;
                bool isOwn;
                string zn;
                if (TryResolveStageKeyInfo(key, out cid, out sl, out isOwn, out zn))
                    OpenCardDetailModal(key);
                return;
            }

            DisarmEndPhase();

            // 1) Target Mode: Left-click glowing target -> execute immediately!
            if (TargetModeActive)
            {
                int targetOpt;
                if (targetModeTargets.TryGetValue(key, out targetOpt))
                {
                    SubmitChoice(targetOpt);
                    return;
                }
                if (key == targetModeSource)
                {
                    CancelTargetMode();
                    uiDirty = true;
                    return;
                }
                CancelTargetMode();
            }

            // 2) Revealed Cheer recipient OR forced single-target effect choice (e.g. 1st Mococo 20-dmg Bloom,
            //    Donut Shop 20-dmg ping, Mococo 2nd unrest, Enemy swap, Promote Center): direct 1-click execution!
            if (state.options != null)
            {
                bool hasPhaseEnd = Array.Exists(state.options, o => !string.IsNullOrEmpty(o.phaseEnd));
                if (!string.IsNullOrEmpty(state.revealedCheer) || !hasPhaseEnd)
                {
                    // Deduplicate identical card choices (e.g., 2 Red Cheers in Archive for hBP08-055 targeting same Holomem)
                    var distinctKeys = new HashSet<string>();
                    int matchIdx = -1;
                    for (int i = 0; i < state.options.Length; i++)
                    {
                        var o = state.options[i];
                        if (o.cards != null && o.cards.Length == 1 && o.cards[0] == key)
                        {
                            string sig = InferActionKind(o) + "|" + (o.number ?? "");
                            if (distinctKeys.Add(sig)) matchIdx = i;
                        }
                    }
                    if (distinctKeys.Count == 1 && matchIdx >= 0)
                    {
                        SubmitChoice(matchIdx);
                        return;
                    }
                }
            }

            // 3) Smart TCG Standard: Left-click opens the Action Menu on playable cards;
            //    on opponent/inactive cards, Left-click opens the Card Detail Modal directly!
            //    (Right-click on ANY card always opens the Card Detail Modal immediately.)
            var groups = BuildGroupedCardActions(key);
            if (groups.Count > 0)
            {
                OpenCardContextMenuInternal(key, eventData, false);
                return;
            }

            string detailCid;
            Slot detailSlot;
            bool detailOwn;
            string detailZone;
            if (TryResolveStageKeyInfo(key, out detailCid, out detailSlot, out detailOwn, out detailZone))
                OpenCardDetailModal(key);
        }

        CardInfo AttackerCard(string attackerKey)
        {
            if (string.IsNullOrEmpty(attackerKey) || !attackerKey.StartsWith("own/")) return null;
            string zone = attackerKey.Substring(4);
            Slot slot = state.human.slots != null ? state.human.slots.FirstOrDefault(s => s.zone == zone) : null;
            CardInfo info;
            return (slot != null && !string.IsNullOrEmpty(slot.number) && catalog.TryGetValue(slot.number, out info)) ? info : null;
        }

        bool HasDrop(string zoneKey)
        {
            return !string.IsNullOrEmpty(dragHandKey) && state != null && state.drops != null &&
                   state.drops.Any(d => d.hand == dragHandKey && d.zone == zoneKey);
        }

        void BeginHandDrag(string handKey, PointerEventData eventData)
        {
            if (busy || confirmReset || deckModalOpen || PickerOpen || !string.IsNullOrEmpty(archive) || state == null) return;
            CloseContextMenu();
            CancelTargetMode();
            DisarmEndPhase();
            dragHandKey = handKey;
            int idx;
            if (int.TryParse(handKey.Substring(5), out idx) && state.human.hand != null && idx >= 0 && idx < state.human.hand.Length)
            {
                dragGhostImage.sprite = CardSprite(state.human.hand[idx]);
                dragGhostRoot.gameObject.SetActive(true);
                UpdateHandDrag(eventData);
            }
            uiDirty = true;
        }

        void UpdateHandDrag(PointerEventData eventData)
        {
            if (string.IsNullOrEmpty(dragHandKey) || !dragGhostRoot.gameObject.activeSelf) return;
            Camera evCam = eventData.pressEventCamera != null ? eventData.pressEventCamera : uiCamera;
            Vector2 localPt;
            if (RectTransformUtility.ScreenPointToLocalPointInRectangle(eventOverlayRoot, eventData.position, evCam, out localPt))
                dragGhostRoot.anchoredPosition = localPt;
        }

        static bool ContainsScreenPointWithMargin(RectTransform rt, Vector2 screenPoint, Camera cam, float marginPx)
        {
            Vector2 localPt;
            if (!RectTransformUtility.ScreenPointToLocalPointInRectangle(rt, screenPoint, cam, out localPt))
                return false;
            Rect r = rt.rect;
            r.xMin -= marginPx;
            r.xMax += marginPx;
            r.yMin -= marginPx;
            r.yMax += marginPx;
            return r.Contains(localPt);
        }

        void EndHandDrag(string handKey, PointerEventData eventData)
        {
            if (string.IsNullOrEmpty(dragHandKey)) return;
            string activeHand = dragHandKey;
            StopHandDrag();

            if (state != null && state.drops != null)
            {
                Camera evCam = eventData.pressEventCamera != null ? eventData.pressEventCamera : uiCamera;
                int dropIdx = -1;
                float bestDistSq = float.MaxValue;

                for (int i = 0; i < state.drops.Length; i++)
                {
                    var d = state.drops[i];
                    if (d.hand != activeHand) continue;

                    if (d.zone == "own/Playmat")
                    {
                        if (playmatWell != null &&
                            RectTransformUtility.RectangleContainsScreenPoint(playmatWell, eventData.position, evCam))
                        {
                            dropIdx = i;
                            break;
                        }
                        continue;
                    }

                    HoloStageSlotView targetSlot;
                    if (!stageViews.TryGetValue(d.zone, out targetSlot)) continue;
                    if (!ContainsScreenPointWithMargin(targetSlot.root, eventData.position, evCam, 20f)) continue;

                    Vector2 localPt;
                    if (RectTransformUtility.ScreenPointToLocalPointInRectangle(targetSlot.root, eventData.position, evCam, out localPt))
                    {
                        float distSq = localPt.sqrMagnitude;
                        if (distSq < bestDistSq)
                        {
                            bestDistSq = distSq;
                            dropIdx = i;
                        }
                    }
                }

                if (dropIdx >= 0)
                {
                    Send("{\"cmd\":\"drop\",\"version\":" + state.version + ",\"index\":" + dropIdx + "}");
                    return;
                }
            }
            uiDirty = true;
        }

        void StopHandDrag()
        {
            dragHandKey = null;
            if (dragGhostRoot != null) dragGhostRoot.gameObject.SetActive(false);
        }

        string ShortGlobalLabel(Choice opt)
        {
            string raw = opt.label ?? HoloLoc.T("ctx.select");
            if (opt.cancelSelection) return HoloLoc.T("global.cancel");
            if (opt.actionKind == "finish_back" || raw.StartsWith("Finish placing Back")) return HoloLoc.T("global.finish_setup");
            if (opt.actionKind == "finish" || raw.StartsWith("Confirm selection")) return HoloLoc.T("global.confirm");
            if (raw.StartsWith("Keep opening hand")) return HoloLoc.T("global.keep_hand");
            if (raw.StartsWith("Redraw opening hand")) return HoloLoc.T("global.mulligan");
            if (raw.StartsWith("Cancel selection")) return HoloLoc.T("global.cancel");
            if (opt.actionKind == "pick" && !string.IsNullOrEmpty(opt.number))
            {
                CardInfo ci;
                if (catalog.TryGetValue(opt.number, out ci))
                    return HoloLoc.CardDisplayName(ci, opt.number);
            }
            if (raw.StartsWith("Select ") && raw.Contains("Cheer"))
            {
                int p = raw.IndexOf('(');
                if (p > 7) return raw.Substring(7, p - 7).Trim();
            }
            return raw;
        }

        void RefreshMidlineActionBar()
        {
            // Clean previous contextual buttons (preserve Shadow & GlassSurface which have ignoreLayout = true)
            for (int i = midlineActionRow.childCount - 1; i >= 0; i--)
            {
                var ch = midlineActionRow.GetChild(i);
                if (ch.name == "Shadow" || ch.name == "GlassSurface") continue;
                Destroy(ch.gameObject);
            }

            if (state == null)
            {
                midlineActionBar.gameObject.SetActive(false);
                if (endPhaseButton != null) endPhaseButton.gameObject.SetActive(false);
                return;
            }

            // 1) Round Textured End Phase Medallion orb (far-right midline corridor, 2-click misclick guard)
            int phaseEndIdx = state.options != null
                ? Array.FindIndex(state.options, o => !string.IsNullOrEmpty(o.phaseEnd))
                : -1;
            bool showEndBtn = phaseEndIdx >= 0 && !busy && !state.botPending && !state.gameOver &&
                              !PickerOpen && !CheerTransferOpen && !confirmReset && !deckModalOpen && !CardDetailOpen && string.IsNullOrEmpty(archive);
            if (endPhaseButton != null)
            {
                endPhaseButton.gameObject.SetActive(showEndBtn);
                if (showEndBtn)
                {
                    bool isMainEnd = state.options[phaseEndIdx].phaseEnd == "end_main";
                    bool hasRemainingActions = isMainEnd
                        ? (state.options.Length > 1)
                        : state.options.Any(o => o.art > 0);
                    // Point 6: Cancel double confirmation on Main step (1-click direct End Main -> Perf!)
                    bool guardThis = !isMainEnd && hasRemainingActions;
                    string idleTxt = isMainEnd ? HoloLoc.T("midline.end_main") : HoloLoc.T("midline.end_perf");
                    bool armedNow = endPhaseArmed && guardThis;
                    endPhaseButton.SetText(armedNow ? HoloLoc.T("midline.confirm_end") : idleTxt);
                    endPhaseButton.SetKind(armedNow ? HoloButtonKind.ConfirmDanger : HoloButtonKind.WarmAction);
                    int capturedEnd = phaseEndIdx;
                    endPhaseButton.onClick = () =>
                    {
                        CloseContextMenu();
                        CancelTargetMode();
                        if (guardThis && !endPhaseArmed)
                        {
                            endPhaseArmed = true;
                            endPhaseArmExpire = Time.realtimeSinceStartup + 3.0f;
                            uiDirty = true;
                            return;
                        }
                        DisarmEndPhase();
                        SubmitChoice(capturedEnd);
                    };
                }
            }

            bool blocked = busy || state.botPending || PickerOpen || CheerTransferOpen || confirmReset || deckModalOpen || CardDetailOpen || !string.IsNullOrEmpty(archive);
            if (blocked)
            {
                midlineActionBar.gameObject.SetActive(false);
                return;
            }

            int addedCount = 0;

            // 2) Game Over -> Play Again (Fresh Seed) + Main Menu + Rematch Options centered cleanly on midline
            if (state.gameOver)
            {
                midlineActionBar.pivot = new Vector2(0.5f, 0.5f);
                midlineActionBar.anchoredPosition = new Vector2(927f, -456f);

                string freshTxt = HoloLoc.T("menu.play_again_fresh");
                var freshBtn = HoloButton.Create(theme, "MidFreshBtn", midlineActionRow, freshTxt,
                    HoloButtonKind.PrimarySky, 13.5f);
                freshBtn.label.enableAutoSizing = true;
                freshBtn.label.fontSizeMin = 10f;
                freshBtn.label.fontSizeMax = 13.5f;
                var fle = freshBtn.gameObject.AddComponent<LayoutElement>();
                fle.minWidth = Mathf.Clamp(HoloLoc.EstimateTextWidth(freshTxt, 13.5f) + 38f, 150f, 230f);
                fle.minHeight = 36f;
                fle.preferredHeight = 36f;
                freshBtn.onClick = () => Connect(GenerateFreshSeed());
                addedCount++;

                string menuTxt = HoloLoc.T("menu.back_to_menu");
                var menuBtn = HoloButton.Create(theme, "MidMenuBtn", midlineActionRow, menuTxt,
                    HoloButtonKind.WarmAction, 13.5f);
                menuBtn.label.enableAutoSizing = true;
                menuBtn.label.fontSizeMin = 10f;
                menuBtn.label.fontSizeMax = 13.5f;
                var mle = menuBtn.gameObject.AddComponent<LayoutElement>();
                mle.minWidth = Mathf.Clamp(HoloLoc.EstimateTextWidth(menuTxt, 13.5f) + 38f, 124f, 190f);
                mle.minHeight = 36f;
                mle.preferredHeight = 36f;
                menuBtn.onClick = OpenMainMenu;
                addedCount++;

                string remTxt = HoloLoc.T("midline.rematch_options");
                var rematchBtn = HoloButton.Create(theme, "MidRematchBtn", midlineActionRow, remTxt,
                    HoloButtonKind.Neutral, 13.5f);
                rematchBtn.label.enableAutoSizing = true;
                rematchBtn.label.fontSizeMin = 10f;
                rematchBtn.label.fontSizeMax = 13.5f;
                var le = rematchBtn.gameObject.AddComponent<LayoutElement>();
                le.minWidth = Mathf.Clamp(HoloLoc.EstimateTextWidth(remTxt, 13.5f) + 38f, 140f, 210f);
                le.minHeight = 36f;
                le.preferredHeight = 36f;
                rematchBtn.onClick = () => { confirmReset = true; uiDirty = true; };
                addedCount++;
            }
            // 3) Target Mode -> compact Cancel pill docked cleanly ON the midline beside MidStatusPill (zero overlap with Center!)
            else if (TargetModeActive)
            {
                midlineActionBar.pivot = new Vector2(0f, 0.5f);
                midlineActionBar.anchoredPosition = new Vector2(1126f, -456f);
                var cancelBtn = HoloButton.Create(theme, "CancelTargetBtn", midlineActionRow, HoloLoc.T("midline.cancel_esc"),
                    HoloButtonKind.Neutral, 12.5f);
                var le = cancelBtn.gameObject.AddComponent<LayoutElement>();
                le.minWidth = 116f;
                le.preferredWidth = 116f;
                le.minHeight = 32f;
                le.preferredHeight = 32f;
                cancelBtn.onClick = () => { CancelTargetMode(); uiDirty = true; };
                addedCount++;
            }
            // 4) Cardless global decisions (Mulligan, First/Second, Finish Setup, Roll, Stay, Cheer cost picks, Cancel)
            else if (state.options != null)
            {
                bool hasBanner = !string.IsNullOrEmpty(state.effectBannerText);
                midlineActionBar.pivot = hasBanner ? new Vector2(0f, 0.5f) : new Vector2(0.5f, 0.5f);
                midlineActionBar.anchoredPosition = hasBanner ? new Vector2(1086f, -450f) : new Vector2(927f, -450f);
                var cardless = Enumerable.Range(0, state.options.Length)
                    .Where(i => string.IsNullOrEmpty(state.options[i].phaseEnd) &&
                                (state.options[i].cards == null || state.options[i].cards.Length == 0))
                    .ToList();

                // Optional 1-target self-cost effects (e.g. Mio mill top 1/2, Raden archive 1/3 HP, Hatotaurus bounce):
                // surface a crisp primary Confirm button right next to Skip on the midline (stage card still glows & works!).
                string selfConfirmLabel = null;
                int selfConfirmIdx = -1;
                if (cardless.Count == 1 && state.options.Length == 2)
                {
                    int skipIdx = cardless[0];
                    int otherIdx = skipIdx == 0 ? 1 : 0;
                    Choice otherOpt = state.options[otherIdx];
                    Choice skipOpt = state.options[skipIdx];
                    bool isSkipOpt = skipOpt.cards == null || skipOpt.cards.Length == 0;
                    if (InferActionKind(otherOpt) == "green_target" && isSkipOpt &&
                        otherOpt.cards != null && otherOpt.cards.Length == 1 &&
                        otherOpt.cards[0].StartsWith("own/", StringComparison.Ordinal))
                    {
                        selfConfirmIdx = otherIdx;
                        string bCard = state.effectBannerCard ?? "";
                        string bTxt = state.effectBannerText ?? "";
                        if (string.Equals(bCard, "hBP10-052", StringComparison.OrdinalIgnoreCase)) selfConfirmLabel = HoloLoc.T("global.archive_3_hp");
                        else if (string.Equals(bCard, "hBP10-051", StringComparison.OrdinalIgnoreCase))
                            selfConfirmLabel = (bTxt.IndexOf("2nd", StringComparison.OrdinalIgnoreCase) >= 0 || bTxt.IndexOf("2枚目") >= 0 || bTxt.IndexOf("第 2 張") >= 0)
                                ? HoloLoc.T("global.archive_2nd_hp") : HoloLoc.T("global.archive_1_hp");
                        else if (string.Equals(bCard, "hBP10-046", StringComparison.OrdinalIgnoreCase) || string.Equals(bCard, "hBP10-048", StringComparison.OrdinalIgnoreCase))
                            selfConfirmLabel = HoloLoc.T("global.archive_1_hp");
                        else if (string.Equals(bCard, "hBP09-035", StringComparison.OrdinalIgnoreCase)) selfConfirmLabel = HoloLoc.T("global.mill_top_2");
                        else if (string.Equals(bCard, "hBP09-033", StringComparison.OrdinalIgnoreCase) || string.Equals(bCard, "hBP07-028", StringComparison.OrdinalIgnoreCase))
                            selfConfirmLabel = HoloLoc.T("global.mill_top_1");
                        else if (string.Equals(bCard, "hBP07-106", StringComparison.OrdinalIgnoreCase)) selfConfirmLabel = HoloLoc.T("global.return_hatotaurus");
                        else if (string.Equals(bCard, "hSD12-013", StringComparison.OrdinalIgnoreCase) || string.Equals(bCard, "hSD12-014", StringComparison.OrdinalIgnoreCase))
                            selfConfirmLabel = null;
                        else selfConfirmLabel = HoloLoc.T("global.confirm");
                        if (selfConfirmLabel != null) cardless.Insert(0, selfConfirmIdx);
                    }
                }

                for (int c = 0; c < cardless.Count; c++)
                {
                    int idx = cardless[c];
                    Choice opt = state.options[idx];
                    string shortLbl = (idx == selfConfirmIdx && selfConfirmLabel != null) ? selfConfirmLabel : ShortGlobalLabel(opt);
                    HoloButtonKind kind = opt.cancelSelection ? HoloButtonKind.Subtle :
                        (c == 0 && !opt.cancelSelection ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral);

                    Sprite icon = null;
                    if (!string.IsNullOrEmpty(opt.number))
                    {
                        CardInfo ci;
                        if (catalog.TryGetValue(opt.number, out ci) && ci.colors != null && ci.colors.Length > 0)
                            icon = ColourIconSprite(ci.colors[0]);
                    }

                    var btn = HoloButton.Create(theme, "GlobalOpt_" + idx, midlineActionRow, shortLbl, kind, 13.5f, icon);
                    btn.label.enableAutoSizing = true;
                    btn.label.fontSizeMin = 10f;
                    btn.label.fontSizeMax = 13.5f;
                    float w = Mathf.Clamp(HoloLoc.EstimateTextWidth(shortLbl, 13.5f) + (icon != null ? 68f : 38f), 112f, 250f);
                    var le = btn.gameObject.AddComponent<LayoutElement>();
                    le.minWidth = w;
                    le.preferredWidth = w;
                    le.minHeight = 32f;
                    le.preferredHeight = 32f;

                    string previewNum = opt.number;
                    if (!string.IsNullOrEmpty(previewNum))
                        btn.onHoverEnter = () => MarkCardHoverEnter(previewNum);
                    int captured = idx;
                    btn.onClick = () => SubmitChoice(captured);
                    addedCount++;
                }
            }

            midlineActionBar.gameObject.SetActive(addedCount > 0);
            if (midStatusPillObj != null && addedCount > 0 && !TargetModeActive && string.IsNullOrEmpty(state.effectBannerText))
                midStatusPillObj.SetActive(false);
            if (addedCount > 0)
            {
                Canvas.ForceUpdateCanvases();
                LayoutRebuilder.ForceRebuildLayoutImmediate(midlineActionBar);
            }
        }

        void RefreshSearchModal()
        {
            bool wasOpen = searchModalBackdrop.activeSelf;
            // Keep an already-open picker visible during the brief stdio round-trip (busy && pendingBoard == null)
            // so multi-click modals like Lamy's look-and-order NEVER hide/re-show and flash on every click!
            bool open = PickerOpen && pendingBoard == null && !confirmReset && !deckModalOpen && (!busy || wasOpen);
            searchModalBackdrop.SetActive(open);
            if (!open)
            {
                if (wasOpen) ClearStaleCardHover();
                return;
            }
            if (busy && wasOpen)
                return;

            bool draft = state.picker == "take" || state.picker == "bottom";
            bool bottom = state.picker == "bottom";
            var options = state.options ?? new Choice[0];

            var cardOptionIndices = Enumerable.Range(0, options.Length)
                .Where(i => !string.IsNullOrEmpty(options[i].number)).ToArray();
            var controlIndices = Enumerable.Range(0, options.Length)
                .Where(i => string.IsNullOrEmpty(options[i].number)).ToArray();

            // Build display items: keep exact slots for draft/bottom pickers; deduplicate identical deck-search copies with ×N badges!
            var displayCards = new List<string>();
            var displayOptIdx = new List<int>();
            var displayCounts = new List<int>();
            if (draft)
            {
                string[] inspected = state.inspected ?? new string[0];
                for (int i = 0; i < inspected.Length; i++)
                {
                    string key = "inspected/" + i;
                    int optIdx = Array.FindIndex(options, o => o.cards != null && Array.IndexOf(o.cards, key) >= 0);
                    displayCards.Add(inspected[i]);
                    displayOptIdx.Add(optIdx);
                    displayCounts.Add(1);
                }
            }
            else if (state.picker == "look_power" && state.inspected != null && state.inspected.Length > 0)
            {
                // Show ALL Holo Power cards (eligible cards highlighted first, non-eligible cards dimmed for full hOCG info!)
                var optByCid = new Dictionary<string, int>(StringComparer.Ordinal);
                foreach (int oi in cardOptionIndices)
                {
                    string ocid = options[oi].number;
                    if (!optByCid.ContainsKey(ocid)) optByCid[ocid] = oi;
                }
                var eligMap = new Dictionary<string, int>(StringComparer.Ordinal);
                var eligOrder = new List<string>();
                var dimMap = new Dictionary<string, int>(StringComparer.Ordinal);
                var dimOrder = new List<string>();
                foreach (string cid in state.inspected)
                {
                    if (optByCid.ContainsKey(cid))
                    {
                        if (!eligMap.ContainsKey(cid)) { eligMap[cid] = 0; eligOrder.Add(cid); }
                        eligMap[cid]++;
                    }
                    else
                    {
                        if (!dimMap.ContainsKey(cid)) { dimMap[cid] = 0; dimOrder.Add(cid); }
                        dimMap[cid]++;
                    }
                }
                foreach (string cid in eligOrder)
                {
                    displayCards.Add(cid);
                    displayOptIdx.Add(optByCid[cid]);
                    displayCounts.Add(eligMap[cid]);
                }
                foreach (string cid in dimOrder)
                {
                    displayCards.Add(cid);
                    displayOptIdx.Add(-1);
                    displayCounts.Add(dimMap[cid]);
                }
            }
            else
            {
                var seenMap = new Dictionary<string, int>(StringComparer.Ordinal);
                foreach (int oi in cardOptionIndices)
                {
                    string cid = options[oi].number;
                    string dedupKey = cid + "|" + (options[oi].label ?? "");
                    int slotIdx;
                    if (seenMap.TryGetValue(dedupKey, out slotIdx))
                    {
                        displayCounts[slotIdx] = displayCounts[slotIdx] + 1;
                    }
                    else
                    {
                        seenMap[dedupKey] = displayCards.Count;
                        displayCards.Add(cid);
                        displayOptIdx.Add(oi);
                        displayCounts.Add(1);
                    }
                }
                // Sort deck search options cleanly by TCG order (Debut -> 1st -> 2nd -> Support, then HP)
                if (state.picker == "search" && displayCards.Count > 1)
                {
                    var orderIdx = Enumerable.Range(0, displayCards.Count).ToList();
                    orderIdx.Sort((a, b) =>
                    {
                        CardInfo ia, ib;
                        catalog.TryGetValue(displayCards[a], out ia);
                        catalog.TryGetValue(displayCards[b], out ib);
                        int ra = SearchSortRank(ia);
                        int rb = SearchSortRank(ib);
                        if (ra != rb) return ra.CompareTo(rb);
                        int hpa = ia != null ? ia.hp : 0;
                        int hpb = ib != null ? ib.hp : 0;
                        if (hpa != hpb) return hpa.CompareTo(hpb);
                        return string.CompareOrdinal(displayCards[a], displayCards[b]);
                    });
                    var sortedCards = new List<string>(displayCards.Count);
                    var sortedOpts = new List<int>(displayCards.Count);
                    var sortedCnts = new List<int>(displayCards.Count);
                    foreach (int idxS in orderIdx)
                    {
                        sortedCards.Add(displayCards[idxS]);
                        sortedOpts.Add(displayOptIdx[idxS]);
                        sortedCnts.Add(displayCounts[idxS]);
                    }
                    displayCards = sortedCards;
                    displayOptIdx = sortedOpts;
                    displayCounts = sortedCnts;
                }
            }

            // Detect distinct card IDs sharing a display name so multi-variant searches show Bloom Level / HP cleanly
            // without adding redundant suffixes to duplicate copies of the exact same card ID (e.g. Normal PC ×2).
            var nameIds = new Dictionary<string, HashSet<string>>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < displayCards.Count; i++)
            {
                CardInfo ni;
                string nm = catalog.TryGetValue(displayCards[i], out ni) ? HoloLoc.CardDisplayName(ni, displayCards[i]) : HoloLoc.T("ev.a_card");
                HashSet<string> ids;
                if (!nameIds.TryGetValue(nm, out ids))
                {
                    ids = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    nameIds[nm] = ids;
                }
                ids.Add(displayCards[i]);
            }

            searchTitleLabel.text = string.IsNullOrEmpty(state.pickerTitle) ? HoloLoc.T("search.title_default") : state.pickerTitle;
            searchPromptLabel.text = draft
                ? (!string.IsNullOrEmpty(state.prompt) ? state.prompt : (bottom ? HoloLoc.T("search.bottom_default") : ""))
                : (!string.IsNullOrEmpty(state.effectBannerText) ? state.effectBannerText
                   : (state.picker == "replace_power" ? HoloLoc.T("search.replace_power_default") : state.prompt));

            for (int i = searchGridContent.childCount - 1; i >= 0; i--)
            {
                var ch = searchGridContent.GetChild(i);
                ch.SetParent(null, false);
                Destroy(ch.gameObject);
            }

            for (int i = 0; i < displayCards.Count; i++)
            {
                string cid = displayCards[i];
                string key = "inspected/" + i;
                int optionIdx = displayOptIdx[i];
                int copyCount = displayCounts[i];
                int order = bottom && state.pickOrder != null ? Array.IndexOf(state.pickOrder, i) : -1;
                bool picked = draft && state.draftSelected != null && Array.IndexOf(state.draftSelected, key) >= 0;

                var cell = HoloTheme.CreateRect("SearchCard_" + i, searchGridContent);
                Color frameColor = picked ? HoloTheme.AuraSelected :
                    (optionIdx >= 0 ? HoloTheme.SkyPrimary : new Color(0.65f, 0.80f, 0.92f, 0.45f));

                var frame = theme.CreateImage("Frame", cell, theme.RoundedBox, frameColor, true, true);
                HoloTheme.Stretch(frame.rectTransform);

                var inner = theme.CreateImage("Inner", cell, theme.RoundedBox,
                    new Color(0.97f, 0.99f, 1f, 0.95f), true, false);
                HoloTheme.Stretch(inner.rectTransform, 3f, 30f, 3f, 3f);

                var art = theme.CreateImage("CardFace", inner.transform, CardSprite(cid),
                    optionIdx >= 0 || picked ? Color.white : new Color(0.75f, 0.82f, 0.88f, 0.55f), false, false);
                art.preserveAspect = true;
                HoloTheme.Stretch(art.rectTransform, 3f, 3f, 3f, 3f);

                if (copyCount > 1)
                {
                    // Dock copy badge on top-left so printed HP in the top-right corner of Holomem cards is never covered!
                    var cntPill = theme.CreateImage("CopyBadge", cell, theme.ButtonCapsule,
                        optionIdx >= 0 ? HoloTheme.SkyPrimary : HoloTheme.Hex("#64748B"), true, false);
                    HoloTheme.PlaceTopLeft(cntPill.rectTransform, 7f, 7f, 36f, 22f);
                    var cntTxt = theme.CreateText("Txt", cntPill.transform, "×" + copyCount, 11.5f, Color.white,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    HoloTheme.Stretch(cntTxt.rectTransform, 2f, 0f, 2f, 0f);
                }

                CardInfo cInfo;
                string cardName = catalog.TryGetValue(cid, out cInfo) ? HoloLoc.CardDisplayName(cInfo, cid) : HoloLoc.T("ev.a_card");
                string displayCaption = cardName;
                if (cInfo != null && nameIds.ContainsKey(cardName) && nameIds[cardName].Count > 1)
                {
                    string lastSeg = cInfo.card_id.Split('-').Last();
                    if (!string.IsNullOrEmpty(cInfo.bloom_level))
                    {
                        if (nameIds.Count > 1)
                        {
                            string shortName = cardName;
                            int dotSep = shortName.IndexOf('·');
                            if (dotSep > 0) shortName = shortName.Substring(0, dotSep).Trim();
                            else
                            {
                                int spSep = shortName.IndexOf(' ');
                                if (spSep > 0 && shortName.Length > 10) shortName = shortName.Substring(0, spSep).Trim();
                            }
                            displayCaption = shortName + (cInfo.hp > 0 ? (" " + cInfo.hp) : "") + " (" + lastSeg + ")";
                        }
                        else
                        {
                            string bl = FormatBloomLevel(cInfo.bloom_level) + (cInfo.is_buzz ? " Buzz" : "");
                            displayCaption = bl + (cInfo.hp > 0 ? (" · HP " + cInfo.hp) : "") + " (" + lastSeg + ")";
                        }
                    }
                    else
                    {
                        displayCaption = cardName + " (" + lastSeg + ")";
                    }
                }
                bool isTopOrder = state.pickTopOrder || (!string.IsNullOrEmpty(state.prompt) && state.prompt.Contains("TOP"));
                string caption = order >= 0
                    ? HoloLoc.F(isTopOrder ? "search.top_order" : "search.bottom_order", order + 1)
                    : (picked ? HoloLoc.T("search.selected") : displayCaption);
                Color captionCol = (picked || order >= 0) ? HoloTheme.InkPrimary :
                    (optionIdx >= 0 ? Color.white : HoloTheme.InkSecondary);

                var lbl = theme.CreateText("Caption", cell, caption, 12f, captionCol,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                lbl.enableAutoSizing = true;
                lbl.fontSizeMin = 9.5f;
                lbl.fontSizeMax = 12f;
                lbl.rectTransform.anchorMin = new Vector2(0f, 0f);
                lbl.rectTransform.anchorMax = new Vector2(1f, 0f);
                lbl.rectTransform.pivot = new Vector2(0.5f, 0f);
                lbl.rectTransform.anchoredPosition = new Vector2(0f, 3f);
                lbl.rectTransform.sizeDelta = new Vector2(-8f, 24f);

                string hoverId = cid;
                var relay = frame.gameObject.AddComponent<HoloPointerRelay>();
                relay.onEnter = () => MarkCardHoverEnter(hoverId);
                relay.onExit = () => MarkCardHoverExit();
                int capturedOpt = optionIdx;
                relay.onClick = pev =>
                {
                    if (pev != null && pev.button == PointerEventData.InputButton.Right)
                    {
                        OpenCardDetailModal("", hoverId);
                        return;
                    }
                    if (capturedOpt >= 0 && (pev == null || pev.button == PointerEventData.InputButton.Left))
                        SubmitChoice(capturedOpt);
                };
            }

            for (int i = searchFooterRoot.childCount - 1; i >= 0; i--)
            {
                var ch = searchFooterRoot.GetChild(i);
                ch.SetParent(null, false);
                Destroy(ch.gameObject);
            }

            foreach (int ctrlIdx in controlIndices)
            {
                Choice opt = options[ctrlIdx];
                string btnText = opt.cancelSelection ? HoloLoc.T("search.restart") : opt.label;
                if (opt.actionKind == "order" || string.Equals(btnText, "Finish choosing cards for hand", StringComparison.OrdinalIgnoreCase))
                    btnText = HoloLoc.T("search.next_order");
                bool isSkipOrCancel = opt.cancelSelection ||
                    (!string.IsNullOrEmpty(btnText) && (btnText.IndexOf("Skip", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                                        btnText.IndexOf("None", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                                        btnText.IndexOf("Cancel", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                                        btnText.Contains("スキップ") || btnText.Contains("キャンセル") ||
                                                        btnText.Contains("跳過") || btnText.Contains("取消")));
                var btn = HoloButton.Create(theme, "ModalCtrl_" + ctrlIdx, searchFooterRoot, btnText,
                    isSkipOrCancel ? HoloButtonKind.Neutral : HoloButtonKind.PrimarySky, 13.5f);
                btn.label.enableAutoSizing = true;
                btn.label.fontSizeMin = 10f;
                btn.label.fontSizeMax = 13.5f;
                var le = btn.gameObject.AddComponent<LayoutElement>();
                float bw = Mathf.Clamp(HoloLoc.EstimateTextWidth(btnText, 13.5f) + 40f, 118f, 260f);
                le.minWidth = bw;
                le.preferredWidth = bw;
                le.minHeight = 40f;
                le.preferredHeight = 40f;
                btn.GetComponent<RectTransform>().sizeDelta = new Vector2(bw, 40f);
                int captured = ctrlIdx;
                btn.onClick = () => SubmitChoice(captured);
            }
        }

        static int SearchSortRank(CardInfo info)
        {
            if (info == null) return 99;
            if (string.Equals(info.card_type, "holomem", StringComparison.OrdinalIgnoreCase))
            {
                string bl = (info.bloom_level ?? "").ToLowerInvariant();
                if (bl == "debut") return 1;
                if (bl == "spot") return 2;
                if (bl == "first" || bl == "1st") return info.is_buzz ? 4 : 3;
                if (bl == "second" || bl == "2nd") return 5;
                return 6;
            }
            if (string.Equals(info.card_type, "support", StringComparison.OrdinalIgnoreCase)) return 10;
            if (string.Equals(info.card_type, "cheer", StringComparison.OrdinalIgnoreCase)) return 20;
            return 30;
        }

        // =========================================================================
        // Item 4: Single-Window Batch Cheer Transfer Modal (Mococo / Fuwawa / Sora)
        // =========================================================================
        void BuildCheerTransferModal()
        {
            var backdrop = theme.CreateImage("CheerTransferBackdrop", tableFrame, null,
                new Color(0.03f, 0.14f, 0.28f, 0.44f), false, true);
            HoloTheme.PlaceTopLeft(backdrop.rectTransform, 260f, 62f, 1328f, 826f);
            cheerTransferBackdrop = backdrop.gameObject;

            var dialog = theme.CreateFrostedPanel("CheerTransferDialog", cheerTransferBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(730f, 628f);

            var topBar = theme.CreateImage("SkyAccentTop", dialog, null,
                new Color(HoloTheme.SkyPrimary.r, HoloTheme.SkyPrimary.g, HoloTheme.SkyPrimary.b, 0.72f), false, false);
            HoloTheme.PlaceTopLeft(topBar.rectTransform, 22f, 10f, 696f, 3f);

            cheerTransferTriggerThumb = theme.CreateImage("TriggerCard", dialog, null, Color.white, false, false);
            cheerTransferTriggerThumb.preserveAspect = true;
            HoloTheme.PlaceTopLeft(cheerTransferTriggerThumb.rectTransform, 22f, 24f, 42f, 58f);

            cheerTransferTitle = theme.CreateText("TransferTitle", dialog, HoloLoc.T("transfer.title_default"), 19.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            cheerTransferTitle.enableAutoSizing = true;
            cheerTransferTitle.fontSizeMin = 13.5f;
            cheerTransferTitle.fontSizeMax = 19.5f;
            HoloTheme.PlaceTopLeft(cheerTransferTitle.rectTransform, 76f, 20f, 630f, 34f);

            cheerTransferSubtitle = theme.CreateText("TransferSub", dialog,
                HoloLoc.T("transfer.subtitle_default"), 12.2f, HoloTheme.InkSecondary,
                FontStyles.Normal, TextAlignmentOptions.MidlineLeft, true);
            cheerTransferSubtitle.enableAutoSizing = true;
            cheerTransferSubtitle.fontSizeMin = 10.2f;
            cheerTransferSubtitle.fontSizeMax = 12.4f;
            HoloTheme.PlaceTopLeft(cheerTransferSubtitle.rectTransform, 76f, 54f, 630f, 34f);

            // Step 1: Recipient Holomem horizontal card row
            cheerTransferDestHeader = theme.CreateText("DestLabel", dialog, HoloLoc.T("transfer.dest_header"), 11f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(cheerTransferDestHeader.rectTransform, 22f, 90f, 300f, 18f);

            cheerTransferTargetsRow = HoloTheme.CreateRect("TargetsRow", dialog);
            HoloTheme.PlaceTopLeft(cheerTransferTargetsRow, 22f, 110f, 686f, 134f);
            var thlg = cheerTransferTargetsRow.gameObject.AddComponent<HorizontalLayoutGroup>();
            thlg.spacing = 12f;
            thlg.childAlignment = TextAnchor.MiddleLeft;
            thlg.childControlWidth = false;
            thlg.childControlHeight = false;
            thlg.childForceExpandWidth = false;

            // Step 2: Source Cheer toolbar + summary
            cheerTransferSrcHeader = theme.CreateText("SrcLabel", dialog, HoloLoc.T("transfer.src_header"), 11f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(cheerTransferSrcHeader.rectTransform, 22f, 256f, 200f, 24f);

            cheerTransferSummaryLabel = theme.CreateText("TransferSummary", dialog, HoloLoc.F("transfer.selected_uncapped", 0), 13f,
                HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.MidlineRight, false);
            HoloTheme.PlaceTopLeft(cheerTransferSummaryLabel.rectTransform, 220f, 254f, 280f, 28f);

            cheerTransferMoveAllBtn = HoloButton.Create(theme, "MoveAllBtn", dialog, HoloLoc.T("transfer.move_all"), HoloButtonKind.SelectedSky, 12.5f);
            HoloTheme.PlaceTopLeft(cheerTransferMoveAllBtn.GetComponent<RectTransform>(), 512f, 252f, 98f, 30f);
            cheerTransferMoveAllBtn.onClick = SelectAllCheerTransfer;

            cheerTransferResetBtn = HoloButton.Create(theme, "ResetBtn", dialog, HoloLoc.T("transfer.reset"), HoloButtonKind.Neutral, 12.5f);
            HoloTheme.PlaceTopLeft(cheerTransferResetBtn.GetComponent<RectTransform>(), 618f, 252f, 90f, 30f);
            cheerTransferResetBtn.onClick = ResetCheerTransferCounts;

            // Scrollable source Cheer stepper list
            var viewport = HoloTheme.CreateRect("SourcesViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 22f, 290f, 686f, 260f);
            viewport.gameObject.AddComponent<RectMask2D>();
            viewport.gameObject.AddComponent<Image>().color = Color.clear;

            cheerTransferSourcesRoot = HoloTheme.CreateRect("SourcesContent", viewport);
            cheerTransferSourcesRoot.anchorMin = new Vector2(0f, 1f);
            cheerTransferSourcesRoot.anchorMax = new Vector2(1f, 1f);
            cheerTransferSourcesRoot.pivot = new Vector2(0.5f, 1f);
            cheerTransferSourcesRoot.sizeDelta = Vector2.zero;

            var svlg = cheerTransferSourcesRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            svlg.spacing = 8f;
            svlg.padding = new RectOffset(2, 4, 4, 8);
            svlg.childControlWidth = true;
            svlg.childControlHeight = false;
            svlg.childForceExpandWidth = true;

            var scsf = cheerTransferSourcesRoot.gameObject.AddComponent<ContentSizeFitter>();
            scsf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            var sr = viewport.gameObject.AddComponent<ScrollRect>();
            sr.viewport = viewport;
            sr.content = cheerTransferSourcesRoot;
            sr.horizontal = false;
            sr.vertical = true;
            sr.scrollSensitivity = 42f;
            sr.movementType = ScrollRect.MovementType.Clamped;

            // Footer controls
            cheerTransferSkipBtn = HoloButton.Create(theme, "SkipTransferBtn", dialog, HoloLoc.T("transfer.skip"), HoloButtonKind.Neutral, 14f);
            HoloTheme.PlaceTopLeft(cheerTransferSkipBtn.GetComponent<RectTransform>(), 22f, 566f, 180f, 44f);
            cheerTransferSkipBtn.onClick = () => SubmitBatchCheerTransfer(true);

            cheerTransferConfirmBtn = HoloButton.Create(theme, "ConfirmTransferBtn", dialog, HoloLoc.F("transfer.confirm", 0), HoloButtonKind.PrimarySky, 14.5f);
            HoloTheme.PlaceTopLeft(cheerTransferConfirmBtn.GetComponent<RectTransform>(), 438f, 566f, 270f, 44f);
            cheerTransferConfirmBtn.onClick = () => SubmitBatchCheerTransfer(false);

            cheerTransferBackdrop.SetActive(false);
        }

        static string TransferRowKey(CheerTransferSource src)
        {
            return src.sourceZone + "|" + src.cheerNumber;
        }

        int TotalSelectedCheerTransfers()
        {
            int sum = 0;
            foreach (var v in cheerTransferCounts.Values) sum += v;
            return sum;
        }

        void ResetCheerTransferCounts()
        {
            cheerTransferCounts.Clear();
            RebuildCheerTransferRows();
        }

        void SelectAllCheerTransfer()
        {
            if (state == null || state.cheerTransfer == null || state.cheerTransfer.sources == null) return;
            cheerTransferCounts.Clear();
            int cap = state.cheerTransfer.maxTotal;
            int used = 0;
            foreach (var src in state.cheerTransfer.sources)
            {
                if (src.allowedTargets == null || Array.IndexOf(src.allowedTargets, cheerTransferSelectedTarget) < 0)
                    continue;
                int take = src.available;
                if (cap > 0) take = Mathf.Min(take, Mathf.Max(0, cap - used));
                if (take > 0)
                {
                    cheerTransferCounts[TransferRowKey(src)] = take;
                    used += take;
                }
            }
            RebuildCheerTransferRows();
        }

        void SubmitBatchCheerTransfer(bool forceSkip)
        {
            if (busy || state == null || state.cheerTransfer == null) return;
            if (forceSkip)
            {
                Send("{\"cmd\":\"batch_reattach\",\"version\":" + state.version + ",\"target\":\"\",\"moves\":[]}");
                return;
            }
            int total = TotalSelectedCheerTransfers();
            if (total == 0 && !state.cheerTransfer.canSkip) return;

            var parts = new List<string>();
            if (state.cheerTransfer.sources != null)
            {
                foreach (var src in state.cheerTransfer.sources)
                {
                    int cnt;
                    if (cheerTransferCounts.TryGetValue(TransferRowKey(src), out cnt) && cnt > 0)
                    {
                        parts.Add("{\"source\":\"" + src.sourceZone + "\",\"cheerNumber\":\"" + src.cheerNumber + "\",\"count\":" + cnt + "}");
                    }
                }
            }
            string movesJson = "[" + string.Join(",", parts.ToArray()) + "]";
            Send("{\"cmd\":\"batch_reattach\",\"version\":" + state.version + ",\"target\":\"" + cheerTransferSelectedTarget + "\",\"moves\":" + movesJson + "}");
        }

        static int ZoneSortPriority(string zone)
        {
            if (string.IsNullOrEmpty(zone)) return 99;
            if (zone == "Center") return 0;
            if (zone == "Collab") return 1;
            if (zone.StartsWith("Back") && zone.Length > 4)
            {
                int n;
                if (int.TryParse(zone.Substring(4), out n)) return 1 + n;
            }
            return 50;
        }

        void RefreshCheerTransferModal()
        {
            if (cheerTransferBackdrop == null) return;
            bool open = CheerTransferOpen && !busy && !confirmReset && !deckModalOpen;
            cheerTransferBackdrop.SetActive(open);
            if (!open)
            {
                cheerTransferBoundVersion = -1;
                return;
            }

            var ct = state.cheerTransfer;
            if (ct.targets != null && ct.targets.Length > 1)
                Array.Sort(ct.targets, (a, b) => ZoneSortPriority(a.zone).CompareTo(ZoneSortPriority(b.zone)));
            if (cheerTransferBoundVersion != state.version)
            {
                cheerTransferBoundVersion = state.version;
                cheerTransferCounts.Clear();
                if (ct.targets != null && ct.targets.Length > 0)
                    cheerTransferSelectedTarget = ct.targets[0].zone;
            }

            cheerTransferTitle.text = string.IsNullOrEmpty(ct.title) ? HoloLoc.T("transfer.title_default") : ct.title;
            if (!string.IsNullOrEmpty(ct.subtitle))
            {
                bool isArtCtx = ct.isAttackContext || ct.subtitle.StartsWith("Attacking", StringComparison.OrdinalIgnoreCase);
                cheerTransferSubtitle.text = ct.subtitle;
                cheerTransferSubtitle.color = isArtCtx ? HoloTheme.SkyDeep : HoloTheme.InkSecondary;
                cheerTransferSubtitle.fontStyle = isArtCtx ? FontStyles.Bold : FontStyles.Normal;
            }
            else
            {
                cheerTransferSubtitle.text = HoloLoc.T("transfer.subtitle_default");
                cheerTransferSubtitle.color = HoloTheme.InkSecondary;
                cheerTransferSubtitle.fontStyle = FontStyles.Normal;
            }
            Sprite trigSp = !string.IsNullOrEmpty(ct.triggerCard) ? CardSprite(ct.triggerCard) : null;
            cheerTransferTriggerThumb.gameObject.SetActive(trigSp != null);
            if (trigSp != null) cheerTransferTriggerThumb.sprite = trigSp;

            cheerTransferMoveAllBtn.gameObject.SetActive(ct.maxTotal == 0);
            cheerTransferSkipBtn.gameObject.SetActive(ct.canSkip);

            RebuildCheerTransferRows();
        }

        void RebuildCheerTransferRows()
        {
            if (state == null || state.cheerTransfer == null) return;
            var ct = state.cheerTransfer;
            int totalSel = TotalSelectedCheerTransfers();

            // 1) Rebuild recipient target tiles with live "+N Cheer" preview
            for (int i = cheerTransferTargetsRow.childCount - 1; i >= 0; i--)
                Destroy(cheerTransferTargetsRow.GetChild(i).gameObject);

            if (ct.targets != null)
            {
                foreach (var t in ct.targets)
                {
                    var tgt = t;
                    bool isSelected = tgt.zone == cheerTransferSelectedTarget;
                    var tile = HoloTheme.CreateRect("Target_" + tgt.zone, cheerTransferTargetsRow);
                    tile.sizeDelta = new Vector2(128f, 128f);

                    var bg = theme.CreateImage("Bg", tile, theme.RoundedBox,
                        isSelected ? HoloTheme.SkyCardSelectedFill : new Color(1f, 1f, 1f, 0.85f), true, true);
                    HoloTheme.Stretch(bg.rectTransform);
                    var rim = theme.CreateImage("Rim", tile, theme.RoundedOutline,
                        isSelected ? HoloTheme.SkyPrimary : HoloTheme.ButtonNeutralBorder, true, false);
                    HoloTheme.Stretch(rim.rectTransform);

                    var art = theme.CreateImage("Art", tile, CardSprite(tgt.number), Color.white, false, false);
                    art.preserveAspect = true;
                    HoloTheme.PlaceTopLeft(art.rectTransform, 32f, 6f, 64f, 86f);

                    var zPill = theme.CreateImage("ZonePill", tile, theme.ButtonCapsule,
                        isSelected ? HoloTheme.SkyPrimary : HoloTheme.CardZonePill, true, false);
                    HoloTheme.PlaceTopLeft(zPill.rectTransform, 6f, 6f, 52f, 18f);
                    var zTxt = theme.CreateText("Z", zPill.transform, HoloLoc.ZoneLabel(tgt.zone), 9.8f, Color.white,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    HoloTheme.Stretch(zTxt.rectTransform, 2f, 0f, 2f, 0f);

                    string cheerStr = (isSelected && totalSel > 0)
                        ? HoloLoc.F("transfer.cheer_arrow", tgt.currentCheer, tgt.currentCheer + totalSel)
                        : HoloLoc.F("transfer.cheer_count", tgt.currentCheer);
                    var cLbl = theme.CreateText("CheerCnt", tile, cheerStr, 11f,
                        (isSelected && totalSel > 0) ? HoloTheme.SkyDeep : HoloTheme.InkPrimary,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    HoloTheme.PlaceTopLeft(cLbl.rectTransform, 4f, 96f, 120f, 24f);

                    string hoverCid = tgt.number;
                    var relay = bg.gameObject.AddComponent<HoloPointerRelay>();
                    relay.onEnter = () => MarkCardHoverEnter(hoverCid);
                    relay.onExit = () => MarkCardHoverExit();
                    relay.onClick = _ =>
                    {
                        if (cheerTransferSelectedTarget != tgt.zone)
                        {
                            cheerTransferSelectedTarget = tgt.zone;
                            cheerTransferCounts.Clear();
                            RebuildCheerTransferRows();
                        }
                    };
                }
            }

            // 2) Rebuild grouped source Cheer stepper rows for the selected destination
            for (int i = cheerTransferSourcesRoot.childCount - 1; i >= 0; i--)
                Destroy(cheerTransferSourcesRoot.GetChild(i).gameObject);

            int eligibleRows = 0;
            if (ct.sources != null)
            {
                foreach (var s in ct.sources)
                {
                    var src = s;
                    if (src.allowedTargets == null || Array.IndexOf(src.allowedTargets, cheerTransferSelectedTarget) < 0)
                        continue;
                    eligibleRows++;

                    string rKey = TransferRowKey(src);
                    int curCount;
                    cheerTransferCounts.TryGetValue(rKey, out curCount);

                    var row = HoloTheme.CreateRect("SrcRow_" + rKey, cheerTransferSourcesRoot);
                    row.sizeDelta = new Vector2(0f, 58f);

                    var rowBg = theme.CreateImage("RowBg", row, theme.ButtonCapsule,
                        curCount > 0 ? new Color(0.86f, 0.96f, 1f, 0.96f) : new Color(1f, 1f, 1f, 0.88f), true, false);
                    HoloTheme.Stretch(rowBg.rectTransform);
                    var rowRim = theme.CreateImage("RowRim", row, theme.ButtonCapsuleRim,
                        curCount > 0 ? HoloTheme.SkyPrimary : HoloTheme.ButtonNeutralBorder, true, false);
                    HoloTheme.Stretch(rowRim.rectTransform);

                    var miniArt = theme.CreateImage("SrcArt", row, CardSprite(src.sourceNumber), Color.white, false, false);
                    miniArt.preserveAspect = true;
                    HoloTheme.PlaceTopLeft(miniArt.rectTransform, 14f, 6f, 34f, 46f);

                    CardInfo srcCardInfo;
                    string srcCardDisp = (!string.IsNullOrEmpty(src.sourceNumber) && catalog.TryGetValue(src.sourceNumber, out srcCardInfo))
                        ? HoloLoc.CardDisplayName(srcCardInfo, src.sourceName) : src.sourceName;
                    var srcTitle = theme.CreateText("SrcName", row, srcCardDisp + "  <color=#0284C7>(" + HoloLoc.ZoneLabel(src.sourceZone) + ")</color>",
                        13.5f, HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                    HoloTheme.PlaceTopLeft(srcTitle.rectTransform, 58f, 6f, 250f, 24f);

                    var medal = theme.CreateImage("ColorMedal", row, ColourIconSprite(src.color), Color.white, false, false);
                    medal.preserveAspect = true;
                    HoloTheme.PlaceTopLeft(medal.rectTransform, 58f, 31f, 17f, 21f);

                    var availTxt = theme.CreateText("Avail", row, HoloLoc.F("transfer.avail", HoloLoc.ColorName(src.color), src.available),
                        12f, HoloTheme.InkSecondary, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                    HoloTheme.PlaceTopLeft(availTxt.rectTransform, 80f, 30f, 220f, 22f);

                    bool canDec = curCount > 0;
                    bool canInc = curCount < src.available && (ct.maxTotal == 0 || totalSel < ct.maxTotal);

                    var minusBtn = HoloButton.CreateRound(theme, "Minus", row, "−", HoloButtonKind.Neutral, 17f);
                    HoloTheme.PlaceTopLeft(minusBtn.GetComponent<RectTransform>(), 432f, 11f, 36f, 36f);
                    minusBtn.interactable = canDec;
                    minusBtn.onClick = () =>
                    {
                        int v;
                        if (cheerTransferCounts.TryGetValue(rKey, out v) && v > 0)
                        {
                            cheerTransferCounts[rKey] = v - 1;
                            RebuildCheerTransferRows();
                        }
                    };

                    int rowCap = ct.maxTotal > 0 ? Mathf.Min(src.available, ct.maxTotal) : src.available;
                    var cntLbl = theme.CreateText("Qty", row, curCount + " / " + rowCap, 14f,
                        curCount > 0 ? HoloTheme.SkyDeep : HoloTheme.InkPrimary,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    HoloTheme.PlaceTopLeft(cntLbl.rectTransform, 474f, 11f, 66f, 36f);

                    var plusBtn = HoloButton.CreateRound(theme, "Plus", row, "+", HoloButtonKind.PrimarySky, 17f);
                    HoloTheme.PlaceTopLeft(plusBtn.GetComponent<RectTransform>(), 546f, 11f, 36f, 36f);
                    plusBtn.interactable = canInc;
                    plusBtn.onClick = () =>
                    {
                        int v;
                        cheerTransferCounts.TryGetValue(rKey, out v);
                        cheerTransferCounts[rKey] = v + 1;
                        RebuildCheerTransferRows();
                    };

                    var maxBtn = HoloButton.Create(theme, "MaxBtn", row, HoloLoc.T("transfer.max"), HoloButtonKind.Subtle, 12f);
                    HoloTheme.PlaceTopLeft(maxBtn.GetComponent<RectTransform>(), 592f, 13f, 68f, 32f);
                    maxBtn.interactable = canInc;
                    maxBtn.onClick = () =>
                    {
                        int addable = src.available - curCount;
                        if (ct.maxTotal > 0) addable = Mathf.Min(addable, ct.maxTotal - totalSel);
                        if (addable > 0)
                        {
                            cheerTransferCounts[rKey] = curCount + addable;
                            RebuildCheerTransferRows();
                        }
                    };
                }
            }

            if (eligibleRows == 0)
            {
                var noneLbl = theme.CreateText("NoSrc", cheerTransferSourcesRoot,
                    HoloLoc.T("transfer.none_eligible"), 13f,
                    HoloTheme.InkSecondary, FontStyles.Italic, TextAlignmentOptions.Center, true);
                noneLbl.rectTransform.sizeDelta = new Vector2(0f, 44f);
            }

            cheerTransferSummaryLabel.text = ct.maxTotal > 0
                ? HoloLoc.F("transfer.selected_cap", totalSel, ct.maxTotal)
                : HoloLoc.F("transfer.selected_uncapped", totalSel);
            cheerTransferConfirmBtn.SetText(HoloLoc.F("transfer.confirm", totalSel));
            bool canConfirm = !busy && totalSel > 0;
            cheerTransferConfirmBtn.SetKind(canConfirm ? HoloButtonKind.PrimarySky : HoloButtonKind.Subtle);
            cheerTransferConfirmBtn.interactable = canConfirm;
        }
    }
}
