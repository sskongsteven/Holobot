using System;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Holobot
{
    public enum CardFocusState { None, Eligible, Selected }
    public enum HoloButtonKind { Neutral, PrimarySky, SelectedSky, Subtle }

    /// <summary>
    /// Smooth animated frosted-glass / sky-accent uGUI button with hover preview callback.
    /// </summary>
    public sealed class HoloButton : MonoBehaviour,
        IPointerEnterHandler, IPointerExitHandler, IPointerDownHandler, IPointerUpHandler, IPointerClickHandler
    {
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
            bool pill = buttonKind == HoloButtonKind.PrimarySky;
            var bg = rt.gameObject.AddComponent<Image>();
            bg.sprite = pill ? theme.Pill : theme.RoundedBox;
            bg.type = Image.Type.Sliced;
            bg.raycastTarget = true;

            var outlineImg = theme.CreateImage("Border", rt, pill ? theme.PillOutline : theme.RoundedOutline,
                HoloTheme.ButtonNeutralBorder, true, false);
            HoloTheme.Stretch(outlineImg.rectTransform);

            Image iconImg = null;
            float leftInset = 10f;
            if (icon != null)
            {
                iconImg = theme.CreateImage("Icon", rt, icon, Color.white, false, false);
                iconImg.preserveAspect = true;
                iconImg.rectTransform.anchorMin = new Vector2(0f, 0.5f);
                iconImg.rectTransform.anchorMax = new Vector2(0f, 0.5f);
                iconImg.rectTransform.pivot = new Vector2(0f, 0.5f);
                iconImg.rectTransform.anchoredPosition = new Vector2(8f, 0f);
                iconImg.rectTransform.sizeDelta = new Vector2(36f, 24f);
                leftInset = 48f;
            }

            var txt = theme.CreateText("Label", rt, text, fontSize, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.Center, true);
            HoloTheme.Stretch(txt.rectTransform, leftInset, 4f, 10f, 4f);

            var btn = rt.gameObject.AddComponent<HoloButton>();
            btn.background = bg;
            btn.border = outlineImg;
            btn.iconImage = iconImg;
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
            float targetScale = !interactable ? 1f : (pressed ? 0.975f : (hovered ? 1.018f : 1f));
            currentScale = Mathf.Lerp(currentScale, targetScale, Mathf.Clamp01(Time.unscaledDeltaTime * 18f));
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
        public Image cardShadow;
        public Image cardFace;

        public Image topZoneTagBg;
        public TextMeshProUGUI topZoneTagText;
        public Image restedBadgeBg;
        public TextMeshProUGUI restedBadgeText;

        public RectTransform statCapsule;
        public RectTransform cheerChipRow;
        public readonly List<GameObject> cheerChipRoots = new List<GameObject>();
        public readonly List<Image> cheerChipIcons = new List<Image>();
        public readonly List<TextMeshProUGUI> cheerChipCounts = new List<TextMeshProUGUI>();
        public GameObject hpBarGroup;
        public Image hpFill;
        public TextMeshProUGUI hpLabel;

        public Action<string> onHoverSlot;
        public Action<string> onClickSlot;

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

            view.emptyLabel = theme.CreateText("EmptyLabel", rt, displayZone, 12.5f,
                new Color(0.84f, 0.95f, 1f, 0.55f), FontStyles.Bold, TextAlignmentOptions.Center, true);
            HoloTheme.Stretch(view.emptyLabel.rectTransform, 4f, 4f, 4f, 4f);

            // Animated card pivot (rotates -90 deg when Rested, lifts on focus/hover)
            view.cardPivot = HoloTheme.CreateRect("CardPivot", rt);
            view.cardPivot.sizeDelta = new Vector2(cardW, cardH);

            view.auraImage = theme.CreateImage("Aura", view.cardPivot, theme.CardAura, Color.clear, true, false);
            HoloTheme.Stretch(view.auraImage.rectTransform, -15f, -15f, -15f, -15f);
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
            view.topZoneTagBg.rectTransform.sizeDelta = new Vector2(62f, 17f);
            view.topZoneTagText = theme.CreateText("Text", view.topZoneTagBg.transform, displayZone, 10.5f,
                HoloTheme.InkOnDark, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(view.topZoneTagText.rectTransform, 4f, 0f, 4f, 0f);

            // Upright Rested amber badge
            view.restedBadgeBg = theme.CreateImage("RestedBadge", rt, theme.Pill, HoloTheme.RestedBadgeFill, true, false);
            view.restedBadgeBg.rectTransform.anchorMin = new Vector2(0.5f, 1f);
            view.restedBadgeBg.rectTransform.anchorMax = new Vector2(0.5f, 1f);
            view.restedBadgeBg.rectTransform.pivot = new Vector2(0.5f, 1f);
            view.restedBadgeBg.rectTransform.anchoredPosition = new Vector2(0f, -12f);
            view.restedBadgeBg.rectTransform.sizeDelta = new Vector2(66f, 18f);
            view.restedBadgeText = theme.CreateText("Text", view.restedBadgeBg.transform, "↻ RESTED", 10f,
                Color.white, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(view.restedBadgeText.rectTransform, 3f, 0f, 3f, 0f);
            view.restedBadgeBg.gameObject.SetActive(false);

            // Upright dark-ice bottom capsule for Cheer chips + HP bar (stays upright even when card rotates -90 deg!)
            var capsuleImg = theme.CreateImage("StatCapsule", rt, theme.RoundedBox, HoloTheme.CardStatCapsule, true, false);
            view.statCapsule = capsuleImg.rectTransform;
            view.statCapsule.anchorMin = new Vector2(0.5f, 0f);
            view.statCapsule.anchorMax = new Vector2(0.5f, 0f);
            view.statCapsule.pivot = new Vector2(0.5f, 0f);
            view.statCapsule.anchoredPosition = new Vector2(0f, -4f);
            view.statCapsule.sizeDelta = new Vector2(cardW + 4f, 36f);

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

            // HP Bar + text (bottom of capsule)
            var hpRoot = HoloTheme.CreateRect("HpGroup", view.statCapsule);
            hpRoot.anchorMin = new Vector2(0f, 0f);
            hpRoot.anchorMax = new Vector2(1f, 0f);
            hpRoot.pivot = new Vector2(0.5f, 0f);
            hpRoot.anchoredPosition = new Vector2(0f, 3f);
            hpRoot.sizeDelta = new Vector2(-8f, 14f);
            view.hpBarGroup = hpRoot.gameObject;

            var hpTrack = theme.CreateImage("Track", hpRoot, theme.Pill, new Color(1f, 1f, 1f, 0.14f), true, false);
            HoloTheme.Stretch(hpTrack.rectTransform);

            view.hpFill = theme.CreateImage("Fill", hpTrack.transform, theme.Pill, HoloTheme.HpGood, true, false);
            view.hpFill.rectTransform.anchorMin = new Vector2(0f, 0f);
            view.hpFill.rectTransform.anchorMax = new Vector2(1f, 1f);
            view.hpFill.rectTransform.pivot = new Vector2(0f, 0.5f);
            view.hpFill.rectTransform.offsetMin = Vector2.zero;
            view.hpFill.rectTransform.offsetMax = Vector2.zero;

            view.hpLabel = theme.CreateText("HpText", hpRoot, "150/150", 11f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(view.hpLabel.rectTransform);

            return view;
        }

        public void Bind(HoloTheme theme, bool isOccupied, Sprite mainCardSprite, bool isRested,
            int remainingHp, int maxHp, List<AttachedCheer> cheers, Func<string, Sprite> colourIconResolver,
            Func<string, Sprite> cardSpriteResolver, CardFocusState focusState, bool canClick, bool isDropTarget)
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
                emptyLabel.text = "Drop here";
                emptyLabel.color = HoloTheme.InkOnDark;
                slotGuide.color = HoloTheme.SlotDropColor;
            }
            else
            {
                emptyLabel.text = zoneLabel.StartsWith("Back") ? "Back" : zoneLabel;
                emptyLabel.color = new Color(0.84f, 0.95f, 1f, 0.45f);
                slotGuide.color = dropTarget ? HoloTheme.SlotDropColor : HoloTheme.SlotIdleColor;
            }

            bool namedFront = !zoneLabel.StartsWith("Back");
            topZoneTagBg.gameObject.SetActive(occupied && namedFront);
            restedBadgeBg.gameObject.SetActive(rested);
            restedBadgeBg.rectTransform.anchoredPosition = new Vector2(0f, (occupied && namedFront) ? -14f : 4f);

            if (!occupied)
            {
                statCapsule.gameObject.SetActive(false);
                return;
            }

            cardFace.sprite = mainCardSprite;

            int peekCount = cheers != null ? Mathf.Min(cheerPeeks.Count, cheers.Count) : 0;
            int startSlot = cheerPeeks.Count - peekCount;
            for (int i = 0; i < cheerPeeks.Count; i++)
            {
                bool show = i >= startSlot;
                cheerPeeks[i].gameObject.SetActive(show);
                if (show)
                    cheerPeeks[i].sprite = cardSpriteResolver(cheers[cheerPeeks.Count - 1 - i].CardNumber);
            }

            bool hasCheers = cheers != null && cheers.Count > 0;
            bool hasHp = maxHp > 0;
            statCapsule.gameObject.SetActive(hasCheers || hasHp);

            if (hasCheers || hasHp)
            {
                statCapsule.sizeDelta = new Vector2(root.sizeDelta.x + 4f, (hasCheers && hasHp) ? 37f : 20f);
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
                    hpFill.rectTransform.anchorMax = new Vector2(Mathf.Max(0.08f, animHpRatio), 1f);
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
                float pulse = 0.72f + 0.28f * (0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * (gold ? 4.4f : 2.9f)));
                baseColor.a = pulse;
                auraImage.color = baseColor;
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
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (eventData.button == PointerEventData.InputButton.Left && clickable && onClickSlot != null)
                onClickSlot(slotKey);
        }
    }

    /// <summary>
    /// Side resource zone (Deck, Power, Archive, Cheer, or Life with 6 glowing Crystal Life Pips).
    /// Always renders a clean translucent slot frame even when count == 0.
    /// </summary>
    public sealed class HoloPileView : MonoBehaviour,
        IPointerEnterHandler, IPointerExitHandler, IPointerClickHandler
    {
        public string pileKey;
        public string title;
        public bool ownSide;
        public RectTransform root;
        public Image slotGuide;
        public Image auraImage;
        public Image stackUnder;
        public Image topFace;
        public TextMeshProUGUI countLabel;
        public readonly List<Image> lifePips = new List<Image>();

        public Action<string> onClickPile;
        public Action<string> onHoverCard;

        string hoverCardId;
        bool clickable;
        bool hovered;
        CardFocusState focus = CardFocusState.None;
        float animScale = 1f;

        public static HoloPileView Create(HoloTheme theme, Transform parent, string key, string pileTitle,
            bool own, float centerX, float centerY, bool withLifePips = false)
        {
            var rt = HoloTheme.CreateRect("Pile_" + key.Replace('/', '_'), parent);
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0.5f, 0.5f);
            rt.anchoredPosition = new Vector2(centerX, -centerY);
            rt.sizeDelta = new Vector2(withLifePips ? 86f : 64f, withLifePips ? 104f : 86f);

            var hit = rt.gameObject.AddComponent<Image>();
            hit.color = Color.clear;
            hit.raycastTarget = true;

            var view = rt.gameObject.AddComponent<HoloPileView>();
            view.root = rt;
            view.pileKey = key;
            view.title = pileTitle;
            view.ownSide = own;

            // Card frame area
            var cardArea = HoloTheme.CreateRect("CardArea", rt);
            cardArea.anchorMin = new Vector2(0f, 0.5f);
            cardArea.anchorMax = new Vector2(0f, 0.5f);
            cardArea.pivot = new Vector2(0f, 0.5f);
            cardArea.anchoredPosition = new Vector2(withLifePips ? 2f : 4f, 4f);
            cardArea.sizeDelta = new Vector2(56f, 78f);

            view.slotGuide = theme.CreateImage("Guide", cardArea, theme.RoundedOutline, HoloTheme.SlotIdleColor, true, false);
            HoloTheme.Stretch(view.slotGuide.rectTransform);

            view.auraImage = theme.CreateImage("Aura", cardArea, theme.CardAura, Color.clear, true, false);
            HoloTheme.Stretch(view.auraImage.rectTransform, -11f, -11f, -11f, -11f);
            view.auraImage.gameObject.SetActive(false);

            view.stackUnder = theme.CreateImage("StackUnder", cardArea, null, new Color(0.88f, 0.94f, 1f, 0.85f), false, false);
            view.stackUnder.preserveAspect = true;
            HoloTheme.Stretch(view.stackUnder.rectTransform);
            view.stackUnder.rectTransform.anchoredPosition = new Vector2(own ? 3f : -3f, own ? 3f : -3f);

            view.topFace = theme.CreateImage("TopFace", cardArea, null, Color.white, false, false);
            view.topFace.preserveAspect = true;
            HoloTheme.Stretch(view.topFace.rectTransform);
            if (!own)
            {
                view.stackUnder.rectTransform.localRotation = Quaternion.Euler(0f, 0f, 180f);
                view.topFace.rectTransform.localRotation = Quaternion.Euler(0f, 0f, 180f);
            }

            // Frosted dark-ice label capsule underneath
            var badge = theme.CreateImage("CaptionBg", rt, theme.Pill, HoloTheme.CardZonePill, true, false);
            badge.rectTransform.anchorMin = new Vector2(0.5f, 0f);
            badge.rectTransform.anchorMax = new Vector2(0.5f, 0f);
            badge.rectTransform.pivot = new Vector2(0.5f, 0f);
            badge.rectTransform.anchoredPosition = new Vector2(0f, -2f);
            badge.rectTransform.sizeDelta = new Vector2(withLifePips ? 84f : 76f, 19f);

            view.countLabel = theme.CreateText("Caption", badge.transform, pileTitle + " 0", 11.5f,
                HoloTheme.InkOnDark, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(view.countLabel.rectTransform, 4f, 0f, 4f, 0f);

            // 6 Crystal Life Pips vertical column alongside the Life stack!
            if (withLifePips)
            {
                var pipCol = HoloTheme.CreateRect("LifePips", rt);
                pipCol.anchorMin = new Vector2(1f, 0.5f);
                pipCol.anchorMax = new Vector2(1f, 0.5f);
                pipCol.pivot = new Vector2(1f, 0.5f);
                pipCol.anchoredPosition = new Vector2(-1f, 4f);
                pipCol.sizeDelta = new Vector2(22f, 84f);

                var vlg = pipCol.gameObject.AddComponent<VerticalLayoutGroup>();
                vlg.childAlignment = TextAnchor.MiddleCenter;
                vlg.spacing = 1.5f;
                vlg.childControlWidth = false;
                vlg.childControlHeight = false;

                for (int i = 0; i < 6; i++)
                {
                    var pip = theme.CreateImage("Pip_" + i, pipCol, theme.CrystalPip, HoloTheme.PipActive, false, false);
                    pip.rectTransform.sizeDelta = new Vector2(12.5f, 12.5f);
                    view.lifePips.Add(pip);
                }
            }

            return view;
        }

        public void Bind(int count, Sprite cardSprite, string publicTopCardId, CardFocusState focusState,
            bool canClick, int maxLifePips = 6)
        {
            focus = count > 0 ? focusState : CardFocusState.None;
            clickable = canClick;
            hoverCardId = publicTopCardId;

            countLabel.text = title + " " + count;
            topFace.gameObject.SetActive(count > 0 && cardSprite != null);
            stackUnder.gameObject.SetActive(count > 1 && cardSprite != null && string.IsNullOrEmpty(publicTopCardId));
            if (count > 0 && cardSprite != null)
            {
                topFace.sprite = cardSprite;
                stackUnder.sprite = cardSprite;
            }

            if (lifePips.Count > 0)
            {
                int totalSlots = Mathf.Clamp(Mathf.Max(maxLifePips, count), 5, 6);
                for (int i = 0; i < lifePips.Count; i++)
                {
                    lifePips[i].gameObject.SetActive(i < totalSlots);
                    if (i < totalSlots)
                    {
                        bool active = (totalSlots - 1 - i) < count;
                        lifePips[i].color = active ? HoloTheme.PipActive : HoloTheme.PipInactive;
                    }
                }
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
    /// Interactive card in the bottom frosted Hand Tray supporting hover magnification,
    /// selection lift, and smooth Drag-and-Drop onto playmat drop zones.
    /// </summary>
    public sealed class HoloHandCardView : MonoBehaviour,
        IPointerEnterHandler, IPointerExitHandler, IPointerClickHandler,
        IBeginDragHandler, IDragHandler, IEndDragHandler
    {
        public string handKey;
        public string cardId;
        public bool canSelect;
        public bool canDrag;

        public RectTransform slotRoot;
        public RectTransform visualPivot;
        public Image auraImage;
        public Image shadowImage;
        public Image cardImage;

        public Action<string> onHoverCard;
        public Action<string> onClickHandCard;
        public Action<string, PointerEventData> onBeginDragCard;
        public Action<PointerEventData> onDragCard;
        public Action<string, PointerEventData> onEndDragCard;

        CardFocusState focus = CardFocusState.None;
        bool hovered;
        bool beingDragged;
        float baseTilt;
        float animLift;
        float animScale = 1f;

        public static HoloHandCardView Create(HoloTheme theme, Transform parent, float width = 76f, float height = 106f)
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

            view.auraImage = theme.CreateImage("Aura", view.visualPivot, theme.CardAura, Color.clear, true, false);
            HoloTheme.Stretch(view.auraImage.rectTransform, -13f, -13f, -13f, -13f);
            view.auraImage.gameObject.SetActive(false);

            view.shadowImage = theme.CreateImage("Shadow", view.visualPivot, theme.PanelShadow,
                new Color(0.03f, 0.16f, 0.30f, 0.28f), true, false);
            HoloTheme.Stretch(view.shadowImage.rectTransform, -7f, -9f, -7f, -5f);

            view.cardImage = theme.CreateImage("Face", view.visualPivot, null, Color.white, false, false);
            view.cardImage.preserveAspect = true;
            HoloTheme.Stretch(view.cardImage.rectTransform);

            return view;
        }

        public void Bind(string key, string number, Sprite faceSprite, CardFocusState focusState,
            bool selectable, bool draggable, float fanTiltDegrees)
        {
            handKey = key;
            cardId = number;
            cardImage.sprite = faceSprite;
            focus = focusState;
            canSelect = selectable;
            canDrag = draggable;
            baseTilt = fanTiltDegrees;
            beingDragged = false;
            cardImage.color = Color.white;
        }

        public void SetDraggingVisual(bool draggingNow)
        {
            beingDragged = draggingNow;
            cardImage.color = draggingNow ? new Color(1f, 1f, 1f, 0.38f) : Color.white;
        }

        void Update()
        {
            float dt = Mathf.Clamp01(Time.unscaledDeltaTime * 16f);
            float targetLift = focus == CardFocusState.Selected ? 14f :
                               (focus == CardFocusState.Eligible ? 6f : 0f);
            if (hovered && !beingDragged) targetLift += 10f;

            float targetScale = (hovered && !beingDragged) ? 1.10f :
                                (focus == CardFocusState.Selected ? 1.04f : 1f);
            float targetTilt = (hovered || focus == CardFocusState.Selected) ? 0f : baseTilt;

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
                c.a = 0.76f + 0.24f * Mathf.Sin(Time.unscaledTime * (gold ? 4.2f : 2.8f));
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
            if (!string.IsNullOrEmpty(cardId) && onHoverCard != null) onHoverCard(cardId);
        }

        public void OnPointerExit(PointerEventData eventData)
        {
            hovered = false;
        }

        public void OnPointerClick(PointerEventData eventData)
        {
            if (beingDragged || eventData.dragging) return;
            if (eventData.button == PointerEventData.InputButton.Left && canSelect && onClickHandCard != null)
                onClickHandCard(handKey);
        }

        public void OnBeginDrag(PointerEventData eventData)
        {
            if (!canDrag || eventData.button != PointerEventData.InputButton.Left) return;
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
}
