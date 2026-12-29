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
        // Click-to-Inspect Card Detail Modal (enlarged card image + live stats + justified effects + full Tool/Mascot/Fan attachment cards!)
        GameObject cardDetailModalBackdrop;
        Image cardDetailTopAccent;
        Image cardDetailOwnerBadgeBg;
        TextMeshProUGUI cardDetailOwnerBadgeText;
        HoloButton cardDetailBackBtn;
        HoloButton cardDetailCloseBtn;
        Image cardDetailArtImage;
        readonly List<Image> cardDetailColorIcons = new List<Image>();
        TextMeshProUGUI cardDetailTitle;
        TextMeshProUGUI cardDetailMeta;
        GameObject cardDetailStatusBox;
        GameObject cardDetailHpRow;
        Image cardDetailHpFill;
        TextMeshProUGUI cardDetailHpLabel;
        GameObject cardDetailRestedPill;
        TextMeshProUGUI cardDetailRestedText;
        TextMeshProUGUI cardDetailCheerLabel;
        TextMeshProUGUI cardDetailAttachSummaryLabel;
        ScrollRect cardDetailScrollRect;
        RectTransform cardDetailScrollContent;

        string inspectedDetailSlotKey = "";
        string inspectedDetailCardId = "";
        string inspectedDetailParentSlotKey = "";
        string inspectedDetailParentLabel = "";
        string renderedCardDetailKey = "";

        bool CardDetailOpen { get { return cardDetailModalBackdrop != null && cardDetailModalBackdrop.activeSelf; } }

        void BuildCardDetailModal()
        {
            var backdrop = theme.CreateImage("CardDetailModalBackdrop", tableFrame, null,
                new Color(0.03f, 0.14f, 0.28f, 0.54f), false, true);
            HoloTheme.Stretch(backdrop.rectTransform);
            cardDetailModalBackdrop = backdrop.gameObject;

            var dismissBtn = backdrop.gameObject.AddComponent<Button>();
            dismissBtn.transition = Selectable.Transition.None;
            dismissBtn.onClick.AddListener(() => { CloseCardDetailModal(); uiDirty = true; });

            var dialog = theme.CreateFrostedPanel("CardDetailDialog", cardDetailModalBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(936f, 650f);

            cardDetailTopAccent = theme.CreateImage("SkyAccentTop", dialog, null,
                new Color(HoloTheme.SkyPrimary.r, HoloTheme.SkyPrimary.g, HoloTheme.SkyPrimary.b, 0.72f), false, false);
            HoloTheme.PlaceTopLeft(cardDetailTopAccent.rectTransform, 24f, 10f, 888f, 3f);

            cardDetailOwnerBadgeBg = theme.CreateImage("OwnerZoneBadge", dialog, theme.ButtonCapsule,
                HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(cardDetailOwnerBadgeBg.rectTransform, 24f, 20f, 224f, 28f);
            cardDetailOwnerBadgeText = theme.CreateText("Txt", cardDetailOwnerBadgeBg.transform, "OPPONENT · CENTER",
                11.5f, HoloTheme.SkyDeep, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(cardDetailOwnerBadgeText.rectTransform, 8f, 0f, 8f, 0f);

            cardDetailBackBtn = HoloButton.Create(theme, "CardDetailBackBtn", dialog, HoloLoc.F("detail.back_to_host", HoloLoc.T("detail.host_default")),
                HoloButtonKind.SelectedSky, 12.5f);
            HoloTheme.PlaceTopLeft(cardDetailBackBtn.GetComponent<RectTransform>(), 258f, 20f, 178f, 32f);
            cardDetailBackBtn.onClick = () =>
            {
                if (!string.IsNullOrEmpty(inspectedDetailParentSlotKey))
                {
                    OpenCardDetailModal(inspectedDetailParentSlotKey);
                }
            };
            cardDetailBackBtn.gameObject.SetActive(false);

            cardDetailCloseBtn = HoloButton.Create(theme, "CloseCardDetailBtn", dialog, HoloLoc.T("detail.close_esc"),
                HoloButtonKind.PrimarySky, 13f);
            HoloTheme.PlaceTopLeft(cardDetailCloseBtn.GetComponent<RectTransform>(), 798f, 18f, 114f, 34f);
            cardDetailCloseBtn.onClick = () => { CloseCardDetailModal(); uiDirty = true; };

            // LEFT COLUMN: Enlarged Crisp Card Image + Identity + Live Stage Stats (x=24..308)
            var artShadow = theme.CreateImage("DetailArtShadow", dialog, theme.PanelShadow,
                new Color(0.02f, 0.14f, 0.28f, 0.30f), true, false);
            HoloTheme.PlaceTopLeft(artShadow.rectTransform, 24f, 60f, 276f, 380f);

            cardDetailArtImage = theme.CreateImage("DetailCardFace", dialog, null, Color.white, false, false);
            cardDetailArtImage.preserveAspect = true;
            HoloTheme.PlaceTopLeft(cardDetailArtImage.rectTransform, 32f, 66f, 260f, 364f);

            cardDetailTitle = theme.CreateText("DetailTitle", dialog, "", 19f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            cardDetailTitle.enableAutoSizing = true;
            cardDetailTitle.fontSizeMin = 13.5f;
            cardDetailTitle.fontSizeMax = 19f;
            HoloTheme.PlaceTopLeft(cardDetailTitle.rectTransform, 24f, 440f, 224f, 26f);

            for (int i = 0; i < 3; i++)
            {
                var ic = theme.CreateImage("DetailColor_" + i, dialog, null, Color.white, false, false);
                ic.preserveAspect = true;
                HoloTheme.PlaceTopLeft(ic.rectTransform, 286f - i * 21f, 441f, 19f, 24f);
                ic.gameObject.SetActive(false);
                cardDetailColorIcons.Add(ic);
            }

            cardDetailMeta = theme.CreateText("DetailMeta", dialog, "", 12f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            cardDetailMeta.enableAutoSizing = true;
            cardDetailMeta.fontSizeMin = 10.5f;
            cardDetailMeta.fontSizeMax = 12f;
            HoloTheme.PlaceTopLeft(cardDetailMeta.rectTransform, 24f, 468f, 280f, 20f);

            // Live Stage Status Card (HP Bar + Rested Badge + Attached Cheers + Support Summary)
            var statusBg = theme.CreateImage("DetailStatusBox", dialog, theme.RoundedBox,
                new Color(1f, 1f, 1f, 0.86f), true, false);
            cardDetailStatusBox = statusBg.gameObject;
            HoloTheme.PlaceTopLeft(statusBg.rectTransform, 24f, 496f, 280f, 130f);
            var statusRim = theme.CreateImage("Rim", statusBg.transform, theme.RoundedOutline,
                new Color(0.50f, 0.76f, 0.94f, 0.55f), true, false);
            HoloTheme.Stretch(statusRim.rectTransform);

            var hpRow = HoloTheme.CreateRect("HpRow", statusBg.transform);
            cardDetailHpRow = hpRow.gameObject;
            HoloTheme.PlaceTopLeft(hpRow, 12f, 10f, 256f, 24f);

            var hpTrack = theme.CreateImage("Track", hpRow, theme.Pill, new Color(0.08f, 0.22f, 0.36f, 0.22f), true, false);
            HoloTheme.PlaceTopLeft(hpTrack.rectTransform, 0f, 2f, 174f, 20f);

            cardDetailHpFill = theme.CreateImage("Fill", hpTrack.transform, theme.Pill, HoloTheme.HpGood, true, false);
            cardDetailHpFill.rectTransform.anchorMin = new Vector2(0f, 0f);
            cardDetailHpFill.rectTransform.anchorMax = new Vector2(1f, 1f);
            cardDetailHpFill.rectTransform.pivot = new Vector2(0f, 0.5f);
            cardDetailHpFill.rectTransform.offsetMin = Vector2.zero;
            cardDetailHpFill.rectTransform.offsetMax = Vector2.zero;

            cardDetailHpLabel = theme.CreateText("HpTxt", hpTrack.transform, "HP 150/150", 11.5f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(cardDetailHpLabel.rectTransform, 4f, 0f, 4f, 0f);

            var restBg = theme.CreateImage("RestedPill", hpRow, theme.Pill, HoloTheme.RestedBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(restBg.rectTransform, 182f, 2f, 74f, 20f);
            cardDetailRestedText = theme.CreateText("Txt", restBg.transform, HoloLoc.T("badge.rested"), 10f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(cardDetailRestedText.rectTransform, 3f, 0f, 3f, 0f);
            cardDetailRestedPill = restBg.gameObject;
            cardDetailRestedPill.SetActive(false);

            var cheerBox = theme.CreateImage("CheerChip", statusBg.transform, theme.RoundedBox,
                HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(cheerBox.rectTransform, 12f, 42f, 256f, 36f);
            cardDetailCheerLabel = theme.CreateText("CheerTxt", cheerBox.transform, HoloLoc.T("inspector.cheer_none"), 11.8f,
                HoloTheme.SkyDeep, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, true);
            HoloTheme.Stretch(cardDetailCheerLabel.rectTransform, 10f, 3f, 10f, 3f);

            var attBox = theme.CreateImage("AttChip", statusBg.transform, theme.RoundedBox,
                new Color(0.98f, 0.91f, 0.78f, 0.72f), true, false);
            HoloTheme.PlaceTopLeft(attBox.rectTransform, 12f, 84f, 256f, 36f);
            cardDetailAttachSummaryLabel = theme.CreateText("AttTxt", attBox.transform, HoloLoc.T("detail.no_tools_mascots_fans"),
                11.5f, HoloTheme.Hex("#9A3412"), FontStyles.Bold, TextAlignmentOptions.MidlineLeft, true);
            HoloTheme.Stretch(cardDetailAttachSummaryLabel.rectTransform, 10f, 3f, 10f, 3f);

            // RIGHT COLUMN: Scrollable Justified Skills & Effects + Attached Tools/Mascots/Fans + Arts (x=322..912)
            var viewport = HoloTheme.CreateRect("CardDetailViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 322f, 64f, 590f, 562f);
            viewport.gameObject.AddComponent<RectMask2D>();
            var vpImg = viewport.gameObject.AddComponent<Image>();
            vpImg.color = Color.clear;
            vpImg.raycastTarget = true;

            cardDetailScrollContent = HoloTheme.CreateRect("CardDetailContent", viewport);
            cardDetailScrollContent.anchorMin = new Vector2(0f, 1f);
            cardDetailScrollContent.anchorMax = new Vector2(1f, 1f);
            cardDetailScrollContent.pivot = new Vector2(0.5f, 1f);
            cardDetailScrollContent.sizeDelta = Vector2.zero;

            var vlg = cardDetailScrollContent.gameObject.AddComponent<VerticalLayoutGroup>();
            vlg.spacing = 12f;
            vlg.padding = new RectOffset(2, 8, 2, 16);
            vlg.childControlWidth = true;
            vlg.childControlHeight = true;
            vlg.childForceExpandWidth = true;
            vlg.childForceExpandHeight = false;

            var csf = cardDetailScrollContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            cardDetailScrollRect = viewport.gameObject.AddComponent<ScrollRect>();
            cardDetailScrollRect.viewport = viewport;
            cardDetailScrollRect.content = cardDetailScrollContent;
            cardDetailScrollRect.horizontal = false;
            cardDetailScrollRect.vertical = true;
            cardDetailScrollRect.scrollSensitivity = 42f;
            cardDetailScrollRect.movementType = ScrollRect.MovementType.Clamped;

            cardDetailModalBackdrop.SetActive(false);
        }

        void CloseCardDetailModal()
        {
            inspectedDetailSlotKey = "";
            inspectedDetailCardId = "";
            inspectedDetailParentSlotKey = "";
            inspectedDetailParentLabel = "";
            renderedCardDetailKey = "";
            if (cardDetailModalBackdrop != null) cardDetailModalBackdrop.SetActive(false);
        }

        bool TryResolveStageKeyInfo(string key, out string cardId, out Slot slot, out bool isOwn, out string zoneName)
        {
            cardId = "";
            slot = null;
            isOwn = true;
            zoneName = "";
            if (state == null || string.IsNullOrEmpty(key)) return false;

            if (key.StartsWith("own/") || key.StartsWith("opponent/"))
            {
                isOwn = key.StartsWith("own/");
                Side side = isOwn ? state.human : state.bot;
                if (side == null) return false;
                zoneName = key.Substring(key.IndexOf('/') + 1);
                if (zoneName == "Oshi")
                {
                    cardId = side.oshi ?? "";
                    return !string.IsNullOrEmpty(cardId);
                }
                string targetZone = zoneName;
                Slot sl = side.slots != null ? side.slots.FirstOrDefault(s => s.zone == targetZone) : null;
                if (sl != null && !(sl.hidden && string.IsNullOrEmpty(sl.number)) && !string.IsNullOrEmpty(sl.number))
                {
                    slot = sl;
                    cardId = sl.number;
                    return true;
                }
            }
            else if (key.StartsWith("hand/"))
            {
                int idx;
                if (state.human != null && state.human.hand != null &&
                    int.TryParse(key.Substring(5), out idx) && idx >= 0 && idx < state.human.hand.Length)
                {
                    cardId = state.human.hand[idx];
                    zoneName = "Hand";
                    return !string.IsNullOrEmpty(cardId);
                }
            }
            return false;
        }

        void OpenCardDetailModal(string slotKey, string overrideCardId = null, string parentSlotKey = null, string parentLabel = null)
        {
            if (state == null || cardDetailModalBackdrop == null) return;
            if (string.IsNullOrEmpty(overrideCardId))
            {
                string cid;
                Slot sl;
                bool isOwn;
                string zn;
                if (!TryResolveStageKeyInfo(slotKey, out cid, out sl, out isOwn, out zn)) return;
                inspectedDetailSlotKey = slotKey;
                inspectedDetailCardId = cid;
                inspectedDetailParentSlotKey = "";
                inspectedDetailParentLabel = "";
            }
            else
            {
                inspectedDetailSlotKey = "";
                inspectedDetailCardId = overrideCardId;
                inspectedDetailParentSlotKey = parentSlotKey ?? "";
                inspectedDetailParentLabel = parentLabel ?? "";
            }

            CloseContextMenu();
            StopHandDrag();
            DisarmEndPhase();
            renderedCardDetailKey = "";
            cardDetailModalBackdrop.SetActive(true);
            RefreshCardDetailModal(true);
            uiDirty = true;
        }

        void RefreshCardDetailModal(bool force = false)
        {
            if (cardDetailModalBackdrop == null || !cardDetailModalBackdrop.activeSelf) return;
            if (state == null || confirmReset)
            {
                CloseCardDetailModal();
                return;
            }

            string cardId = inspectedDetailCardId;
            Slot slot = null;
            bool isOwn = true;
            string zoneName = "";
            bool hasParent = !string.IsNullOrEmpty(inspectedDetailParentSlotKey);

            if (!string.IsNullOrEmpty(inspectedDetailSlotKey))
            {
                if (!TryResolveStageKeyInfo(inspectedDetailSlotKey, out cardId, out slot, out isOwn, out zoneName))
                {
                    CloseCardDetailModal();
                    return;
                }
                inspectedDetailCardId = cardId;
            }

            CardInfo info;
            if (string.IsNullOrEmpty(cardId) || !catalog.TryGetValue(cardId, out info))
            {
                CloseCardDetailModal();
                return;
            }

            string attSig = (slot != null && slot.supportAttachments != null)
                ? string.Join(",", slot.supportAttachments.Select(a => a.number).ToArray()) : "";
            string cheerSig = (slot != null && slot.attachments != null)
                ? string.Join(",", slot.attachments) : "";
            string liveArtSig = (slot != null && slot.liveArts != null)
                ? string.Join(",", slot.liveArts.Select(a => a.previewDamage + ":" + a.effectiveCost).ToArray()) : "";
            string key = HoloLoc.Code + "|" + cardId + "|" + inspectedDetailSlotKey + "|" + inspectedDetailParentSlotKey + "|" +
                         (slot != null ? (slot.hp + ":" + slot.damage + ":" + slot.rested + ":" + slot.attackBonus + ":" + slot.lockedRest) : "noslot") + "|" +
                         cheerSig + "|" + attSig + "|" + liveArtSig;
            if (!force && key == renderedCardDetailKey) return;
            renderedCardDetailKey = key;

            // Header badge + Back button + matching top accent
            if (hasParent)
            {
                if (cardDetailTopAccent != null) cardDetailTopAccent.color = HoloTheme.Hex("#D97706");
                cardDetailOwnerBadgeBg.color = new Color(0.98f, 0.91f, 0.78f, 0.85f);
                cardDetailOwnerBadgeText.color = HoloTheme.Hex("#9A3412");
                cardDetailOwnerBadgeText.text = HoloLoc.T("detail.equipped_attachment");
                cardDetailBackBtn.gameObject.SetActive(true);
                string hostShort = string.IsNullOrEmpty(inspectedDetailParentLabel) ? HoloLoc.T("detail.host_default") : inspectedDetailParentLabel;
                if (hostShort.Length > 18) hostShort = hostShort.Substring(0, 16) + "…";
                cardDetailBackBtn.SetText(HoloLoc.F("detail.back_to_host", hostShort));
            }
            else if (!string.IsNullOrEmpty(inspectedDetailSlotKey))
            {
                cardDetailBackBtn.gameObject.SetActive(false);
                if (isOwn)
                {
                    if (cardDetailTopAccent != null) cardDetailTopAccent.color = HoloTheme.SkyPrimary;
                    cardDetailOwnerBadgeBg.color = HoloTheme.SkyBadgeFill;
                    cardDetailOwnerBadgeText.color = HoloTheme.SkyDeep;
                    cardDetailOwnerBadgeText.text = (state.humanName ?? HoloLoc.T("playmat.you")).ToUpperInvariant() + " · " + HoloLoc.ZoneLabel(zoneName).ToUpperInvariant();
                }
                else
                {
                    if (cardDetailTopAccent != null) cardDetailTopAccent.color = HoloTheme.Hex("#E11D48");
                    cardDetailOwnerBadgeBg.color = new Color(0.99f, 0.88f, 0.90f, 0.92f);
                    cardDetailOwnerBadgeText.color = HoloTheme.Hex("#BE123C");
                    cardDetailOwnerBadgeText.text = (state.botName ?? HoloLoc.T("playmat.opponent")).ToUpperInvariant() + " · " + HoloLoc.ZoneLabel(zoneName).ToUpperInvariant();
                }
            }
            else
            {
                if (cardDetailTopAccent != null) cardDetailTopAccent.color = HoloTheme.SkyPrimary;
                cardDetailBackBtn.gameObject.SetActive(false);
                cardDetailOwnerBadgeBg.color = HoloTheme.SkyBadgeFill;
                cardDetailOwnerBadgeText.color = HoloTheme.SkyDeep;
                cardDetailOwnerBadgeText.text = HoloLoc.T("detail.card_details");
            }

            // Enlarged art + identity
            cardDetailArtImage.sprite = CardSprite(cardId);
            cardDetailTitle.text = HoloLoc.CardDisplayName(info, cardId);

            string subtypeStr = !string.IsNullOrEmpty(info.support_subtype) ? (" · " + HoloLoc.SupportSubtypeName(info.support_subtype)) : "";
            string buzzStr = info.is_buzz ? HoloLoc.T("detail.buzz_meta") : "";
            string batonStr = string.Equals(info.card_type, "holomem", StringComparison.OrdinalIgnoreCase)
                ? HoloLoc.F("detail.baton_meta", info.baton_pass_cost) : "";
            string stats = HoloLoc.CardTypeName(info.card_type) +
                subtypeStr +
                (info.limited ? " · LIMITED" : "") +
                (string.IsNullOrEmpty(info.bloom_level) ? "" : " · " + FormatBloomLevel(info.bloom_level)) +
                buzzStr +
                batonStr +
                (info.life > 0 ? " · " + HoloLoc.F("inspector.life_fmt", info.life) : "");
            cardDetailMeta.text = info.card_id + "  ·  " + stats;

            string[] cols = info.colors ?? new string[0];
            for (int i = 0; i < cardDetailColorIcons.Count; i++)
            {
                bool show = i < cols.Length;
                cardDetailColorIcons[i].gameObject.SetActive(show);
                if (show) cardDetailColorIcons[i].sprite = ColourIconSprite(cols[i]);
            }

            // Live stage status box
            bool showStatus = slot != null;
            cardDetailStatusBox.SetActive(showStatus);
            if (showStatus)
            {
                int maxHp = slot.hp > 0 ? slot.hp : info.hp;
                int remHp = maxHp > 0 ? Mathf.Max(0, maxHp - slot.damage) : 0;
                cardDetailHpRow.SetActive(maxHp > 0);
                if (maxHp > 0)
                {
                    float ratio = Mathf.Clamp01(remHp / (float)maxHp);
                    cardDetailHpFill.color = ratio > 0.58f ? HoloTheme.HpGood : (ratio > 0.28f ? HoloTheme.HpMid : HoloTheme.HpLow);
                    cardDetailHpFill.rectTransform.anchorMax = new Vector2(Mathf.Max(0.08f, ratio), 1f);
                    cardDetailHpLabel.text = "HP  " + remHp + " / " + maxHp;
                }
                cardDetailRestedPill.SetActive(slot.rested);

                List<AttachedCheer> slotCheers = null;
                if (!attached.TryGetValue(slot, out slotCheers))
                    slotCheers = AttachedCheer.Read(slot, catalog);
                bool fwmcRedAsBlue = false;
                if (state != null)
                {
                    Side ownerSide = isOwn ? state.human : state.bot;
                    string dn = info.display_name_en ?? "";
                    fwmcRedAsBlue = ownerSide != null && ownerSide.oshi == "hBP08-003" &&
                        (dn.IndexOf("Fuwawa", StringComparison.OrdinalIgnoreCase) >= 0 ||
                         dn.IndexOf("Mococo", StringComparison.OrdinalIgnoreCase) >= 0 ||
                         dn.IndexOf("FUWAMOCO", StringComparison.OrdinalIgnoreCase) >= 0);
                }
                cardDetailCheerLabel.text = (slotCheers == null || slotCheers.Count == 0)
                    ? HoloLoc.T("inspector.cheer_none")
                    : HoloLoc.T("detail.cheer_prefix") + string.Join(" · ", slotCheers.Select(g =>
                        HoloLoc.ColorName(g.ColorName) + " ×" + g.Count +
                        (fwmcRedAsBlue && string.Equals(g.ColorName, "red", StringComparison.OrdinalIgnoreCase) ? HoloLoc.T("detail.also_blue") : "")).ToArray());

                int supCount = slot.supportAttachments != null ? slot.supportAttachments.Length : 0;
                var statusParts = new List<string>();
                if (slot.attackBonus != 0)
                    statusParts.Add(HoloLoc.F("detail.arts_buff", (slot.attackBonus > 0 ? "+" : "") + slot.attackBonus));
                if (slot.lockedRest)
                    statusParts.Add(HoloLoc.T("detail.wont_unrest"));
                if (slot.chickenArmed)
                    statusParts.Add(HoloLoc.T("detail.chicken_armed"));
                if (supCount > 0)
                {
                    var typeCounts = slot.supportAttachments
                        .GroupBy(a => string.IsNullOrEmpty(a.subtype) ? "Support" : a.subtype)
                        .Select(g => HoloLoc.SupportSubtypeName(g.Key) + " ×" + g.Count())
                        .ToArray();
                    statusParts.Add(HoloLoc.T("detail.equipped_prefix") + string.Join(" · ", typeCounts));
                }
                cardDetailAttachSummaryLabel.text = statusParts.Count > 0
                    ? string.Join("  ·  ", statusParts.ToArray())
                    : HoloLoc.T("detail.attachments_none");
            }

            // Rebuild scrollable right column
            for (int i = cardDetailScrollContent.childCount - 1; i >= 0; i--)
                Destroy(cardDetailScrollContent.GetChild(i).gameObject);

            // 0) TAGS & TRAITS strip (#Tags, Baton Pass cost, Buzz)
            string[] cardTags = HoloLoc.CardTags(info);
            if ((cardTags != null && cardTags.Length > 0) || info.is_buzz || string.Equals(info.card_type, "holomem", StringComparison.OrdinalIgnoreCase))
            {
                var traitCard = theme.CreateImage("DetailTraitsCard", cardDetailScrollContent, theme.RoundedBox,
                    new Color(0.94f, 0.98f, 1f, 0.92f), true, false);
                var traitRim = theme.CreateImage("Rim", traitCard.transform, theme.RoundedOutline,
                    new Color(0.50f, 0.76f, 0.94f, 0.55f), true, false);
                HoloTheme.Stretch(traitRim.rectTransform);
                traitRim.gameObject.AddComponent<LayoutElement>().ignoreLayout = true;

                var traitVlg = traitCard.gameObject.AddComponent<VerticalLayoutGroup>();
                traitVlg.spacing = 4f;
                traitVlg.padding = new RectOffset(14, 14, 8, 9);
                traitVlg.childControlWidth = true;
                traitVlg.childControlHeight = true;
                traitVlg.childForceExpandWidth = true;
                traitVlg.childForceExpandHeight = false;

                var traitParts = new List<string>();
                if (cardTags != null && cardTags.Length > 0)
                    traitParts.Add("<b><color=#0369A1>" + HoloLoc.T("detail.tags_label") + "</color></b> " + string.Join("  ", cardTags));
                if (string.Equals(info.card_type, "holomem", StringComparison.OrdinalIgnoreCase))
                    traitParts.Add("<b><color=#0369A1>" + HoloLoc.T("detail.baton_pass_label") + "</color></b> " + HoloLoc.F("detail.baton_pass_cheer", info.baton_pass_cost));
                if (info.is_buzz)
                    traitParts.Add(HoloLoc.T("detail.buzz_trait"));

                theme.CreateText("TraitBody", traitCard.transform, string.Join("   ·   ", traitParts.ToArray()),
                    12.5f, HoloTheme.InkPrimary, FontStyles.Normal, TextAlignmentOptions.MidlineLeft, true);
            }

            // 1) SKILLS & EFFECTS box
            var fxCard = theme.CreateImage("DetailEffectsCard", cardDetailScrollContent, theme.RoundedBox,
                new Color(1f, 1f, 1f, 0.90f), true, false);
            var fxRim = theme.CreateImage("Rim", fxCard.transform, theme.RoundedOutline,
                new Color(0.50f, 0.76f, 0.94f, 0.55f), true, false);
            HoloTheme.Stretch(fxRim.rectTransform);
            var fxRimLe = fxRim.gameObject.AddComponent<LayoutElement>();
            fxRimLe.ignoreLayout = true;

            var fxVlg = fxCard.gameObject.AddComponent<VerticalLayoutGroup>();
            fxVlg.spacing = 6f;
            fxVlg.padding = new RectOffset(14, 14, 10, 12);
            fxVlg.childControlWidth = true;
            fxVlg.childControlHeight = true;
            fxVlg.childForceExpandWidth = true;
            fxVlg.childForceExpandHeight = false;

            var fxHead = theme.CreateText("Head", fxCard.transform, HoloLoc.T("inspector.skills_effects"), 11f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            var fxBody = theme.CreateText("Body", fxCard.transform, HoloLoc.FormatCardSummary(HoloLoc.CardSummary(info)),
                13.4f, HoloTheme.InkPrimary, FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
            fxBody.lineSpacing = 5f;
            fxBody.paragraphSpacing = 8f;

            // 2) ATTACHED TOOLS / MASCOTS / FANS (shown prominently with full justified descriptions & clickable enlarged view!)
            if (slot != null && slot.supportAttachments != null && slot.supportAttachments.Length > 0)
            {
                var attHead = theme.CreateText("AttachSectionHead", cardDetailScrollContent,
                    HoloLoc.F("detail.attached_section", slot.supportAttachments.Length),
                    11.2f, HoloTheme.Hex("#B45309"), FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                var attHeadLe = attHead.gameObject.AddComponent<LayoutElement>();
                attHeadLe.minHeight = 20f;
                attHeadLe.preferredHeight = 20f;

                string hostKey = inspectedDetailSlotKey;
                string hostName = HoloLoc.CardDisplayName(info, cardId);

                var grouped = slot.supportAttachments.GroupBy(a => a.number).ToArray();
                foreach (var grp in grouped)
                {
                    var att = grp.First();
                    int cnt = grp.Count();
                    CardInfo attInfo;
                    catalog.TryGetValue(att.number, out attInfo);

                    var attCard = theme.CreateImage("AttachCard_" + att.number, cardDetailScrollContent, theme.RoundedBox,
                        new Color(1f, 0.99f, 0.96f, 0.94f), true, true);
                    var attRim = theme.CreateImage("Rim", attCard.transform, theme.RoundedOutline,
                        new Color(0.92f, 0.66f, 0.34f, 0.68f), true, false);
                    HoloTheme.Stretch(attRim.rectTransform);
                    attRim.gameObject.AddComponent<LayoutElement>().ignoreLayout = true;

                    var rowHlg = attCard.gameObject.AddComponent<HorizontalLayoutGroup>();
                    rowHlg.spacing = 14f;
                    rowHlg.padding = new RectOffset(12, 14, 10, 10);
                    rowHlg.childAlignment = TextAnchor.UpperLeft;
                    rowHlg.childControlWidth = true;
                    rowHlg.childControlHeight = true;
                    rowHlg.childForceExpandWidth = false;
                    rowHlg.childForceExpandHeight = false;

                    // Support thumbnail (76x106)
                    var thumbRt = HoloTheme.CreateRect("Thumb", attCard.transform);
                    var thumbLe = thumbRt.gameObject.AddComponent<LayoutElement>();
                    thumbLe.minWidth = 76f;
                    thumbLe.preferredWidth = 76f;
                    thumbLe.minHeight = 106f;
                    thumbLe.preferredHeight = 106f;
                    var thumbFace = theme.CreateImage("Face", thumbRt, CardSprite(att.number), Color.white, false, false);
                    thumbFace.preserveAspect = true;
                    HoloTheme.Stretch(thumbFace.rectTransform);

                    // Right details stack
                    var textCol = HoloTheme.CreateRect("Details", attCard.transform);
                    var textColLe = textCol.gameObject.AddComponent<LayoutElement>();
                    textColLe.flexibleWidth = 1f;
                    var textVlg = textCol.gameObject.AddComponent<VerticalLayoutGroup>();
                    textVlg.spacing = 5f;
                    textVlg.childControlWidth = true;
                    textVlg.childControlHeight = true;
                    textVlg.childForceExpandWidth = true;
                    textVlg.childForceExpandHeight = false;

                    // Title + Subtype badge + ×N
                    string st = string.IsNullOrEmpty(att.subtype) ? "Support" : att.subtype;
                    string stLower = st.ToLowerInvariant();
                    string badgeHex = stLower == "tool" ? "#0369A1" : (stLower == "mascot" ? "#D97706" : (stLower == "fan" ? "#DB2777" : "#334155"));
                    string attDisplayName = attInfo != null ? HoloLoc.CardDisplayName(attInfo, att.name) : att.name;
                    string countSuffix = cnt > 1 ? ("  <color=#0284C7>×" + cnt + "</color>") : "";
                    string headerRich = attDisplayName + countSuffix + "   <size=11.5><color=" + badgeHex + ">[" + HoloLoc.SupportSubtypeName(st) + "]</color>  <color=#64748B>" + att.number + "</color></size>";

                    var attTitleTxt = theme.CreateText("AttTitle", textCol, headerRich, 14.5f, HoloTheme.InkPrimary,
                        FontStyles.Bold, TextAlignmentOptions.MidlineLeft, true);

                    string rawSummary = attInfo != null ? HoloLoc.CardSummary(attInfo) : "";
                    var attDescTxt = theme.CreateText("AttDesc", textCol, HoloLoc.FormatCardSummary(rawSummary),
                        12.6f, HoloTheme.InkPrimary, FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
                    attDescTxt.lineSpacing = 4.5f;
                    attDescTxt.paragraphSpacing = 6f;

                    var zoomHint = theme.CreateText("ZoomHint", textCol, HoloLoc.T("detail.click_inspect"),
                        10.8f, HoloTheme.SkyDeep, FontStyles.Italic, TextAlignmentOptions.MidlineLeft, false);

                    string capturedAttId = att.number;
                    var relay = attCard.gameObject.AddComponent<HoloPointerRelay>();
                    relay.onClick = pev =>
                    {
                        if (pev == null || pev.button == PointerEventData.InputButton.Left)
                            OpenCardDetailModal("", capturedAttId, hostKey, hostName);
                    };
                }
            }

            // 3) ARTS section
            var arts = info.arts ?? new ArtInfo[0];
            if (arts.Length > 0)
            {
                var artsHead = theme.CreateText("DetailArtsHead", cardDetailScrollContent, HoloLoc.T("inspector.arts"), 11f, HoloTheme.SkyDeep,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                var artsHeadLe = artsHead.gameObject.AddComponent<LayoutElement>();
                artsHeadLe.minHeight = 18f;
                artsHeadLe.preferredHeight = 18f;

                for (int i = 0; i < arts.Length; i++)
                {
                    var art = arts[i];
                    LiveArtInfo liveArt = (slot != null && slot.liveArts != null)
                        ? Array.Find(slot.liveArts, la => la.artIndex == i)
                        : null;
                    bool hasLiveMod = liveArt != null && (!string.IsNullOrEmpty(liveArt.damageBreakdown) &&
                        (liveArt.previewDamage != liveArt.baseDamage || liveArt.costModified || liveArt.hasRandomBonus));
                    var artRow = theme.CreateImage("DetailArt_" + i, cardDetailScrollContent, theme.RoundedBox,
                        new Color(1f, 1f, 1f, 0.92f), true, false);
                    var artLe = artRow.gameObject.AddComponent<LayoutElement>();
                    float rowH = (liveArt != null && !string.IsNullOrEmpty(liveArt.damageBreakdown)) ? 68f : 52f;
                    artLe.minHeight = rowH;
                    artLe.preferredHeight = rowH;

                    var artRim = theme.CreateImage("Rim", artRow.transform, theme.RoundedOutline,
                        hasLiveMod ? HoloTheme.SkyPrimary : new Color(0.50f, 0.76f, 0.95f, 0.62f), true, false);
                    HoloTheme.Stretch(artRim.rectTransform);

                    string artLabel = HoloLoc.ArtName(art, i + 1);
                    string dmgLabel = artLabel + " · <color=#0284C7>" + art.printed_damage + "</color>";
                    if (liveArt != null && !string.IsNullOrEmpty(liveArt.damageBreakdown))
                    {
                        string arrow = liveArt.previewDamage > liveArt.baseDamage ? " ↑" : (liveArt.previewDamage < liveArt.baseDamage ? " ↓" : "");
                        string randTilde = liveArt.hasRandomBonus ? "~" : "";
                        string colHex = liveArt.previewDamage > liveArt.baseDamage ? "#059669" : (liveArt.previewDamage < liveArt.baseDamage ? "#DC2626" : "#0284C7");
                        dmgLabel = artLabel + " · <color=" + colHex + ">" + liveArt.previewDamage + randTilde + arrow + "</color>" +
                            (liveArt.previewDamage != liveArt.baseDamage ? (" <size=11.5><color=#64748B>" + HoloLoc.F("detail.base_dmg", art.printed_damage) + "</color></size>") : "");
                    }
                    var aTitle = theme.CreateText("Title", artRow.transform, dmgLabel,
                        14f, HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                    HoloTheme.PlaceTopLeft(aTitle.rectTransform, 14f, 5f, 410f, 22f);

                    var costs = art.cost ?? new CostInfo[0];
                    int totalIcons = costs.Sum(c => c.amount);
                    string printedCostText = totalIcons == 0
                        ? HoloLoc.T("art.free")
                        : string.Join(" + ", costs.Select(c => c.amount + " " + HoloLoc.ColorName(c.color)).ToArray());
                    string costColorHex = (liveArt != null && liveArt.costDelta > 0) ? "#DC2626" : "#059669";
                    string costArrow = (liveArt != null && liveArt.costDelta > 0) ? " ↑" : ((liveArt != null && liveArt.costDelta < 0) ? " ↓" : "");
                    string costText = (liveArt != null && liveArt.costModified && !string.IsNullOrEmpty(liveArt.effectiveCost))
                        ? ("<color=" + costColorHex + ">" + HoloLoc.F("detail.live_cost", liveArt.effectiveCost + costArrow) + "</color>  <color=#64748B>" + HoloLoc.F("detail.printed_cost", printedCostText) + "</color>")
                        : printedCostText;

                    var aCost = theme.CreateText("Cost", artRow.transform, costText, 11.8f, HoloTheme.InkSecondary,
                        FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                    HoloTheme.PlaceTopLeft(aCost.rectTransform, 14f, 27f, 420f, 18f);

                    if (liveArt != null && !string.IsNullOrEmpty(liveArt.damageBreakdown))
                    {
                        var aBreak = theme.CreateText("Breakdown", artRow.transform, HoloLoc.F("detail.live_vs_opp", liveArt.damageBreakdown),
                            11f, HoloTheme.SkyDeep, FontStyles.Normal, TextAlignmentOptions.MidlineLeft, false);
                        HoloTheme.PlaceTopLeft(aBreak.rectTransform, 14f, 46f, 440f, 17f);
                    }

                    if (totalIcons == 0)
                    {
                        var freeIc = theme.CreateImage("Free", artRow.transform, TableSprite("costfree"), Color.white, false, false);
                        freeIc.preserveAspect = true;
                        HoloTheme.PlaceTopLeft(freeIc.rectTransform, 540f, 14f, 22f, 26f);
                    }
                    else
                    {
                        float iconX = 562f - Mathf.Min(6, totalIcons) * 21f;
                        int drawn = 0;
                        foreach (var cost in costs)
                        {
                            Sprite sp = ColourIconSprite(cost.color);
                            for (int n = 0; n < cost.amount && drawn < 6; n++, drawn++)
                            {
                                var ic = theme.CreateImage("CostIc_" + drawn, artRow.transform, sp, Color.white, false, false);
                                ic.preserveAspect = true;
                                HoloTheme.PlaceTopLeft(ic.rectTransform, iconX, 14f, 19f, 24f);
                                iconX += 21f;
                            }
                        }
                    }
                }
            }

            Canvas.ForceUpdateCanvases();
            LayoutRebuilder.ForceRebuildLayoutImmediate(cardDetailScrollContent);
            if (cardDetailScrollRect != null) cardDetailScrollRect.verticalNormalizedPosition = 1f;
        }
    }
}
