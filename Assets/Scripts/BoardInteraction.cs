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
        TableState pendingBoard;
        int eventIndex, pickedArt;
        float eventStart;
        string artSource;

        // Drag state
        string dragHandKey;
        RectTransform dragGhostRoot;
        Image dragGhostImage;

        // Right Frosted Performance & Actions Drawer
        RectTransform rightDrawerPanel;
        TextMeshProUGUI rightDrawerTitle;
        readonly Image[] rightPhaseBars = new Image[6];
        RectTransform rightScrollContent;
        HoloButton endPhaseButton;
        HoloButton clearSelectionButton;

        // Combat & Cheer Animation Overlay
        RectTransform eventOverlayRoot;
        Image movingCheerIcon;
        readonly List<Image> attackTrailDots = new List<Image>();
        RectTransform floatingDamagePill;
        TextMeshProUGUI floatingDamageText;

        // Deck Search / Draft Picker Modal
        GameObject searchModalBackdrop;
        TextMeshProUGUI searchTitleLabel;
        TextMeshProUGUI searchPromptLabel;
        RectTransform searchGridContent;
        RectTransform searchFooterRoot;

        bool PickerOpen
        {
            get
            {
                return state != null && !state.botPending && !state.gameOver && !string.IsNullOrEmpty(state.picker);
            }
        }

        BoardEvent CurrentEvent { get { return pendingBoard.boardEvents[eventIndex]; } }
        float EventSeconds { get { return CurrentEvent.kind == "attack" ? 1.15f : 0.85f; } }

        void BuildRightDrawer()
        {
            rightDrawerPanel = theme.CreateFrostedPanel("RightActionDrawer", tableFrame, HoloTheme.GlassPanelTint);
            HoloTheme.PlaceTopLeft(rightDrawerPanel, 1320f, 62f, 268f, 826f);

            rightDrawerTitle = theme.CreateText("PhaseTitle", rightDrawerPanel, "Performance", 18.5f,
                HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(rightDrawerTitle.rectTransform, 16f, 12f, 236f, 28f);

            // 6-segment mini sky-blue phase progress bar matching Concept B
            var segRow = HoloTheme.CreateRect("MiniPhaseBar", rightDrawerPanel);
            HoloTheme.PlaceTopLeft(segRow, 16f, 44f, 236f, 5f);
            var segHlg = segRow.gameObject.AddComponent<HorizontalLayoutGroup>();
            segHlg.spacing = 5f;
            segHlg.childControlWidth = true;
            segHlg.childControlHeight = true;
            segHlg.childForceExpandWidth = true;
            segHlg.childForceExpandHeight = true;

            for (int i = 0; i < 6; i++)
            {
                var seg = theme.CreateImage("Seg_" + i, segRow, theme.Pill,
                    new Color(0.55f, 0.78f, 0.94f, 0.35f), true, false);
                rightPhaseBars[i] = seg;
            }

            // Scrollable middle content (Choose an Art + Target Prompt + Legal Actions)
            var viewport = HoloTheme.CreateRect("ActionsViewport", rightDrawerPanel);
            HoloTheme.PlaceTopLeft(viewport, 12f, 58f, 244f, 668f);
            viewport.gameObject.AddComponent<RectMask2D>();
            viewport.gameObject.AddComponent<Image>().color = Color.clear;

            rightScrollContent = HoloTheme.CreateRect("ActionsContent", viewport);
            rightScrollContent.anchorMin = new Vector2(0f, 1f);
            rightScrollContent.anchorMax = new Vector2(1f, 1f);
            rightScrollContent.pivot = new Vector2(0.5f, 1f);
            rightScrollContent.sizeDelta = Vector2.zero;

            var vlg = rightScrollContent.gameObject.AddComponent<VerticalLayoutGroup>();
            vlg.spacing = 7f;
            vlg.padding = new RectOffset(4, 4, 4, 10);
            vlg.childControlWidth = true;
            vlg.childControlHeight = true;
            vlg.childForceExpandWidth = true;
            vlg.childForceExpandHeight = false;

            var csf = rightScrollContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            var sr = viewport.gameObject.AddComponent<ScrollRect>();
            sr.viewport = viewport;
            sr.content = rightScrollContent;
            sr.horizontal = false;
            sr.vertical = true;
            sr.scrollSensitivity = 24f;

            // Sticky bottom footer (End Phase primary button + Clear Selection Esc button)
            var divider = theme.CreateImage("FooterDivider", rightDrawerPanel, null,
                new Color(0.55f, 0.78f, 0.95f, 0.35f), false, false);
            HoloTheme.PlaceTopLeft(divider.rectTransform, 16f, 730f, 236f, 1f);

            endPhaseButton = HoloButton.Create(theme, "EndPhaseBtn", rightDrawerPanel, "End Phase",
                HoloButtonKind.PrimarySky, 15f);
            HoloTheme.PlaceTopLeft(endPhaseButton.GetComponent<RectTransform>(), 16f, 740f, 236f, 40f);

            clearSelectionButton = HoloButton.Create(theme, "ClearSelectionBtn", rightDrawerPanel, "Clear selection (Esc)",
                HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(clearSelectionButton.GetComponent<RectTransform>(), 16f, 786f, 236f, 30f);
            clearSelectionButton.onClick = DismissSelection;
        }

        void UpdateRightPhaseSegments(int activeIndex)
        {
            for (int i = 0; i < rightPhaseBars.Length; i++)
            {
                if (rightPhaseBars[i] == null) continue;
                bool active = i == activeIndex;
                bool passed = activeIndex >= 0 && i < activeIndex;
                rightPhaseBars[i].color = active ? HoloTheme.SkyPrimary :
                    (passed ? new Color(0.055f, 0.65f, 0.91f, 0.50f) : new Color(0.55f, 0.78f, 0.94f, 0.28f));
            }
        }

        void BuildEventOverlay()
        {
            eventOverlayRoot = HoloTheme.CreateRect("EventOverlay", tableFrame);
            HoloTheme.Stretch(eventOverlayRoot);

            movingCheerIcon = theme.CreateImage("MovingCheer", eventOverlayRoot, null, Color.white, false, false);
            movingCheerIcon.preserveAspect = true;
            movingCheerIcon.rectTransform.sizeDelta = new Vector2(40f, 50f);
            movingCheerIcon.gameObject.SetActive(false);

            for (int i = 0; i < 12; i++)
            {
                var dot = theme.CreateImage("AttackMote_" + i, eventOverlayRoot, theme.Pill, HoloTheme.AuraSelected, true, false);
                dot.rectTransform.sizeDelta = new Vector2(8f, 8f);
                dot.gameObject.SetActive(false);
                attackTrailDots.Add(dot);
            }

            var dmgBg = theme.CreateImage("FloatingDamagePill", eventOverlayRoot, theme.Pill,
                HoloTheme.CardStatCapsule, true, false);
            floatingDamagePill = dmgBg.rectTransform;
            floatingDamagePill.sizeDelta = new Vector2(112f, 34f);

            var dmgBorder = theme.CreateImage("Rim", floatingDamagePill, theme.PillOutline, HoloTheme.AuraSelected, true, false);
            HoloTheme.Stretch(dmgBorder.rectTransform);

            floatingDamageText = theme.CreateText("Text", floatingDamagePill, "−50 HP", 18f,
                HoloTheme.AuraSelected, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(floatingDamageText.rectTransform, 6f, 0f, 6f, 0f);
            floatingDamagePill.gameObject.SetActive(false);

            // Drag-and-drop floating ghost card
            dragGhostRoot = HoloTheme.CreateRect("DragGhostCard", eventOverlayRoot);
            dragGhostRoot.sizeDelta = new Vector2(84f, 117f);
            var ghostShadow = theme.CreateImage("Shadow", dragGhostRoot, theme.PanelShadow,
                new Color(0.02f, 0.16f, 0.32f, 0.40f), true, false);
            HoloTheme.Stretch(ghostShadow.rectTransform, -10f, -12f, -10f, -8f);
            dragGhostImage = theme.CreateImage("Face", dragGhostRoot, null, new Color(1f, 1f, 1f, 0.94f), false, false);
            dragGhostImage.preserveAspect = true;
            HoloTheme.Stretch(dragGhostImage.rectTransform);
            dragGhostRoot.gameObject.SetActive(false);
        }

        void BuildSearchModal()
        {
            // Positioned over the Playmat + Right area (x = 292..1588) so the Left Card Preview stays 100% uncovered!
            var backdrop = theme.CreateImage("SearchModalBackdrop", tableFrame, null,
                new Color(0.04f, 0.16f, 0.30f, 0.38f), false, true);
            HoloTheme.PlaceTopLeft(backdrop.rectTransform, 292f, 62f, 1296f, 826f);
            searchModalBackdrop = backdrop.gameObject;

            var dialog = theme.CreateFrostedPanel("SearchDialog", searchModalBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(720f, 680f);

            var topBar = theme.CreateImage("SkyAccentTop", dialog, theme.Pill, HoloTheme.SkyPrimary, true, false);
            HoloTheme.PlaceTopLeft(topBar.rectTransform, 20f, 12f, 68f, 5f);

            searchTitleLabel = theme.CreateText("PickerTitle", dialog, "Choose a card", 21f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(searchTitleLabel.rectTransform, 22f, 22f, 676f, 30f);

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
            sr.scrollSensitivity = 26f;

            searchFooterRoot = HoloTheme.CreateRect("FooterControls", dialog);
            HoloTheme.PlaceTopLeft(searchFooterRoot, 22f, 576f, 676f, 92f);
            var footerLayout = searchFooterRoot.gameObject.AddComponent<HorizontalLayoutGroup>();
            footerLayout.spacing = 12f;
            footerLayout.childAlignment = TextAnchor.MiddleRight;
            footerLayout.childControlWidth = true;
            footerLayout.childControlHeight = false;
            footerLayout.childForceExpandWidth = true;

            searchModalBackdrop.SetActive(false);
        }

        void ReceiveBoard(TableState next)
        {
            CloseArtPicker();
            nextBotTime = Time.realtimeSinceStartup + 1f;
            if (state != null && next.boardEvents != null && next.boardEvents.Length > 0)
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
            selectedCards.Clear();

            // In Performance, if only one onstage holomem can attack and there are no non-attack/non-end options,
            // leave board clickable while also surfacing Arts cleanly on click!
            RefreshChoices();
            uiDirty = true;

            if (!state.botPending && !state.gameOver && state.options != null &&
                state.options.Length == 1 && state.options[0].inspect)
            {
                SubmitChoice(0);
            }
        }

        void AdvancePlayback()
        {
            if (Time.realtimeSinceStartup - eventStart < EventSeconds) return;
            eventIndex++;
            if (eventIndex >= pendingBoard.boardEvents.Length)
            {
                HideEventVisuals();
                ApplyBoard(pendingBoard);
                nextBotTime = Mathf.Max(nextBotTime, Time.realtimeSinceStartup + 0.2f);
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
            string from = e.source.Split('/')[1], to = e.target.Split('/')[1];
            if (e.kind == "attack")
                return who + " uses Art " + e.art + " (" + from + " → " + to + ")";
            CardInfo cheer;
            string name = (!string.IsNullOrEmpty(e.number) && catalog.TryGetValue(e.number, out cheer))
                ? cheer.display_name_en : "Cheer";
            return who + " attaches " + name + " → " + to;
        }

        bool TryGetOverlayPoint(string key, out Vector2 localPoint)
        {
            localPoint = Vector2.zero;
            RectTransform targetRt;
            if (!anchorTransforms.TryGetValue(key, out targetRt) || targetRt == null) return false;
            Vector2 screenPt = RectTransformUtility.WorldToScreenPoint(uiCamera, targetRt.position);
            return RectTransformUtility.ScreenPointToLocalPointInRectangle(eventOverlayRoot, screenPt, uiCamera, out localPoint);
        }

        void HideEventVisuals()
        {
            if (movingCheerIcon != null) movingCheerIcon.gameObject.SetActive(false);
            if (floatingDamagePill != null) floatingDamagePill.gameObject.SetActive(false);
            for (int i = 0; i < attackTrailDots.Count; i++)
                attackTrailDots[i].gameObject.SetActive(false);
        }

        void UpdateBoardEventVisuals()
        {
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

            if (e.kind == "cheer")
            {
                floatingDamagePill.gameObject.SetActive(false);
                for (int i = 0; i < attackTrailDots.Count; i++) attackTrailDots[i].gameObject.SetActive(false);

                float move = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(t / 0.82f));
                Vector2 pos = Vector2.Lerp(from, to, move);
                pos.y += Mathf.Sin(move * Mathf.PI) * 44f;

                CardInfo cheer;
                if (!string.IsNullOrEmpty(e.number) && catalog.TryGetValue(e.number, out cheer) &&
                    cheer.colors != null && cheer.colors.Length > 0)
                {
                    movingCheerIcon.gameObject.SetActive(true);
                    movingCheerIcon.sprite = ColourIconSprite(cheer.colors[0]);
                    movingCheerIcon.rectTransform.anchoredPosition = pos;
                    float pop = 1f + 0.22f * Mathf.Sin(move * Mathf.PI);
                    movingCheerIcon.rectTransform.localScale = new Vector3(pop, pop, 1f);
                }
                return;
            }

            // Attack animation: source lunge + energy stream + target shake + rising damage pill
            movingCheerIcon.gameObject.SetActive(false);

            HoloStageSlotView attackerView, defenderView;
            Vector2 dir = (to - from).normalized;
            if (stageViews.TryGetValue(e.source, out attackerView) && t < 0.45f)
            {
                float lunge = Mathf.Sin(Mathf.Clamp01(t / 0.45f) * Mathf.PI) * 18f;
                attackerView.SetCombatOffset(dir * lunge);
            }

            float travel = Mathf.Clamp01((t - 0.10f) / 0.36f);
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

            if (t >= 0.44f)
            {
                if (stageViews.TryGetValue(e.target, out defenderView) && t < 0.72f)
                {
                    float shake = Mathf.Sin((t - 0.44f) * 75f) * (1f - (t - 0.44f) / 0.28f) * 8f;
                    defenderView.SetCombatOffset(new Vector2(shake, 0f));
                }

                floatingDamagePill.gameObject.SetActive(true);
                float rise = (t - 0.44f) / 0.56f;
                floatingDamagePill.anchoredPosition = to + new Vector2(0f, 18f + rise * 28f);
                floatingDamageText.text = "−" + e.damage + " HP";
            }
            else
            {
                floatingDamagePill.gameObject.SetActive(false);
            }
        }

        CardFocusState FocusFor(string key)
        {
            if (confirmReset || state == null) return CardFocusState.None;
            if (pendingBoard != null)
            {
                if (CurrentEvent.source == key) return CardFocusState.Selected;
                if (CurrentEvent.target == key) return CardFocusState.Eligible;
            }
            if (busy) return CardFocusState.None;
            if (!string.IsNullOrEmpty(dragHandKey))
                return key == dragHandKey ? CardFocusState.Selected : (HasDrop(key) ? CardFocusState.Eligible : CardFocusState.None);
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
            if (artSource != null && pickedArt == 0)
            {
                availableCards.Add(artSource);
            }
            else
            {
                foreach (int i in visibleOptions)
                {
                    if (options[i].cards != null)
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
            CloseArtPicker();
            selectedCards.Clear();
            RefreshChoices();
            uiDirty = true;
        }

        bool CanDismissSelection()
        {
            if (busy || confirmReset || state == null || state.options == null) return false;
            return selectedCards.Count > 0 || artSource != null ||
                   Array.Exists(state.options, option => option.cancelSelection);
        }

        void DismissSelection()
        {
            if (selectedCards.Count > 0 || artSource != null)
            {
                ClearCardFocus();
                return;
            }
            int cancel = Array.FindIndex(state.options, option => option.cancelSelection);
            if (cancel >= 0) SubmitChoice(cancel);
        }

        void SubmitChoice(int index)
        {
            if (busy || confirmReset || state == null || state.options == null || index < 0 || index >= state.options.Length)
                return;
            CloseArtPicker();
            Send("{\"cmd\":\"choose\",\"version\":" + state.version + ",\"index\":" + index + "}");
        }

        void ToggleCard(string key)
        {
            if (!selectedCards.Remove(key)) selectedCards.Add(key);
            RefreshChoices();
            uiDirty = true;
        }

        void ClickStageCard(string key)
        {
            if (state == null || busy || confirmReset || PickerOpen) return;

            if (!string.IsNullOrEmpty(state.revealedCheer))
            {
                int recipient = Array.FindIndex(state.options, o => o.cards != null && o.cards.Length == 1 && o.cards[0] == key);
                if (recipient >= 0) SubmitChoice(recipient);
                return;
            }
            if (artSource != null && pickedArt > 0 && key.StartsWith("opponent/"))
            {
                int index = Array.FindIndex(state.options,
                    o => o.art == pickedArt && o.cards != null && o.cards.Length >= 2 && o.cards[0] == artSource && o.cards[1] == key);
                if (index >= 0) SubmitChoice(index);
                return;
            }
            if (artSource == key)
            {
                ClearCardFocus();
                return;
            }
            if (state.options.Any(o => o.art > 0 && o.cards != null && o.cards.Length > 0 && o.cards[0] == key))
            {
                artSource = key;
                pickedArt = 0;
                selectedCards.Clear();
                selectedCards.Add(key);
                // Auto-select the Art if only 1 legal Art exists on this attacker? Better: if only 1 printed Art is legal, keep picker visible and pre-highlight or let 1 click choose!
                var legalArts = state.options.Where(o => o.art > 0 && o.cards != null && o.cards.Length > 0 && o.cards[0] == key)
                    .Select(o => o.art).Distinct().ToArray();
                if (legalArts.Length == 1) pickedArt = legalArts[0];
                RefreshChoices();
                uiDirty = true;
                return;
            }
            if (availableCards.Contains(key))
            {
                ToggleCard(key);
            }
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
            if (busy || confirmReset || PickerOpen || state == null) return;
            ClearCardFocus();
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
            Vector2 localPt;
            if (RectTransformUtility.ScreenPointToLocalPointInRectangle(eventOverlayRoot, eventData.position, uiCamera, out localPt))
                dragGhostRoot.anchoredPosition = localPt;
        }

        void EndHandDrag(string handKey, PointerEventData eventData)
        {
            if (string.IsNullOrEmpty(dragHandKey)) return;
            string activeHand = dragHandKey;
            StopHandDrag();

            if (state != null && state.drops != null)
            {
                int dropIdx = Array.FindIndex(state.drops, d =>
                {
                    if (d.hand != activeHand) return false;
                    HoloStageSlotView targetSlot;
                    return stageViews.TryGetValue(d.zone, out targetSlot) &&
                           RectTransformUtility.RectangleContainsScreenPoint(targetSlot.root, eventData.position, uiCamera);
                });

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

        void AddSectionLabel(string text, Color color, float size = 13f, bool bold = true)
        {
            var lbl = theme.CreateText("SectionLabel", rightScrollContent, text, size, color,
                bold ? FontStyles.Bold : FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
            var le = lbl.gameObject.AddComponent<LayoutElement>();
            le.minHeight = 20f;
        }

        void RefreshRightDrawer()
        {
            for (int i = rightScrollContent.childCount - 1; i >= 0; i--)
                Destroy(rightScrollContent.GetChild(i).gameObject);

            if (state == null) return;

            rightDrawerTitle.text = state.gameOver ? "Match Complete" :
                (state.turn == 0 ? "Opening Setup" :
                (!string.IsNullOrEmpty(state.phase) ? state.phase : "Actions"));

            // Sticky End Phase button
            int phaseEndIdx = state.options != null
                ? Array.FindIndex(state.options, o => !string.IsNullOrEmpty(o.phaseEnd))
                : -1;
            bool showEndBtn = phaseEndIdx >= 0 && !busy && !state.botPending && !state.gameOver && !PickerOpen;
            endPhaseButton.gameObject.SetActive(showEndBtn);
            if (showEndBtn)
            {
                string endTxt = state.options[phaseEndIdx].phaseEnd == "end_main" ? "End Main Phase" : "End Performance";
                endPhaseButton.SetText(endTxt);
                int capturedEnd = phaseEndIdx;
                endPhaseButton.onClick = () => SubmitChoice(capturedEnd);
            }

            bool showClear = CanDismissSelection() && !PickerOpen;
            clearSelectionButton.gameObject.SetActive(showClear);

            if (state.gameOver)
            {
                AddSectionLabel(state.result, HoloTheme.SkyDeep, 16f, true);
                if (!string.IsNullOrEmpty(state.reason))
                    AddSectionLabel(state.reason, HoloTheme.InkSecondary, 13f, false);

                var rematchNow = HoloButton.Create(theme, "PlayAgainBtn", rightScrollContent, "Rematch Options",
                    HoloButtonKind.PrimarySky, 14f);
                var le = rematchNow.gameObject.AddComponent<LayoutElement>();
                le.minHeight = 40f;
                le.preferredHeight = 40f;
                rematchNow.onClick = () => { confirmReset = true; uiDirty = true; };
                return;
            }

            if (state.botPending || pendingBoard != null)
            {
                string msg = pendingBoard != null ? EventDescription() :
                    (!string.IsNullOrEmpty(state.botMessage) ? state.botMessage : (state.botName + " is resolving a turn…"));
                AddSectionLabel(msg, HoloTheme.InkSecondary, 13f, false);
                return;
            }

            if (PickerOpen)
            {
                AddSectionLabel("Complete the card selection in the center dialog.", HoloTheme.InkSecondary, 13f, false);
                return;
            }

            // Determine active Art attacker: explicit artSource, or if only 1 attacker has legal Arts in Performance
            string effectiveAttacker = artSource;
            if (effectiveAttacker == null && selectedCards.Count == 0 && state.options != null)
            {
                var attackers = state.options.Where(o => o.art > 0 && o.cards != null && o.cards.Length > 0)
                    .Select(o => o.cards[0]).Distinct().ToArray();
                if (attackers.Length == 1) effectiveAttacker = attackers[0];
            }

            CardInfo attackerInfo = AttackerCard(effectiveAttacker);
            if (attackerInfo != null && attackerInfo.arts != null && attackerInfo.arts.Length > 0)
            {
                string zoneTitle = effectiveAttacker.Substring(4);
                AddSectionLabel("Choose an Art  ·  " + zoneTitle, HoloTheme.InkPrimary, 13.5f, true);

                for (int n = 0; n < attackerInfo.arts.Length; n++)
                {
                    int artNum = n + 1;
                    var art = attackerInfo.arts[n];
                    bool legal = state.options.Any(o => o.art == artNum && o.cards != null && o.cards.Length > 0 && o.cards[0] == effectiveAttacker);
                    bool selectedArt = (artSource == effectiveAttacker && pickedArt == artNum);

                    var costs = art.cost ?? new CostInfo[0];
                    string costDesc = costs.Length == 0 || costs.Sum(c => c.amount) == 0
                        ? "No Cheer required"
                        : string.Join(" + ", costs.Select(c => c.amount + " " + (c.color == "colorless" ? "any colour" : Title(c.color))).ToArray());

                    string artLabel = "Art " + artNum + " · " + art.printed_damage + " dmg" +
                                      (legal ? "" : " (Unavailable)") +
                                      "\n<size=11.5><color=" + (selectedArt ? "#0369A1" : "#486989") + ">" + costDesc + "</color></size>";

                    var artBtn = HoloButton.Create(theme, "ArtPick_" + artNum, rightScrollContent, artLabel,
                        selectedArt ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral, 13.5f);
                    artBtn.label.alignment = TextAlignmentOptions.MidlineLeft;
                    artBtn.interactable = legal && !busy;
                    var artLe = artBtn.gameObject.AddComponent<LayoutElement>();
                    artLe.minHeight = 52f;
                    artLe.preferredHeight = 52f;

                    string capturedAttacker = effectiveAttacker;
                    artBtn.onHoverEnter = () => { hoveredCardId = attackerInfo.card_id; };
                    artBtn.onClick = () =>
                    {
                        artSource = capturedAttacker;
                        pickedArt = (pickedArt == artNum && selectedCards.Contains(capturedAttacker)) ? 0 : artNum;
                        selectedCards.Clear();
                        selectedCards.Add(capturedAttacker);
                        RefreshChoices();
                        uiDirty = true;
                    };
                }
            }

            // Prompt heading
            string promptHeading = (artSource != null && pickedArt > 0)
                ? "Click a glowing target or choose below:"
                : (string.IsNullOrEmpty(state.prompt) ? "Choose your next action." : state.prompt);
            AddSectionLabel(promptHeading, HoloTheme.SkyDeep, 12.8f, true);

            // Filtered legal action buttons (excluding phaseEnd which sits prominently in the sticky footer)
            IEnumerable<int> indices;
            if (artSource != null && pickedArt == 0)
            {
                // Show non-attack actions on this card plus global cardless actions
                indices = Enumerable.Range(0, state.options.Length)
                    .Where(i => string.IsNullOrEmpty(state.options[i].phaseEnd) &&
                                ((state.options[i].art == 0 && state.options[i].cards != null && state.options[i].cards.Contains(artSource)) ||
                                 (state.options[i].cards == null || state.options[i].cards.Length == 0)));
            }
            else
            {
                var cardOpts = visibleOptions.Where(i => string.IsNullOrEmpty(state.options[i].phaseEnd));
                var globalOpts = Enumerable.Range(0, state.options.Length)
                    .Where(i => string.IsNullOrEmpty(state.options[i].phaseEnd) &&
                                (state.options[i].cards == null || state.options[i].cards.Length == 0));
                indices = cardOpts.Concat(globalOpts).Distinct();
            }

            foreach (int idx in indices)
            {
                Choice opt = state.options[idx];
                Sprite spIcon = opt.spSkill ? TableSprite("SP_OshiSkill") : null;
                var btn = HoloButton.Create(theme, "Choice_" + idx, rightScrollContent, opt.label,
                    opt.cancelSelection ? HoloButtonKind.Subtle : HoloButtonKind.Neutral, 13f, spIcon);
                btn.interactable = !busy;

                int linesEstimate = Mathf.Max(1, Mathf.CeilToInt((opt.label != null ? opt.label.Length : 1) / 26f));
                float btnH = Mathf.Max(40f, 22f + linesEstimate * 17f);
                var le = btn.gameObject.AddComponent<LayoutElement>();
                le.minHeight = btnH;
                le.preferredHeight = btnH;

                int captured = idx;
                string previewNum = opt.number;
                if (!string.IsNullOrEmpty(previewNum))
                    btn.onHoverEnter = () => { hoveredCardId = previewNum; hoveredSlot = null; };
                btn.onClick = () => SubmitChoice(captured);
            }
        }

        void RefreshSearchModal()
        {
            bool open = PickerOpen && !confirmReset;
            searchModalBackdrop.SetActive(open);
            if (!open) return;

            bool draft = state.picker == "take" || state.picker == "bottom";
            bool bottom = state.picker == "bottom";
            var options = state.options ?? new Choice[0];

            var cardOptionIndices = Enumerable.Range(0, options.Length)
                .Where(i => !string.IsNullOrEmpty(options[i].number)).ToArray();
            string[] cards = draft
                ? (state.inspected ?? new string[0])
                : cardOptionIndices.Select(i => options[i].number).ToArray();
            var controlIndices = Enumerable.Range(0, options.Length)
                .Where(i => string.IsNullOrEmpty(options[i].number)).ToArray();

            searchTitleLabel.text = string.IsNullOrEmpty(state.pickerTitle) ? "Choose a card" : state.pickerTitle;
            searchPromptLabel.text = draft
                ? (bottom ? "Choose the bottom cards in order, nearest the top first." : state.prompt)
                : (state.picker == "replace_power" ? "Choose a card to put into Holo Power." : state.prompt);

            for (int i = searchGridContent.childCount - 1; i >= 0; i--)
                Destroy(searchGridContent.GetChild(i).gameObject);

            for (int i = 0; i < cards.Length; i++)
            {
                string key = "inspected/" + i;
                int optionIdx = draft
                    ? Array.FindIndex(options, o => o.cards != null && Array.IndexOf(o.cards, key) >= 0)
                    : cardOptionIndices[i];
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

                var art = theme.CreateImage("CardFace", inner.transform, CardSprite(cards[i]),
                    optionIdx >= 0 || picked ? Color.white : new Color(0.75f, 0.82f, 0.88f, 0.55f), false, false);
                art.preserveAspect = true;
                HoloTheme.Stretch(art.rectTransform, 3f, 3f, 3f, 3f);

                CardInfo cInfo;
                string cardName = catalog.TryGetValue(cards[i], out cInfo) ? cInfo.display_name_en : "Card";
                string caption = order >= 0 ? ("Bottom · " + (order + 1)) : (picked ? "✓ Selected" : cardName);
                Color captionCol = (picked || order >= 0) ? HoloTheme.InkPrimary :
                    (optionIdx >= 0 ? Color.white : HoloTheme.InkPrimary);

                var lbl = theme.CreateText("Caption", cell, caption, 12f, captionCol,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                lbl.rectTransform.anchorMin = new Vector2(0f, 0f);
                lbl.rectTransform.anchorMax = new Vector2(1f, 0f);
                lbl.rectTransform.pivot = new Vector2(0.5f, 0f);
                lbl.rectTransform.anchoredPosition = new Vector2(0f, 3f);
                lbl.rectTransform.sizeDelta = new Vector2(-8f, 24f);

                string hoverId = cards[i];
                var trigger = frame.gameObject.AddComponent<EventTrigger>();
                var enterEntry = new EventTrigger.Entry { eventID = EventTriggerType.PointerEnter };
                enterEntry.callback.AddListener(_ => { hoveredCardId = hoverId; hoveredSlot = null; });
                trigger.triggers.Add(enterEntry);

                if (optionIdx >= 0)
                {
                    int capturedOpt = optionIdx;
                    var clickEntry = new EventTrigger.Entry { eventID = EventTriggerType.PointerClick };
                    clickEntry.callback.AddListener(ev =>
                    {
                        var pev = ev as PointerEventData;
                        if (pev == null || pev.button == PointerEventData.InputButton.Left)
                            SubmitChoice(capturedOpt);
                    });
                    trigger.triggers.Add(clickEntry);
                }
            }

            for (int i = searchFooterRoot.childCount - 1; i >= 0; i--)
                Destroy(searchFooterRoot.GetChild(i).gameObject);

            foreach (int ctrlIdx in controlIndices)
            {
                Choice opt = options[ctrlIdx];
                string btnText = opt.cancelSelection ? "Restart selection" : opt.label;
                var btn = HoloButton.Create(theme, "ModalCtrl_" + ctrlIdx, searchFooterRoot, btnText,
                    opt.cancelSelection ? HoloButtonKind.Neutral : HoloButtonKind.PrimarySky, 14f);
                btn.GetComponent<RectTransform>().sizeDelta = new Vector2(0f, 40f);
                int captured = ctrlIdx;
                btn.onClick = () => SubmitChoice(captured);
            }
        }
    }
}
