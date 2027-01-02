using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Holobot
{
    public enum CardFocusState { None, Eligible, Selected }
    public enum HoloButtonKind { Neutral, PrimarySky, SelectedSky, Subtle, WarmAction, ConfirmDanger }

    /// <summary>
    /// Smooth animated tactile frosted-acrylic round/capsule uGUI button with hover preview callback.
    /// </summary>
    public sealed class HoloButton : MonoBehaviour,
        IPointerEnterHandler, IPointerExitHandler, IPointerDownHandler, IPointerUpHandler, IPointerClickHandler
    {
        public Image shadow;
        public Image background;
        public Image border;
        public Image iconImage;
        public TextMeshProUGUI label;
        public HoloButtonKind kind = HoloButtonKind.Neutral;
        public bool interactable = true;
        public Action onClick;
        public Action onHoverEnter;

        bool hovered, pressed;
        float currentScale = 1f;

        public static HoloButton Create(HoloTheme theme, string name, Transform parent, string text,
            HoloButtonKind buttonKind = HoloButtonKind.Neutral, float fontSize = 14f, Sprite icon = null)
        {
            var rt = HoloTheme.CreateRect(name, parent);

            // Tactile cerulean soft drop shadow behind every rounded button
            var shadowImg = theme.CreateImage("Shadow", rt, theme.PanelShadow,
                new Color(0.03f, 0.22f, 0.42f, 0.18f), true, false);
            HoloTheme.Stretch(shadowImg.rectTransform, -6f, -8f, -6f, -3f);

            // Full-round textured glass capsule body
            var bg = rt.gameObject.AddComponent<Image>();
            bg.sprite = theme.ButtonCapsule;
            bg.type = Image.Type.Sliced;
            bg.raycastTarget = true;

            var outlineImg = theme.CreateImage("Border", rt, theme.ButtonCapsuleRim,
                HoloTheme.ButtonNeutralBorder, true, false);
            HoloTheme.Stretch(outlineImg.rectTransform);

            Image iconImg = null;
            float leftInset = 14f;
            if (icon != null)
            {
                iconImg = theme.CreateImage("Icon", rt, icon, Color.white, false, false);
                iconImg.preserveAspect = true;
                iconImg.rectTransform.anchorMin = new Vector2(0f, 0.5f);
                iconImg.rectTransform.anchorMax = new Vector2(0f, 0.5f);
                iconImg.rectTransform.pivot = new Vector2(0f, 0.5f);
                iconImg.rectTransform.anchoredPosition = new Vector2(10f, 0f);
                iconImg.rectTransform.sizeDelta = new Vector2(32f, 22f);
                leftInset = 46f;
            }

            var txt = theme.CreateText("Label", rt, text, fontSize, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.Center, true);
            HoloTheme.Stretch(txt.rectTransform, leftInset, 3f, 14f, 3f);

            var btn = rt.gameObject.AddComponent<HoloButton>();
            btn.shadow = shadowImg;
            btn.background = bg;
            btn.border = outlineImg;
            btn.iconImage = iconImg;
            btn.label = txt;
            btn.SetKind(buttonKind);
            return btn;
        }

        public static HoloButton CreateRound(HoloTheme theme, string name, Transform parent, string text,
            HoloButtonKind buttonKind = HoloButtonKind.PrimarySky, float fontSize = 13f)
        {
            var rt = HoloTheme.CreateRect(name, parent);

            // Smooth circular radial shadow (zero square corners behind the round End-Step orb!)
            var shadowImg = theme.CreateImage("Shadow", rt, theme.RoundShadow,
                new Color(0.02f, 0.16f, 0.34f, 0.34f), false, false);
            shadowImg.preserveAspect = true;
            HoloTheme.Stretch(shadowImg.rectTransform, -10f, -13f, -10f, -7f);

            var bg = rt.gameObject.AddComponent<Image>();
            bg.sprite = theme.RoundMedallion;
            bg.type = Image.Type.Simple;
            bg.preserveAspect = true;
            bg.raycastTarget = true;

            var outlineImg = theme.CreateImage("Border", rt, theme.RoundMedallionRim,
                HoloTheme.ButtonWarmBorder, false, false);
            outlineImg.preserveAspect = true;
            HoloTheme.Stretch(outlineImg.rectTransform);

            var txt = theme.CreateText("Label", rt, text, fontSize, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, true);
            HoloTheme.Stretch(txt.rectTransform, 8f, 6f, 8f, 6f);

            var btn = rt.gameObject.AddComponent<HoloButton>();
            btn.shadow = shadowImg;
            btn.background = bg;
            btn.border = outlineImg;
            btn.label = txt;
            btn.SetKind(buttonKind);
            return btn;
        }

        public void SetKind(HoloButtonKind nextKind)
        {
            kind = nextKind;
            ApplyVisuals(true);
        }

        public void SetText(string text)
        {
            if (label != null && label.text != text) label.text = text;
        }

        void Update()
        {
            float targetScale = !interactable ? 1f : (pressed ? 0.962f : (hovered ? 1.032f : 1f));
            currentScale = Mathf.Lerp(currentScale, targetScale, Mathf.Clamp01(Time.unscaledDeltaTime * 20f));
            transform.localScale = new Vector3(currentScale, currentScale, 1f);
            ApplyVisuals(false);
        }

        void ApplyVisuals(bool immediate)
        {
            Color targetBg, targetBorder, targetText;
            switch (kind)
            {
                case HoloButtonKind.PrimarySky:
                    targetBg = hovered ? HoloTheme.ButtonPrimaryHover : HoloTheme.ButtonPrimaryFill;
                    targetBorder = new Color(1f, 1f, 1f, 0.35f);
                    targetText = Color.white;
                    break;
                case HoloButtonKind.SelectedSky:
                    targetBg = HoloTheme.SkyCardSelectedFill;
                    targetBorder = HoloTheme.SkyPrimary;
                    targetText = HoloTheme.SkyDeep;
                    break;
                case HoloButtonKind.WarmAction:
                    targetBg = hovered ? HoloTheme.ButtonWarmHover : HoloTheme.ButtonWarmFill;
                    targetBorder = HoloTheme.ButtonWarmBorder;
                    targetText = Color.white;
                    break;
                case HoloButtonKind.ConfirmDanger:
                    targetBg = hovered ? HoloTheme.ButtonConfirmHover : HoloTheme.ButtonConfirmFill;
                    targetBorder = HoloTheme.ButtonConfirmBorder;
                    targetText = Color.white;
                    break;
                case HoloButtonKind.Subtle:
                    targetBg = hovered ? HoloTheme.SkyBadgeFill : new Color(1f, 1f, 1f, 0.45f);
                    targetBorder = new Color(0.55f, 0.80f, 0.96f, 0.35f);
                    targetText = HoloTheme.InkSecondary;
                    break;
                default:
                    targetBg = hovered ? HoloTheme.ButtonNeutralHover : HoloTheme.ButtonNeutralFill;
                    targetBorder = hovered ? HoloTheme.SkyBright : HoloTheme.ButtonNeutralBorder;
                    targetText = HoloTheme.InkPrimary;
                    break;
            }

            if (!interactable)
            {
                targetBg.a *= 0.55f;
                targetBorder.a *= 0.35f;
                targetText = HoloTheme.InkMuted;
            }

            float k = immediate ? 1f : Mathf.Clamp01(Time.unscaledDeltaTime * 16f);
            if (background != null) background.color = Color.Lerp(background.color, targetBg, k);
            if (border != null) border.color = Color.Lerp(border.color, targetBorder, k);
            if (label != null) label.color = Color.Lerp(label.color, targetText, k);
        }

        void OnDisable()
        {
            hovered = false;
            pressed = false;
            currentScale = 1f;
            transform.localScale = Vector3.one;
        }

        public void OnPointerEnter(PointerEventData eventData)
        {
            hovered = true;
            if (onHoverEnter != null) onHoverEnter();
        }

        public void OnPointerExit(PointerEventData eventData)
        {
            hovered = false;
            pressed = false;
        }

        public void OnPointerDown(PointerEventData eventData)
        {
            if (interactable && eventData.button == PointerEventData.InputButton.Left) pressed = true;
        }

        public void OnPointerUp(PointerEventData eventData)
        {
            pressed = false;
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (interactable && eventData.button == PointerEventData.InputButton.Left && onClick != null)
                onClick();
        }
    }

    /// <summary>
    /// Interactive stage slot on the cerulean playmat well (Center, Collab, Oshi, Back1..Back5)
    /// supporting smooth 90-degree Rested card rotation, breathing Cyan/Gold aura, and upright HP/Cheer capsule.
    /// </summary>
    public sealed class HoloStageSlotView : MonoBehaviour,
        IPointerEnterHandler, IPointerExitHandler, IPointerClickHandler
    {
        public string slotKey;
        public string zoneLabel;
        public bool isOshi;

        public RectTransform root;
        public Image slotGuide;
        public TextMeshProUGUI emptyLabel;

        public RectTransform cardPivot;
        public Image auraImage;
        public readonly List<Image> cheerPeeks = new List<Image>();
        public readonly List<Image> supportPeeks = new List<Image>();
        public Image cardShadow;
        public Image cardFace;
        public Action<string> onHoverExitSlot;

        public Image topZoneTagBg;
        public TextMeshProUGUI topZoneTagText;
        public Image restedBadgeBg;
        public TextMeshProUGUI restedBadgeText;

        // Compact Top-Right Tool / Mascot / Fan Micro-Badges (T / M / F)
        public readonly List<Image> supportBadgeBgs = new List<Image>();
        public readonly List<TextMeshProUGUI> supportBadgeLabels = new List<TextMeshProUGUI>();

        // Pre-Attack Live Damage Preview Pill (shown on glowing opponent targets when aiming an Art!)
        public Image damagePreviewBg;
        public TextMeshProUGUI damagePreviewLabel;

        // Top-Left Temporary +ATK Buff / Status Micro-Badges (+30 ATK, LOCKED, OSHI USED, SP USED)
        public Image atkBuffBadgeBg;
        public TextMeshProUGUI atkBuffBadgeText;
        public Image statusMicroBadgeBg;
        public TextMeshProUGUI statusMicroBadgeText;

        public RectTransform statCapsule;
        public RectTransform cheerChipRow;
        public readonly List<GameObject> cheerChipRoots = new List<GameObject>();
        public readonly List<Image> cheerChipIcons = new List<Image>();
        public readonly List<TextMeshProUGUI> cheerChipCounts = new List<TextMeshProUGUI>();
        public GameObject hpBarGroup;
        public Image hpFill;
        public TextMeshProUGUI hpLabel;

        public Action<string> onHoverSlot;
        public Action<string, PointerEventData> onClickSlot;
        public Action<string, PointerEventData> onRightClickSlot;

        bool occupied;
        bool rested;
        bool clickable;
        bool hovered;
        bool dropTarget;
        CardFocusState focus = CardFocusState.None;

        float animLift;
        float animAngle;
        float animScale = 1f;
        float animHpRatio = 1f;
        Vector2 combatOffset;

        public static HoloStageSlotView Create(HoloTheme theme, Transform parent, string key, string displayZone,
            float centerX, float centerY, float cardW = 96f, float cardH = 134f, bool oshiSlot = false)
        {
            var rt = HoloTheme.CreateRect("Slot_" + key.Replace('/', '_'), parent);
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0.5f, 0.5f);
            rt.anchoredPosition = new Vector2(centerX, -centerY);
            rt.sizeDelta = new Vector2(cardW, cardH);

            // Hitbox graphic so empty drop targets and occupied cards receive pointer events
            var hitGraphic = rt.gameObject.AddComponent<Image>();
            hitGraphic.color = Color.clear;
            hitGraphic.raycastTarget = true;

            var view = rt.gameObject.AddComponent<HoloStageSlotView>();
            view.root = rt;
            view.slotKey = key;
            view.zoneLabel = displayZone;
            view.isOshi = oshiSlot;

            // Permanent translucent slot guide
            view.slotGuide = theme.CreateImage("SlotGuide", rt, theme.RoundedOutline, HoloTheme.SlotIdleColor, true, false);
            HoloTheme.Stretch(view.slotGuide.rectTransform);

            view.emptyLabel = theme.CreateText("EmptyLabel", rt, HoloLoc.ZoneSlotEmptyLabel(displayZone), 12.5f,
                new Color(0.84f, 0.95f, 1f, 0.55f), FontStyles.Bold, TextAlignmentOptions.Center, true);
            HoloTheme.Stretch(view.emptyLabel.rectTransform, 4f, 4f, 4f, 4f);

            // Animated card pivot (rotates -90 deg when Rested, lifts on focus/hover)
            view.cardPivot = HoloTheme.CreateRect("CardPivot", rt);
            view.cardPivot.sizeDelta = new Vector2(cardW, cardH);

            view.auraImage = theme.CreateImage("Aura", view.cardPivot, theme.CardAura, Color.clear, true, false, theme.WaveAuraMaterial);
            HoloTheme.Stretch(view.auraImage.rectTransform, -26f, -26f, -26f, -26f);
            view.auraImage.gameObject.SetActive(false);

            for (int i = 0; i < 3; i++)
            {
                int depth = 2 - i;
                var peek = theme.CreateImage("CheerPeek_" + i, view.cardPivot, null, new Color(1f, 1f, 1f, 0.94f), false, false);
                peek.preserveAspect = true;
                peek.rectTransform.sizeDelta = new Vector2(cardW, cardH);
                peek.rectTransform.anchoredPosition = new Vector2(5f + depth * 4f, -3f - depth * 2.5f);
                peek.gameObject.SetActive(false);
                view.cheerPeeks.Add(peek);
            }

            // Generous left-edge peeks for attached Tools / Mascots / Fans so players can directly see which tools are equipped!
            for (int i = 0; i < 3; i++)
            {
                int depth = 2 - i;
                var speek = theme.CreateImage("SupportPeek_" + i, view.cardPivot, null, new Color(1f, 1f, 1f, 0.98f), false, false);
                speek.preserveAspect = true;
                speek.rectTransform.sizeDelta = new Vector2(cardW, cardH);
                speek.rectTransform.anchoredPosition = new Vector2(-24f - depth * 13f, -2f - depth * 4f);
                speek.rectTransform.localRotation = Quaternion.Euler(0f, 0f, 2.2f + depth * 1.8f);
                speek.gameObject.SetActive(false);
                view.supportPeeks.Add(speek);
            }

            view.cardShadow = theme.CreateImage("CardShadow", view.cardPivot, theme.PanelShadow,
                new Color(0.02f, 0.10f, 0.22f, 0.42f), true, false);
            HoloTheme.Stretch(view.cardShadow.rectTransform, -8f, -10f, -8f, -6f);

            view.cardFace = theme.CreateImage("CardFace", view.cardPivot, null, Color.white, false, false);
            view.cardFace.preserveAspect = true;
            HoloTheme.Stretch(view.cardFace.rectTransform);

            // Top sleek micro-tag for named zones (Center / Collab / Oshi) tucked neatly at top edge
            view.topZoneTagBg = theme.CreateImage("ZoneTag", rt, theme.Pill, HoloTheme.CardZonePill, true, false);
            view.topZoneTagBg.rectTransform.anchorMin = new Vector2(0.5f, 1f);
            view.topZoneTagBg.rectTransform.anchorMax = new Vector2(0.5f, 1f);
            view.topZoneTagBg.rectTransform.pivot = new Vector2(0.5f, 1f);
            view.topZoneTagBg.rectTransform.anchoredPosition = new Vector2(0f, 5f);
            view.topZoneTagBg.rectTransform.sizeDelta = new Vector2(68f, 17f);
            view.topZoneTagText = theme.CreateText("Text", view.topZoneTagBg.transform, HoloLoc.ZoneLabel(displayZone), 10.5f,
                HoloTheme.InkOnDark, FontStyles.Bold, TextAlignmentOptions.Center, false);
            view.topZoneTagText.enableAutoSizing = true;
            view.topZoneTagText.fontSizeMin = 8.5f;
            view.topZoneTagText.fontSizeMax = 10.5f;
            HoloTheme.Stretch(view.topZoneTagText.rectTransform, 4f, 0f, 4f, 0f);

            // Upright Rested amber badge
            view.restedBadgeBg = theme.CreateImage("RestedBadge", rt, theme.Pill, HoloTheme.RestedBadgeFill, true, false);
            view.restedBadgeBg.rectTransform.anchorMin = new Vector2(0.5f, 1f);
            view.restedBadgeBg.rectTransform.anchorMax = new Vector2(0.5f, 1f);
            view.restedBadgeBg.rectTransform.pivot = new Vector2(0.5f, 1f);
            view.restedBadgeBg.rectTransform.anchoredPosition = new Vector2(0f, -12f);
            view.restedBadgeBg.rectTransform.sizeDelta = new Vector2(70f, 18f);
            view.restedBadgeText = theme.CreateText("Text", view.restedBadgeBg.transform, HoloLoc.T("badge.rested"), 10f,
                Color.white, FontStyles.Bold, TextAlignmentOptions.Center, false);
            view.restedBadgeText.enableAutoSizing = true;
            view.restedBadgeText.fontSizeMin = 8.2f;
            view.restedBadgeText.fontSizeMax = 10f;
            HoloTheme.Stretch(view.restedBadgeText.rectTransform, 3f, 0f, 3f, 0f);
            view.restedBadgeBg.gameObject.SetActive(false);

            // Upright dark-ice bottom capsule for Cheer chips + HP bar (stays upright even when card rotates -90 deg!)
            var capsuleImg = theme.CreateImage("StatCapsule", rt, theme.RoundedBox, HoloTheme.CardStatCapsule, true, false);
            view.statCapsule = capsuleImg.rectTransform;
            view.statCapsule.anchorMin = new Vector2(0.5f, 0f);
            view.statCapsule.anchorMax = new Vector2(0.5f, 0f);
            view.statCapsule.pivot = new Vector2(0.5f, 0f);
            view.statCapsule.anchoredPosition = new Vector2(0f, -5f);
            view.statCapsule.sizeDelta = new Vector2(cardW + 4f, 39f);

            // Cheer chip horizontal row (top half of capsule)
            view.cheerChipRow = HoloTheme.CreateRect("CheerRow", view.statCapsule);
            view.cheerChipRow.anchorMin = new Vector2(0f, 1f);
            view.cheerChipRow.anchorMax = new Vector2(1f, 1f);
            view.cheerChipRow.pivot = new Vector2(0.5f, 1f);
            view.cheerChipRow.anchoredPosition = new Vector2(0f, -2f);
            view.cheerChipRow.sizeDelta = new Vector2(-6f, 16f);
            var hlg = view.cheerChipRow.gameObject.AddComponent<HorizontalLayoutGroup>();
            hlg.childAlignment = TextAnchor.MiddleCenter;
            hlg.spacing = 4f;
            hlg.childControlWidth = false;
            hlg.childControlHeight = false;
            hlg.childForceExpandWidth = false;
            hlg.childForceExpandHeight = false;

            for (int i = 0; i < 3; i++)
            {
                var chipRt = HoloTheme.CreateRect("Chip_" + i, view.cheerChipRow);
                chipRt.sizeDelta = new Vector2(31f, 15f);
                var icon = theme.CreateImage("Medal", chipRt, null, Color.white, false, false);
                icon.preserveAspect = true;
                icon.rectTransform.anchorMin = new Vector2(0f, 0.5f);
                icon.rectTransform.anchorMax = new Vector2(0f, 0.5f);
                icon.rectTransform.pivot = new Vector2(0f, 0.5f);
                icon.rectTransform.anchoredPosition = Vector2.zero;
                icon.rectTransform.sizeDelta = new Vector2(13f, 15f);

                var cnt = theme.CreateText("Count", chipRt, "×1", 11f, Color.white,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                HoloTheme.Stretch(cnt.rectTransform, 14f, 0f, 0f, 0f);

                chipRt.gameObject.SetActive(false);
                view.cheerChipRoots.Add(chipRt.gameObject);
                view.cheerChipIcons.Add(icon);
                view.cheerChipCounts.Add(cnt);
            }

            // HP Bar + text (bottom of capsule; 17px tall + Overflow mode so bold CJK/Latin digits NEVER clip!)
            var hpRoot = HoloTheme.CreateRect("HpGroup", view.statCapsule);
            hpRoot.anchorMin = new Vector2(0f, 0f);
            hpRoot.anchorMax = new Vector2(1f, 0f);
            hpRoot.pivot = new Vector2(0.5f, 0f);
            hpRoot.anchoredPosition = new Vector2(0f, 3f);
            hpRoot.sizeDelta = new Vector2(-8f, 17f);
            view.hpBarGroup = hpRoot.gameObject;

            var hpTrack = theme.CreateImage("Track", hpRoot, theme.Pill, new Color(1f, 1f, 1f, 0.14f), true, false);
            HoloTheme.Stretch(hpTrack.rectTransform);

            view.hpFill = theme.CreateImage("Fill", hpTrack.transform, theme.Pill, HoloTheme.HpGood, false, false);
            view.hpFill.type = Image.Type.Filled;
            view.hpFill.fillMethod = Image.FillMethod.Horizontal;
            view.hpFill.fillOrigin = (int)Image.OriginHorizontal.Left;
            view.hpFill.fillAmount = 1f;
            HoloTheme.Stretch(view.hpFill.rectTransform);

            view.hpLabel = theme.CreateText("HpText", hpRoot, "150/150", 11.2f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            view.hpLabel.overflowMode = TextOverflowModes.Overflow;
            view.hpLabel.enableAutoSizing = true;
            view.hpLabel.fontSizeMin = 8.5f;
            view.hpLabel.fontSizeMax = 11.2f;
            HoloTheme.Stretch(view.hpLabel.rectTransform, 2f, 0f, 2f, 0f);

            // Top-right compact Tool / Mascot / Fan count micro-badges (upright, only shown when count > 0!)
            var supCol = HoloTheme.CreateRect("SupportBadgeCol", rt);
            supCol.anchorMin = new Vector2(1f, 1f);
            supCol.anchorMax = new Vector2(1f, 1f);
            supCol.pivot = new Vector2(1f, 1f);
            supCol.anchoredPosition = new Vector2(6f, -14f);
            supCol.sizeDelta = new Vector2(36f, 58f);
            var svlg = supCol.gameObject.AddComponent<VerticalLayoutGroup>();
            svlg.spacing = 2f;
            svlg.childAlignment = TextAnchor.UpperRight;
            svlg.childControlWidth = false;
            svlg.childControlHeight = false;

            for (int i = 0; i < 3; i++)
            {
                var bg = theme.CreateImage("SupBadge_" + i, supCol, theme.ButtonCapsule, HoloTheme.SkyDeep, true, false);
                bg.rectTransform.sizeDelta = new Vector2(34f, 17f);
                var rim = theme.CreateImage("Rim", bg.transform, theme.ButtonCapsuleRim, new Color(1f, 1f, 1f, 0.75f), true, false);
                HoloTheme.Stretch(rim.rectTransform);
                var lbl = theme.CreateText("Txt", bg.transform, "T1", 10f, Color.white, FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.Stretch(lbl.rectTransform, 2f, 0f, 2f, 0f);
                bg.gameObject.SetActive(false);
                view.supportBadgeBgs.Add(bg);
                view.supportBadgeLabels.Add(lbl);
            }

            // Floating Pre-Attack Damage Preview Pill (shown directly above HP capsule on glowing Art targets!)
            view.damagePreviewBg = theme.CreateImage("DmgPreviewPill", rt, theme.ButtonCapsule,
                new Color(0.84f, 0.14f, 0.22f, 0.96f), true, false);
            view.damagePreviewBg.rectTransform.anchorMin = new Vector2(0.5f, 0.5f);
            view.damagePreviewBg.rectTransform.anchorMax = new Vector2(0.5f, 0.5f);
            view.damagePreviewBg.rectTransform.pivot = new Vector2(0.5f, 0.5f);
            view.damagePreviewBg.rectTransform.anchoredPosition = new Vector2(0f, 4f);
            view.damagePreviewBg.rectTransform.sizeDelta = new Vector2(cardW + 10f, 26f);
            var dmgRim = theme.CreateImage("Rim", view.damagePreviewBg.transform, theme.ButtonCapsuleRim,
                new Color(1f, 0.94f, 0.72f, 0.95f), true, false);
            HoloTheme.Stretch(dmgRim.rectTransform);
            view.damagePreviewLabel = theme.CreateText("Txt", view.damagePreviewBg.transform, "−160 · KO!", 12f,
                Color.white, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(view.damagePreviewLabel.rectTransform, 4f, 0f, 4f, 0f);
            view.damagePreviewBg.gameObject.SetActive(false);

            // Top-Left +ATK / Oshi Used / SP Used micro-badges (upright, unobtrusive)
            view.atkBuffBadgeBg = theme.CreateImage("AtkBuffBadge", rt, theme.ButtonCapsule,
                HoloTheme.Hex("#D97706"), true, false);
            view.atkBuffBadgeBg.rectTransform.anchorMin = new Vector2(0f, 1f);
            view.atkBuffBadgeBg.rectTransform.anchorMax = new Vector2(0f, 1f);
            view.atkBuffBadgeBg.rectTransform.pivot = new Vector2(0f, 1f);
            view.atkBuffBadgeBg.rectTransform.anchoredPosition = new Vector2(-5f, -14f);
            view.atkBuffBadgeBg.rectTransform.sizeDelta = new Vector2(62f, 17f);
            var atkRim = theme.CreateImage("Rim", view.atkBuffBadgeBg.transform, theme.ButtonCapsuleRim, new Color(1f, 1f, 1f, 0.8f), true, false);
            HoloTheme.Stretch(atkRim.rectTransform);
            view.atkBuffBadgeText = theme.CreateText("Txt", view.atkBuffBadgeBg.transform, "+30 ATK", 9.5f,
                Color.white, FontStyles.Bold, TextAlignmentOptions.Center, false);
            view.atkBuffBadgeText.enableAutoSizing = true;
            view.atkBuffBadgeText.fontSizeMin = 7.8f;
            view.atkBuffBadgeText.fontSizeMax = 9.5f;
            HoloTheme.Stretch(view.atkBuffBadgeText.rectTransform, 3f, 0f, 3f, 0f);
            view.atkBuffBadgeBg.gameObject.SetActive(false);

            view.statusMicroBadgeBg = theme.CreateImage("StatusMicroBadge", rt, theme.ButtonCapsule,
                HoloTheme.Hex("#475569"), true, false);
            view.statusMicroBadgeBg.rectTransform.anchorMin = new Vector2(0f, 1f);
            view.statusMicroBadgeBg.rectTransform.anchorMax = new Vector2(0f, 1f);
            view.statusMicroBadgeBg.rectTransform.pivot = new Vector2(0f, 1f);
            view.statusMicroBadgeBg.rectTransform.anchoredPosition = new Vector2(-5f, -34f);
            view.statusMicroBadgeBg.rectTransform.sizeDelta = new Vector2(64f, 17f);
            var stRim = theme.CreateImage("Rim", view.statusMicroBadgeBg.transform, theme.ButtonCapsuleRim, new Color(1f, 1f, 1f, 0.72f), true, false);
            HoloTheme.Stretch(stRim.rectTransform);
            view.statusMicroBadgeText = theme.CreateText("Txt", view.statusMicroBadgeBg.transform, "SP USED", 9.2f,
                Color.white, FontStyles.Bold, TextAlignmentOptions.Center, false);
            view.statusMicroBadgeText.enableAutoSizing = true;
            view.statusMicroBadgeText.fontSizeMin = 7.8f;
            view.statusMicroBadgeText.fontSizeMax = 9.2f;
            HoloTheme.Stretch(view.statusMicroBadgeText.rectTransform, 3f, 0f, 3f, 0f);
            view.statusMicroBadgeBg.gameObject.SetActive(false);

            return view;
        }

        public void Bind(HoloTheme theme, bool isOccupied, Sprite mainCardSprite, bool isRested,
            int remainingHp, int maxHp, List<AttachedCheer> cheers, Func<string, Sprite> colourIconResolver,
            Func<string, Sprite> cardSpriteResolver, CardFocusState focusState, bool canClick, bool isDropTarget,
            bool isDimmed = false, SupportAttachmentInfo[] supportAtts = null,
            string dmgPreviewText = null, bool dmgPreviewLethal = false,
            int attackBonus = 0, bool lockedRest = false, bool chickenArmed = false,
            bool oshiUsed = false, bool spUsed = false)
        {
            occupied = isOccupied;
            rested = isOccupied && isRested;
            focus = focusState;
            clickable = canClick;
            dropTarget = isDropTarget;

            cardPivot.gameObject.SetActive(occupied);
            emptyLabel.gameObject.SetActive(!occupied || dropTarget);
            if (dropTarget && !occupied)
            {
                emptyLabel.text = HoloLoc.T("slot.drop_here");
                emptyLabel.color = HoloTheme.InkOnDark;
                slotGuide.color = HoloTheme.SlotDropColor;
            }
            else
            {
                emptyLabel.text = HoloLoc.ZoneSlotEmptyLabel(zoneLabel);
                emptyLabel.color = new Color(0.84f, 0.95f, 1f, 0.45f);
                slotGuide.color = dropTarget ? HoloTheme.SlotDropColor : HoloTheme.SlotIdleColor;
            }

            bool namedFront = !zoneLabel.StartsWith("Back");
            topZoneTagText.text = HoloLoc.ZoneLabel(zoneLabel);
            topZoneTagBg.gameObject.SetActive(occupied && namedFront);
            restedBadgeText.text = HoloLoc.T("badge.rested");
            restedBadgeBg.gameObject.SetActive(rested);
            restedBadgeBg.rectTransform.anchoredPosition = new Vector2(0f, (occupied && namedFront) ? -14f : 4f);

            if (!occupied)
            {
                statCapsule.gameObject.SetActive(false);
                for (int i = 0; i < supportBadgeBgs.Count; i++) supportBadgeBgs[i].gameObject.SetActive(false);
                if (damagePreviewBg != null) damagePreviewBg.gameObject.SetActive(false);
                if (atkBuffBadgeBg != null) atkBuffBadgeBg.gameObject.SetActive(false);
                if (statusMicroBadgeBg != null) statusMicroBadgeBg.gameObject.SetActive(false);
                return;
            }

            cardFace.sprite = mainCardSprite;
            cardFace.color = isDimmed ? new Color(0.56f, 0.63f, 0.74f, 1f) : Color.white;

            // Cheer card edges hidden (cheers are shown cleanly as medal counts inside StatCapsule);
            // Tools / Mascots / Fans show generous left-edge artwork peeks!
            for (int i = 0; i < cheerPeeks.Count; i++)
                cheerPeeks[i].gameObject.SetActive(false);

            int supCount = supportAtts != null ? supportAtts.Length : 0;
            int supPeekCnt = Mathf.Min(supportPeeks.Count, supCount);
            int supStart = supportPeeks.Count - supPeekCnt;
            for (int i = 0; i < supportPeeks.Count; i++)
            {
                bool show = i >= supStart;
                supportPeeks[i].gameObject.SetActive(show);
                if (show)
                    supportPeeks[i].sprite = cardSpriteResolver(supportAtts[supportPeeks.Count - 1 - i].number);
            }

            int tools = 0, mascots = 0, fans = 0, others = 0;
            if (supportAtts != null)
            {
                foreach (var sa in supportAtts)
                {
                    string st = (sa.subtype ?? "").ToLowerInvariant();
                    if (st == "tool") tools++;
                    else if (st == "mascot") mascots++;
                    else if (st == "fan") fans++;
                    else others++;
                }
            }
            int bIdx = 0;
            if (tools > 0 && bIdx < supportBadgeBgs.Count)
            {
                supportBadgeBgs[bIdx].gameObject.SetActive(true);
                supportBadgeBgs[bIdx].color = HoloTheme.SkyDeep;
                supportBadgeLabels[bIdx].text = "T×" + tools;
                bIdx++;
            }
            if (mascots > 0 && bIdx < supportBadgeBgs.Count)
            {
                supportBadgeBgs[bIdx].gameObject.SetActive(true);
                supportBadgeBgs[bIdx].color = HoloTheme.ButtonWarmHover;
                supportBadgeLabels[bIdx].text = "M×" + mascots;
                bIdx++;
            }
            if (fans > 0 && bIdx < supportBadgeBgs.Count)
            {
                supportBadgeBgs[bIdx].gameObject.SetActive(true);
                supportBadgeBgs[bIdx].color = HoloTheme.Hex("#DB2777");
                supportBadgeLabels[bIdx].text = "F×" + fans;
                bIdx++;
            }
            if (others > 0 && bIdx < supportBadgeBgs.Count)
            {
                supportBadgeBgs[bIdx].gameObject.SetActive(true);
                supportBadgeBgs[bIdx].color = HoloTheme.CardZonePill;
                supportBadgeLabels[bIdx].text = "S×" + others;
                bIdx++;
            }
            for (; bIdx < supportBadgeBgs.Count; bIdx++)
                supportBadgeBgs[bIdx].gameObject.SetActive(false);

            // Top-left +ATK buff / status badges (and Oshi Skill / SP Used indicators on Oshi slot)
            if (atkBuffBadgeBg != null && statusMicroBadgeBg != null)
            {
                if (isOshi)
                {
                    atkBuffBadgeBg.gameObject.SetActive(oshiUsed);
                    if (oshiUsed)
                    {
                        atkBuffBadgeBg.color = HoloTheme.Hex("#475569");
                        atkBuffBadgeText.text = HoloLoc.T("badge.oshi_used");
                    }
                    statusMicroBadgeBg.gameObject.SetActive(spUsed);
                    if (spUsed)
                    {
                        statusMicroBadgeBg.color = HoloTheme.Hex("#7C3AED");
                        statusMicroBadgeText.text = HoloLoc.T("badge.sp_used");
                    }
                }
                else
                {
                    bool hasAtk = attackBonus != 0;
                    atkBuffBadgeBg.gameObject.SetActive(hasAtk);
                    if (hasAtk)
                    {
                        atkBuffBadgeBg.color = attackBonus > 0 ? HoloTheme.Hex("#D97706") : HoloTheme.Hex("#DC2626");
                        atkBuffBadgeText.text = HoloLoc.F("badge.atk_fmt", (attackBonus > 0 ? "+" : "") + attackBonus);
                    }
                    bool hasStatus = lockedRest || chickenArmed;
                    statusMicroBadgeBg.gameObject.SetActive(hasStatus);
                    if (hasStatus)
                    {
                        statusMicroBadgeBg.color = lockedRest ? HoloTheme.Hex("#B91C1C") : HoloTheme.Hex("#0369A1");
                        statusMicroBadgeText.text = lockedRest ? HoloLoc.T("badge.no_unrest") : HoloLoc.T("badge.armed");
                    }
                }
            }

            // Live Pre-Attack Damage Preview Pill
            bool showDmgPrev = !string.IsNullOrEmpty(dmgPreviewText);
            if (damagePreviewBg != null)
            {
                damagePreviewBg.gameObject.SetActive(showDmgPrev);
                if (showDmgPrev)
                {
                    damagePreviewLabel.text = dmgPreviewText;
                    damagePreviewBg.color = dmgPreviewLethal
                        ? new Color(0.84f, 0.14f, 0.22f, 0.96f)
                        : new Color(0.06f, 0.24f, 0.42f, 0.94f);
                }
            }

            bool hasCheers = cheers != null && cheers.Count > 0;
            bool hasHp = maxHp > 0;
            statCapsule.gameObject.SetActive(hasCheers || hasHp);

            if (hasCheers || hasHp)
            {
                statCapsule.sizeDelta = new Vector2(root.sizeDelta.x + 4f, (hasCheers && hasHp) ? 39f : 23f);
                cheerChipRow.gameObject.SetActive(hasCheers);
                if (hasCheers)
                {
                    for (int i = 0; i < cheerChipRoots.Count; i++)
                    {
                        bool show = i < cheers.Count;
                        cheerChipRoots[i].SetActive(show);
                        if (show)
                        {
                            cheerChipIcons[i].sprite = colourIconResolver(cheers[i].ColorName);
                            cheerChipCounts[i].text = "×" + cheers[i].Count;
                        }
                    }
                }

                hpBarGroup.SetActive(hasHp);
                if (hasHp)
                {
                    animHpRatio = Mathf.Clamp01(remainingHp / (float)maxHp);
                    hpLabel.text = remainingHp + "/" + maxHp;
                    Color barColor = animHpRatio > 0.58f ? HoloTheme.HpGood :
                                     (animHpRatio > 0.28f ? HoloTheme.HpMid : HoloTheme.HpLow);
                    hpFill.color = barColor;
                    hpFill.fillAmount = Mathf.Max(0.05f, animHpRatio);
                    hpLabel.ForceMeshUpdate();
                }
            }
        }

        public void SetCombatOffset(Vector2 offset)
        {
            combatOffset = offset;
        }

        void Update()
        {
            if (!occupied) return;

            float dt = Mathf.Clamp01(Time.unscaledDeltaTime * 15f);
            float targetLift = focus == CardFocusState.Selected ? 12f :
                               (focus == CardFocusState.Eligible ? 5.5f : 0f);
            if (hovered) targetLift += 4.5f;

            float targetAngle = rested ? -90f : 0f;
            float targetScale = hovered ? 1.048f : (focus == CardFocusState.Selected ? 1.025f : 1f);

            animLift = Mathf.Lerp(animLift, targetLift, dt);
            animAngle = Mathf.LerpAngle(animAngle, targetAngle, dt);
            animScale = Mathf.Lerp(animScale, targetScale, dt);
            combatOffset = Vector2.Lerp(combatOffset, Vector2.zero, Mathf.Clamp01(Time.unscaledDeltaTime * 10f));

            cardPivot.anchoredPosition = new Vector2(combatOffset.x, animLift + combatOffset.y);
            cardPivot.localRotation = Quaternion.Euler(0f, 0f, animAngle);
            cardPivot.localScale = new Vector3(animScale, animScale, 1f);

            if (focus != CardFocusState.None || dropTarget)
            {
                auraImage.gameObject.SetActive(true);
                bool gold = focus == CardFocusState.Selected;
                Color baseColor = gold ? HoloTheme.AuraSelected : HoloTheme.AuraEligible;
                float wave = 0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * (gold ? 3.8f : 2.6f));
                baseColor.a = 0.78f + 0.22f * wave;
                auraImage.color = baseColor;
                float waveScale = 1.0f + 0.032f * Mathf.Sin(Time.unscaledTime * (gold ? 3.2f : 2.2f));
                auraImage.rectTransform.localScale = new Vector3(waveScale, waveScale, 1f);
            }
            else
            {
                auraImage.gameObject.SetActive(false);
            }
        }

        public void OnPointerEnter(PointerEventData eventData)
        {
            hovered = true;
            if (onHoverSlot != null) onHoverSlot(slotKey);
        }

        public void OnPointerExit(PointerEventData eventData)
        {
            hovered = false;
            if (onHoverExitSlot != null) onHoverExitSlot(slotKey);
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (eventData.button == PointerEventData.InputButton.Left && (clickable || occupied) && onClickSlot != null)
                onClickSlot(slotKey, eventData);
            else if (eventData.button == PointerEventData.InputButton.Right && occupied && onRightClickSlot != null)
                onRightClickSlot(slotKey, eventData);
        }
    }

    /// <summary>
    /// Side resource zone (Deck, Power, Archive, Cheer, or official hOCG staggered face-down Cheer Life Zone supporting 1-10+ Life).
    /// Always renders a clean translucent slot frame even when count == 0.
    /// </summary>
    public sealed class HoloPileView : MonoBehaviour,
        IPointerEnterHandler, IPointerExitHandler, IPointerClickHandler
    {
        public const int MaxLifeStackCards = 12;

        public string pileKey;
        public string title;
        public bool ownSide;
        public bool isLifeStack;
        public bool isHorizontalPile;
        public RectTransform root;
        public Image slotGuide;
        public Image auraImage;
        public Image stackUnder;
        public Image topFace;
        public Image captionBg;
        public TextMeshProUGUI countLabel;
        public readonly List<RectTransform> lifeCardSlots = new List<RectTransform>();
        public readonly List<Image> lifeCardFaces = new List<Image>();

        public Action<string> onClickPile;
        public Action<string> onHoverCard;

        string hoverCardId;
        bool clickable;
        bool hovered;
        CardFocusState focus = CardFocusState.None;
        float animScale = 1f;

        public static HoloPileView Create(HoloTheme theme, Transform parent, string key, string pileTitle,
            bool own, float centerX, float centerY, bool isLifeZone = false, bool isHorizontal = false)
        {
            // Match actual board stage card dimensions (112x156 upright; 156x112 rested-horizontal for Holo Power!)
            const float boardW = 112f;
            const float boardH = 156f;

            var rt = HoloTheme.CreateRect("Pile_" + key.Replace('/', '_'), parent);
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0.5f, 0.5f);
            rt.anchoredPosition = new Vector2(centerX, -centerY);
            rt.sizeDelta = isLifeZone
                ? new Vector2(118f, 206f)
                : (isHorizontal ? new Vector2(160f, 134f) : new Vector2(116f, 176f));

            var hit = rt.gameObject.AddComponent<Image>();
            hit.color = Color.clear;
            hit.raycastTarget = true;

            var view = rt.gameObject.AddComponent<HoloPileView>();
            view.root = rt;
            view.pileKey = key;
            view.title = pileTitle;
            view.ownSide = own;
            view.isLifeStack = isLifeZone;
            view.isHorizontalPile = isHorizontal;

            // Card frame area matching full 112x156 board card proportions
            var cardArea = HoloTheme.CreateRect("CardArea", rt);
            cardArea.anchorMin = new Vector2(0.5f, 0.5f);
            cardArea.anchorMax = new Vector2(0.5f, 0.5f);
            cardArea.pivot = new Vector2(0.5f, 0.5f);
            cardArea.anchoredPosition = isLifeZone ? new Vector2(0f, 8f) : new Vector2(0f, 8f);
            cardArea.sizeDelta = isLifeZone
                ? new Vector2(boardW + 4f, 186f)
                : (isHorizontal ? new Vector2(boardH, boardW) : new Vector2(boardW, boardH));

            view.slotGuide = theme.CreateImage("Guide", cardArea, theme.RoundedOutline, HoloTheme.SlotIdleColor, true, false);
            HoloTheme.Stretch(view.slotGuide.rectTransform);

            view.auraImage = theme.CreateImage("Aura", cardArea, theme.CardAura, Color.clear, true, false);
            HoloTheme.Stretch(view.auraImage.rectTransform, -14f, -14f, -14f, -14f);
            view.auraImage.gameObject.SetActive(false);

            if (isLifeZone)
            {
                // Official hOCG Life Zone: full-size 112x156 face-down Cheer cards (BackA) cascaded vertically (1..10+).
                for (int i = 0; i < MaxLifeStackCards; i++)
                {
                    var cardSlot = HoloTheme.CreateRect("LifeCard_" + i, cardArea);
                    cardSlot.anchorMin = new Vector2(0.5f, 0.5f);
                    cardSlot.anchorMax = new Vector2(0.5f, 0.5f);
                    cardSlot.pivot = new Vector2(0.5f, 0.5f);
                    cardSlot.sizeDelta = new Vector2(boardW, boardH);

                    var shadow = theme.CreateImage("Shadow", cardSlot, theme.PanelShadow,
                        new Color(0.02f, 0.09f, 0.20f, 0.48f), true, false);
                    HoloTheme.Stretch(shadow.rectTransform, -6f, -8f, -6f, -4f);

                    var face = theme.CreateImage("Face", cardSlot, null, Color.white, false, false);
                    face.preserveAspect = true;
                    HoloTheme.Stretch(face.rectTransform);
                    if (!own) face.rectTransform.localRotation = Quaternion.Euler(0f, 0f, 180f);

                    cardSlot.gameObject.SetActive(false);
                    view.lifeCardSlots.Add(cardSlot);
                    view.lifeCardFaces.Add(face);
                }
            }
            else
            {
                view.stackUnder = theme.CreateImage("StackUnder", cardArea, null, new Color(0.88f, 0.94f, 1f, 0.85f), false, false);
                view.stackUnder.preserveAspect = true;
                view.topFace = theme.CreateImage("TopFace", cardArea, null, Color.white, false, false);
                view.topFace.preserveAspect = true;

                if (isHorizontal)
                {
                    // Rested full-size 112x156 card lying horizontally (rotated -90 deg on Own side, +90 deg on Opp side!)
                    view.stackUnder.rectTransform.anchorMin = new Vector2(0.5f, 0.5f);
                    view.stackUnder.rectTransform.anchorMax = new Vector2(0.5f, 0.5f);
                    view.stackUnder.rectTransform.pivot = new Vector2(0.5f, 0.5f);
                    view.stackUnder.rectTransform.sizeDelta = new Vector2(boardW, boardH);
                    view.stackUnder.rectTransform.anchoredPosition = new Vector2(own ? 4f : -4f, own ? 3f : -3f);
                    view.stackUnder.rectTransform.localRotation = Quaternion.Euler(0f, 0f, own ? -90f : 90f);

                    view.topFace.rectTransform.anchorMin = new Vector2(0.5f, 0.5f);
                    view.topFace.rectTransform.anchorMax = new Vector2(0.5f, 0.5f);
                    view.topFace.rectTransform.pivot = new Vector2(0.5f, 0.5f);
                    view.topFace.rectTransform.sizeDelta = new Vector2(boardW, boardH);
                    view.topFace.rectTransform.anchoredPosition = Vector2.zero;
                    view.topFace.rectTransform.localRotation = Quaternion.Euler(0f, 0f, own ? -90f : 90f);
                }
                else
                {
                    HoloTheme.Stretch(view.stackUnder.rectTransform);
                    view.stackUnder.rectTransform.anchoredPosition = new Vector2(own ? 4f : -4f, own ? 4f : -4f);
                    HoloTheme.Stretch(view.topFace.rectTransform);
                    if (!own)
                    {
                        view.stackUnder.rectTransform.localRotation = Quaternion.Euler(0f, 0f, 180f);
                        view.topFace.rectTransform.localRotation = Quaternion.Euler(0f, 0f, 180f);
                    }
                }
            }

            // Frosted dark-ice label capsule underneath
            view.captionBg = theme.CreateImage("CaptionBg", rt, theme.Pill, HoloTheme.CardZonePill, true, false);
            view.captionBg.rectTransform.anchorMin = new Vector2(0.5f, 0f);
            view.captionBg.rectTransform.anchorMax = new Vector2(0.5f, 0f);
            view.captionBg.rectTransform.pivot = new Vector2(0.5f, 0f);
            view.captionBg.rectTransform.anchoredPosition = new Vector2(0f, 0f);
            view.captionBg.rectTransform.sizeDelta = new Vector2(isHorizontal ? 116f : 104f, 20f);

            view.countLabel = theme.CreateText("Caption", view.captionBg.transform, HoloLoc.PileTitle(pileTitle) + " 0", 11.5f,
                HoloTheme.InkOnDark, FontStyles.Bold, TextAlignmentOptions.Center, false);
            view.countLabel.enableAutoSizing = true;
            view.countLabel.fontSizeMin = 8.8f;
            view.countLabel.fontSizeMax = 11.5f;
            HoloTheme.Stretch(view.countLabel.rectTransform, 6f, 0f, 6f, 0f);

            return view;
        }

        public void Bind(int count, Sprite cardSprite, string publicTopCardId, CardFocusState focusState,
            bool canClick, int maxLife = 6)
        {
            focus = count > 0 ? focusState : CardFocusState.None;
            clickable = canClick;
            hoverCardId = publicTopCardId;

            countLabel.text = HoloLoc.PileTitle(title) + " " + count;

            if (isLifeStack)
            {
                if (captionBg != null)
                {
                    captionBg.color = (count > 0 && count <= 1)
                        ? new Color(0.72f, 0.14f, 0.18f, 0.92f)
                        : HoloTheme.CardZonePill;
                }

                int visible = (cardSprite != null && count > 0) ? Mathf.Min(count, lifeCardSlots.Count) : 0;
                // 186px Life column - 156px full-size card height = 30px cascade span (clean separation from Cheer caption pill!).
                float step = visible <= 1 ? 0f : Mathf.Min(7f, 28f / (visible - 1));
                float halfSpan = step * Mathf.Max(0, visible - 1) * 0.5f;

                for (int i = 0; i < lifeCardSlots.Count; i++)
                {
                    bool show = i < visible;
                    lifeCardSlots[i].gameObject.SetActive(show);
                    if (!show) continue;

                    // Sibling order i=0 is back-most, i=visible-1 is front-most (next Life card to reveal).
                    // Own side cascades downward toward own Cheer Deck; Opponent mirrors 180 deg upward toward opponent Cheer Deck.
                    float y = ownSide ? (halfSpan - i * step) : (-halfSpan + i * step);
                    lifeCardSlots[i].anchoredPosition = new Vector2(0f, y);

                    float shade = visible <= 1 ? 1f : Mathf.Lerp(0.84f, 1f, i / (float)(visible - 1));
                    lifeCardFaces[i].sprite = cardSprite;
                    lifeCardFaces[i].color = new Color(shade, Mathf.Min(1f, shade + 0.02f), Mathf.Min(1f, shade + 0.04f), 1f);
                }
                return;
            }

            topFace.gameObject.SetActive(count > 0 && cardSprite != null);
            stackUnder.gameObject.SetActive(count > 1 && cardSprite != null && string.IsNullOrEmpty(publicTopCardId));
            if (count > 0 && cardSprite != null)
            {
                topFace.sprite = cardSprite;
                stackUnder.sprite = cardSprite;
            }
        }

        void Update()
        {
            float targetScale = (hovered && clickable) ? 1.05f : 1f;
            animScale = Mathf.Lerp(animScale, targetScale, Mathf.Clamp01(Time.unscaledDeltaTime * 16f));
            transform.localScale = new Vector3(animScale, animScale, 1f);

            if (focus != CardFocusState.None)
            {
                auraImage.gameObject.SetActive(true);
                bool gold = focus == CardFocusState.Selected;
                Color c = gold ? HoloTheme.AuraSelected : HoloTheme.AuraEligible;
                c.a = 0.75f + 0.25f * Mathf.Sin(Time.unscaledTime * 3.2f);
                auraImage.color = c;
            }
            else
            {
                auraImage.gameObject.SetActive(false);
            }
        }

        public void OnPointerEnter(PointerEventData eventData)
        {
            hovered = true;
            if (!string.IsNullOrEmpty(hoverCardId) && onHoverCard != null) onHoverCard(hoverCardId);
        }

        public void OnPointerExit(PointerEventData eventData)
        {
            hovered = false;
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (eventData.button == PointerEventData.InputButton.Left && clickable && onClickPile != null)
                onClickPile(pileKey);
        }
    }

    /// <summary>
    /// Frameless bottom-edge peek hand card supporting 3.2x hover magnification over the board,
    /// neighbor spread physics, left/right-click action menu, and smooth Drag-and-Drop onto playmat slots.
    /// </summary>
    public sealed class HoloHandCardView : MonoBehaviour,
        IPointerEnterHandler, IPointerExitHandler, IPointerClickHandler,
        IBeginDragHandler, IDragHandler, IEndDragHandler
    {
        public const float HoverZoomScale = 3.2f;

        public int handIndex;
        public string handKey;
        public string cardId;
        public bool canSelect;
        public bool canDrag;
        public bool keepElevated;

        public RectTransform slotRoot;
        public RectTransform visualPivot;
        public Image auraImage;
        public Image shadowImage;
        public Image cardImage;

        public Action<string> onHoverCard;
        public Action<int, bool> onHoverIndexChanged;
        public Action<string, PointerEventData> onClickHandCard;
        public Action<string, PointerEventData> onRightClickHandCard;
        public Action<string, PointerEventData> onBeginDragCard;
        public Action<PointerEventData> onDragCard;
        public Action<string, PointerEventData> onEndDragCard;

        CardFocusState focus = CardFocusState.None;
        bool hovered;
        bool beingDragged;
        float baseTilt;
        float baseX;
        float baseY;
        float neighborPushX;
        float animX;
        float animY;
        float animLift;
        float animScale = 1f;
        bool initializedPos;

        public static HoloHandCardView Create(HoloTheme theme, Transform parent, float width = 58f, float height = 81f)
        {
            var rt = HoloTheme.CreateRect("HandCard", parent);
            rt.sizeDelta = new Vector2(width, height);

            var hit = rt.gameObject.AddComponent<Image>();
            hit.color = Color.clear;
            hit.raycastTarget = true;

            var view = rt.gameObject.AddComponent<HoloHandCardView>();
            view.slotRoot = rt;

            view.visualPivot = HoloTheme.CreateRect("Visual", rt);
            view.visualPivot.sizeDelta = new Vector2(width, height);

            view.auraImage = theme.CreateImage("Aura", view.visualPivot, theme.CardAura, Color.clear, true, false, theme.WaveAuraMaterial);
            HoloTheme.Stretch(view.auraImage.rectTransform, -18f, -18f, -18f, -18f);
            view.auraImage.gameObject.SetActive(false);

            view.shadowImage = theme.CreateImage("Shadow", view.visualPivot, theme.PanelShadow,
                new Color(0.02f, 0.14f, 0.28f, 0.36f), true, false);
            HoloTheme.Stretch(view.shadowImage.rectTransform, -6f, -8f, -6f, -4f);

            // Raycast enabled on Face so hovering/clicking anywhere on the 3.2x enlarged card stays locked without flicker!
            view.cardImage = theme.CreateImage("Face", view.visualPivot, null, Color.white, false, true);
            view.cardImage.preserveAspect = true;
            HoloTheme.Stretch(view.cardImage.rectTransform);

            return view;
        }

        public void Bind(int index, string key, string number, Sprite faceSprite, CardFocusState focusState,
            bool selectable, bool draggable, float fanTiltDegrees, float targetX, float targetY,
            bool isDraggingThis = false, bool menuLocked = false)
        {
            handIndex = index;
            handKey = key;
            cardId = number;
            cardImage.sprite = faceSprite;
            focus = focusState;
            canSelect = selectable;
            canDrag = draggable;
            baseTilt = fanTiltDegrees;
            baseX = targetX;
            baseY = targetY;
            keepElevated = menuLocked;
            if (!initializedPos)
            {
                animX = targetX;
                animY = targetY;
                slotRoot.anchoredPosition = new Vector2(animX, animY);
                initializedPos = true;
            }
            SetDraggingVisual(isDraggingThis);
        }

        public void SetNeighborPush(float offsetX)
        {
            neighborPushX = offsetX;
        }

        public void SetDraggingVisual(bool draggingNow)
        {
            beingDragged = draggingNow;
            cardImage.color = draggingNow ? new Color(1f, 1f, 1f, 0.35f) : Color.white;
        }

        public void ResetHoverState()
        {
            hovered = false;
            neighborPushX = 0f;
            initializedPos = false;
        }

        void Update()
        {
            float dt = Mathf.Clamp01(Time.unscaledDeltaTime * 15f);
            bool zoomed = (hovered && !beingDragged) || (keepElevated && !beingDragged);

            float targetX = baseX + (zoomed ? 0f : neighborPushX);
            float targetY = baseY;
            animX = Mathf.Lerp(animX, targetX, dt);
            animY = Mathf.Lerp(animY, targetY, dt);
            slotRoot.anchoredPosition = new Vector2(animX, animY);

            // At 3.2x zoom (58x81 -> 186x259), lift +114px so the enlarged card rises cleanly above the bottom edge over Back row
            float targetLift = zoomed ? 114f :
                               (focus == CardFocusState.Selected ? 18f :
                               (focus == CardFocusState.Eligible ? 8f : 0f));

            float targetScale = zoomed ? HoverZoomScale :
                                (focus == CardFocusState.Selected ? 1.12f : 1f);
            float targetTilt = (zoomed || focus == CardFocusState.Selected) ? 0f : baseTilt;

            animLift = Mathf.Lerp(animLift, targetLift, dt);
            animScale = Mathf.Lerp(animScale, targetScale, dt);

            visualPivot.anchoredPosition = new Vector2(0f, animLift);
            visualPivot.localScale = new Vector3(animScale, animScale, 1f);
            visualPivot.localRotation = Quaternion.Lerp(visualPivot.localRotation,
                Quaternion.Euler(0f, 0f, targetTilt), dt);

            if (focus != CardFocusState.None)
            {
                auraImage.gameObject.SetActive(true);
                bool gold = focus == CardFocusState.Selected;
                Color c = gold ? HoloTheme.AuraSelected : HoloTheme.AuraEligible;
                c.a = 0.80f + 0.20f * Mathf.Sin(Time.unscaledTime * (gold ? 3.8f : 2.6f));
                auraImage.color = c;
                float waveScale = 1.0f + 0.03f * Mathf.Sin(Time.unscaledTime * (gold ? 3.2f : 2.2f));
                auraImage.rectTransform.localScale = new Vector3(waveScale, waveScale, 1f);
            }
            else
            {
                auraImage.gameObject.SetActive(false);
            }
        }

        public void OnPointerEnter(PointerEventData eventData)
        {
            hovered = true;
            if (!string.IsNullOrEmpty(cardId) && onHoverCard != null) onHoverCard(cardId);
            if (onHoverIndexChanged != null) onHoverIndexChanged(handIndex, true);
        }

        public void OnPointerExit(PointerEventData eventData)
        {
            hovered = false;
            if (onHoverIndexChanged != null) onHoverIndexChanged(handIndex, false);
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (beingDragged || eventData.dragging) return;
            if (eventData.button == PointerEventData.InputButton.Left && onClickHandCard != null)
                onClickHandCard(handKey, eventData);
            else if (eventData.button == PointerEventData.InputButton.Right && !string.IsNullOrEmpty(cardId) && onRightClickHandCard != null)
                onRightClickHandCard(handKey, eventData);
        }

        public void OnBeginDrag(PointerEventData eventData)
        {
            if (eventData.button != PointerEventData.InputButton.Left || !canDrag) return;
            hovered = false;
            if (onHoverIndexChanged != null) onHoverIndexChanged(handIndex, false);
            SetDraggingVisual(true);
            if (onBeginDragCard != null) onBeginDragCard(handKey, eventData);
        }

        public void OnDrag(PointerEventData eventData)
        {
            if (beingDragged && onDragCard != null) onDragCard(eventData);
        }

        public void OnEndDrag(PointerEventData eventData)
        {
            if (!beingDragged) return;
            SetDraggingVisual(false);
            if (onEndDragCard != null) onEndDragCard(handKey, eventData);
        }
    }

    /// <summary>
    /// Scroll-safe pointer relay for items inside ScrollRects.
    /// Unlike Unity's EventTrigger (which implements IScrollHandler/IDragHandler and swallows mouse-wheel events),
    /// this component ONLY listens to enter/exit/click so wheel scrolling always bubbles cleanly to parent ScrollRects.
    /// </summary>
    public sealed class HoloPointerRelay : MonoBehaviour, IPointerEnterHandler, IPointerExitHandler, IPointerClickHandler
    {
        public Action onEnter;
        public Action onExit;
        public Action<PointerEventData> onClick;

        public void OnPointerEnter(PointerEventData eventData)
        {
            if (onEnter != null) onEnter();
        }

        public void OnPointerExit(PointerEventData eventData)
        {
            if (onExit != null) onExit();
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (onClick != null) onClick(eventData);
        }
    }
}
