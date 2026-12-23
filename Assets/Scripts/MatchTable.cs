using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Holobot
{
    public sealed partial class MatchTable : MonoBehaviour
    {
        readonly Dictionary<string, CardInfo> catalog = new Dictionary<string, CardInfo>();
        readonly Dictionary<string, Texture2D> images = new Dictionary<string, Texture2D>();
        readonly Dictionary<Slot, List<AttachedCheer>> attached = new Dictionary<Slot, List<AttachedCheer>>();
        readonly Dictionary<string, Texture2D> tableArt = new Dictionary<string, Texture2D>(StringComparer.OrdinalIgnoreCase);

        static readonly string[] TableArtNames = {
            "BackGround", "BackA", "BackB", "White", "Green", "Blue",
            "Red", "Purple", "Yellow", "Colourless", "allcolors", "none", "costfree", "SP_OshiSkill", "CardAura"
        };

        static readonly string[] PhaseNames = { "Reset", "Draw", "Cheer", "Main", "Performance", "End" };

        static readonly KeyValuePair<string, string>[] BotOptions = {
            new KeyValuePair<string, string>("cheer", "Cheer-aware bot"),
            new KeyValuePair<string, string>("collab", "Collab-aware bot"),
            new KeyValuePair<string, string>("coordinated", "Coordinated bot"),
            new KeyValuePair<string, string>("life", "Life-aware bot"),
            new KeyValuePair<string, string>("defense", "Defensive bot"),
            new KeyValuePair<string, string>("bloom", "Bloom-aware bot"),
            new KeyValuePair<string, string>("limited", "Limited Support bot"),
            new KeyValuePair<string, string>("transfer", "Sora transfer bot"),
            new KeyValuePair<string, string>("sp", "Sora SP timing bot"),
            new KeyValuePair<string, string>("azki", "AZKi Oshi bot"),
            new KeyValuePair<string, string>("ppo", "PPO-v1 MLP bot (5.48M)"),
            new KeyValuePair<string, string>("ppo_v2", "HolobotNet-v2 Transformer"),
            new KeyValuePair<string, string>("heuristic", "Generic Heuristic bot (All decks)")
        };

        MatchPipe pipe;
        TableState state;
        HoloTheme theme;

        Camera uiCamera;
        Canvas rootCanvas;
        RectTransform canvasRect;
        RectTransform tableFrame;

        // Background
        Image fullBackgroundArt;

        // Header references
        readonly Image[] phaseStepPills = new Image[6];
        readonly TextMeshProUGUI[] phaseStepLabels = new TextMeshProUGUI[6];
        TextMeshProUGUI headerTurnLabel;
        Image headerCheerIconA;
        TextMeshProUGUI headerCheerTxtA;
        Image headerCheerIconB;
        TextMeshProUGUI headerCheerTxtB;
        TextMeshProUGUI headerSeedLabel;
        HoloButton headerDecksBtn;
        HoloButton headerRematchBtn;

        // Floating Auto-Hide Hover Card Preview Popover + Collapsible Bottom-Left Live Log Drawer (Layout 05!)
        string hoveredCardId = "";
        Slot hoveredSlot;
        bool cardHoverActive;
        float lastCardHoverTime;
        bool inspectorPinned;
        bool logDrawerOpen;
        RectTransform inspectorPanelRoot;
        CanvasGroup inspectorCanvasGroup;
        HoloButton inspectorPinBtn;
        RectTransform logDrawerPanel;
        HoloButton logTogglePillBtn;
        string lastShownInspectorKey = "";
        Image inspectorCardFace;
        readonly List<Image> inspectorColorIcons = new List<Image>();
        TextMeshProUGUI inspectorTitle;
        TextMeshProUGUI inspectorMeta;
        GameObject inspectorCheerRow;
        TextMeshProUGUI inspectorCheerText;
        GameObject inspectorSupportRow;
        TextMeshProUGUI inspectorSupportText;
        TextMeshProUGUI inspectorSummary;
        RectTransform inspectorArtsRoot;
        readonly List<GameObject> inspectorArtCards = new List<GameObject>();

        RectTransform logContentRoot;
        ScrollRect logScrollRect;
        TextMeshProUGUI logCountBadge;
        int renderedLogVersion = -1;
        int renderedLogLength = -1;

        // Center Cerulean Playmat Well
        RectTransform playmatWell;
        RectTransform opponentHandFanRoot;
        readonly List<Image> opponentHandBacks = new List<Image>();
        TextMeshProUGUI opponentHandLabel;
        TextMeshProUGUI playerSeatWatermark;

        GameObject midStatusPillObj;
        Image midlineCheerIcon;
        TextMeshProUGUI midlineStatusLabel;

        // Eye-Catching Forced-Effect Action Banner (Point 4: spacious 2-line auto-sizing)
        RectTransform effectBannerRoot;
        Image effectBannerRim;
        Image effectBannerCardArt;
        TextMeshProUGUI effectBannerTag;
        TextMeshProUGUI effectBannerLabel;
        float effectBannerPopTime;
        string lastEffectBannerText = "";

        // Point 3: Temporary Revealed Cheer Card Pedestal (shows full flipped-up Cheer card until target is selected!)
        RectTransform revealedCheerShowcase;
        Image revealedCheerCardFace;
        Image revealedCheerAura;
        TextMeshProUGUI revealedCheerNameLabel;
        float revealedCheerPopTime;
        string lastRevealedCheerId = "";

        readonly Dictionary<string, HoloStageSlotView> stageViews = new Dictionary<string, HoloStageSlotView>();
        readonly Dictionary<string, HoloPileView> pileViews = new Dictionary<string, HoloPileView>();
        readonly Dictionary<string, RectTransform> anchorTransforms = new Dictionary<string, RectTransform>();

        // Frameless Bottom Edge-Peek Hand Dock (3.2x hover magnification, no boxy tray!)
        RectTransform handDockRoot;
        TextMeshProUGUI handCountBadgeLabel;
        readonly List<HoloHandCardView> handCardViews = new List<HoloHandCardView>();
        int hoveredHandIndex = -1;

        // Archive Viewer Modal (replaces hijacking the hand tray when inspecting Archive)
        GameObject archiveModalBackdrop;
        TextMeshProUGUI archiveModalTitle;
        RectTransform archiveGridContent;
        string renderedArchiveKey = "";

        // Status / Fault Overlay
        GameObject statusBannerModal;
        TextMeshProUGUI statusBannerText;
        HoloButton reconnectButton;

        // Rematch Modal
        GameObject rematchModalBackdrop;
        TextMeshProUGUI rematchHeaderLabel;
        HoloButton rematchHumanDeckBtn;
        HoloButton rematchBotDeckBtn;
        HoloButton rematchSwitchSeatBtn;
        HoloButton rematchViewDecksBtn;
        HoloButton rematchSeed42Btn;
        HoloButton rematchFreshSeedBtn;
        RectTransform rematchBotListRoot;
        readonly List<HoloButton> rematchBotButtons = new List<HoloButton>();

        // Deck Lists Viewer Modal
        GameObject deckModalBackdrop;
        RectTransform deckTabsRoot;
        Image deckOshiPreview;
        TextMeshProUGUI deckDetailTitle;
        TextMeshProUGUI deckDetailMeta;
        HoloButton deckPlayAsHumanBtn;
        HoloButton deckSetAsBotBtn;
        RectTransform deckCardsScrollContent;
        ScrollRect deckCardsScrollRect;

        // Match & Selection State
        string fault = "", archive = "";
        readonly List<string> selectedCards = new List<string>();
        readonly HashSet<string> availableCards = new HashSet<string>();
        int[] visibleOptions = new int[0];
        bool busy, confirmReset, deckModalOpen;
        float started, nextBotTime;
        int seed = 42;
        string humanSeat = "A";
        string humanDeckSlug = "start01_sora";
        string botDeckSlug = "start01_azki";
        string activeViewedDeckSlug = "";
        string renderedDeckModalKey = "";
        string botPolicy = "cheer";
        bool uiDirty = true;

        string CardsFolder { get { return Path.Combine(Application.streamingAssetsPath, "Cards"); } }

        void Awake()
        {
            uiCamera = GetComponent<Camera>();
            if (uiCamera == null) uiCamera = gameObject.AddComponent<Camera>();
            uiCamera.clearFlags = CameraClearFlags.SolidColor;
            uiCamera.backgroundColor = HoloTheme.Hex("#9AD6FA");
            uiCamera.orthographic = true;
            uiCamera.orthographicSize = 5f;
            uiCamera.nearClipPlane = 0.3f;
            uiCamera.farClipPlane = 100f;

            EnsureEventSystem();
            theme = new HoloTheme();
            BuildUserInterface();
        }

        static void EnsureEventSystem()
        {
            if (EventSystem.current != null || FindFirstObjectByType<EventSystem>() != null) return;
            var esGo = new GameObject("EventSystem", typeof(EventSystem), typeof(StandaloneInputModule));
            DontDestroyOnLoad(esGo);
        }

        void Start()
        {
            Application.runInBackground = true;
            try
            {
                var data = JsonUtility.FromJson<CardSet>(File.ReadAllText(Path.Combine(CardsFolder, "cards.json")));
                foreach (var card in data.cards)
                {
                    catalog.Add(card.card_id, card);
                    var tex = new Texture2D(2, 2, TextureFormat.RGBA32, true) { name = card.card_id };
                    if (!tex.LoadImage(File.ReadAllBytes(Path.Combine(CardsFolder, card.image)), true))
                        throw new IOException("Could not load " + card.card_id);
                    tex.filterMode = FilterMode.Trilinear;
                    images.Add(card.card_id, tex);
                }
                foreach (string name in TableArtNames)
                    tableArt.Add(name, LoadTableTexture(name + ".png"));

                BindStaticArtAssets();
                Connect(42);
            }
            catch (Exception e)
            {
                Fail(e.Message);
            }
        }

        Texture2D LoadTableTexture(string file)
        {
            var texture = new Texture2D(2, 2, TextureFormat.RGBA32, true) { name = Path.GetFileNameWithoutExtension(file) };
            var path = Path.Combine(Application.streamingAssetsPath, "Table", file);
            if (!texture.LoadImage(File.ReadAllBytes(path), true))
                throw new IOException("Could not load " + file);
            texture.filterMode = FilterMode.Trilinear;
            return texture;
        }

        Sprite CardSprite(string cardId)
        {
            Texture2D tex;
            return (!string.IsNullOrEmpty(cardId) && images.TryGetValue(cardId, out tex)) ? theme.ToSprite(tex) : null;
        }

        Sprite TableSprite(string artName)
        {
            Texture2D tex;
            return (!string.IsNullOrEmpty(artName) && tableArt.TryGetValue(artName, out tex)) ? theme.ToSprite(tex) : null;
        }

        static string ColourIconName(string colour)
        {
            if (string.Equals(colour, "colorless", StringComparison.OrdinalIgnoreCase)) return "Colourless";
            return string.IsNullOrEmpty(colour) ? "none" : colour;
        }

        Sprite ColourIconSprite(string colour)
        {
            return TableSprite(ColourIconName(colour));
        }

        static string Title(string value)
        {
            return CultureInfo.InvariantCulture.TextInfo.ToTitleCase(value ?? "");
        }

        void BindStaticArtAssets()
        {
            if (fullBackgroundArt != null) fullBackgroundArt.sprite = TableSprite("BackGround");
            if (headerCheerIconA != null) headerCheerIconA.sprite = TableSprite("White");
            if (headerCheerIconB != null) headerCheerIconB.sprite = TableSprite("Green");
            for (int i = 0; i < opponentHandBacks.Count; i++)
                opponentHandBacks[i].sprite = TableSprite("BackB");
        }

        void Connect(int nextSeed)
        {
            pendingBoard = null;
            CloseArtPicker();
            CloseContextMenu();
            CancelTargetMode();
            DisarmEndPhase();
            StopHandDrag();
            ClosePipe();
            state = null;
            hoveredCardId = "";
            hoveredSlot = null;
            cardHoverActive = false;
            lastCardHoverTime = -10f;
            logDrawerOpen = false;
            hoveredHandIndex = -1;
            archive = "";
            renderedArchiveKey = "";
            fault = "";
            selectedCards.Clear();
            seed = nextSeed;
            confirmReset = false;
            deckModalOpen = false;
            renderedDeckModalKey = "";
            renderedLogVersion = -1;
            renderedLogLength = -1;
            uiDirty = true;

            try
            {
                pipe = new MatchPipe();
                pipe.Open(
                    Directory.GetParent(Application.dataPath).FullName,
                    Path.Combine(CardsFolder, "cards.json"),
                    Application.platform == RuntimePlatform.WindowsEditor || Application.platform == RuntimePlatform.WindowsPlayer);
                bool defaultStart01 = (humanDeckSlug == "start01_sora" && botDeckSlug == "start01_azki") ||
                                      (humanDeckSlug == "start01_azki" && botDeckSlug == "start01_sora");
                string seatToSend = defaultStart01 ? (humanDeckSlug == "start01_azki" ? "B" : "A") : humanSeat;
                Send("{\"cmd\":\"start\",\"paced\":true,\"human\":\"" + seatToSend +
                     "\",\"humanDeck\":\"" + humanDeckSlug + "\",\"botDeck\":\"" + botDeckSlug +
                     "\",\"policy\":\"" + botPolicy + "\",\"seed\":" + seed + "}");
            }
            catch (Exception e)
            {
                Fail(e.Message);
            }
        }

        void Send(string message)
        {
            try
            {
                busy = true;
                started = Time.realtimeSinceStartup;
                uiDirty = true;
                pipe.Send(message);
            }
            catch (Exception e)
            {
                Fail(e.Message);
            }
        }

        void ClosePipe()
        {
            if (pipe != null)
            {
                pipe.Dispose();
                pipe = null;
            }
        }

        void Fail(string message)
        {
            pendingBoard = null;
            CloseArtPicker();
            CloseContextMenu();
            CancelTargetMode();
            DisarmEndPhase();
            StopHandDrag();
            busy = false;
            fault = message;
            uiDirty = true;
            Debug.LogError(message);
            ClosePipe();
        }

        void OnApplicationFocus(bool hasFocus)
        {
            if (!hasFocus && !string.IsNullOrEmpty(dragHandKey))
            {
                StopHandDrag();
                uiDirty = true;
            }
        }

        void OnDestroy()
        {
            ClosePipe();
            foreach (var t in images.Values) if (t != null) Destroy(t);
            foreach (var t in tableArt.Values) if (t != null) Destroy(t);
            if (theme != null) theme.Dispose();
        }

        void Update()
        {
            FitTableToViewport();

            if (Input.GetKeyDown(KeyCode.Escape))
            {
                if (ContextMenuOpen)
                {
                    CloseContextMenu();
                    uiDirty = true;
                }
                else if (TargetModeActive)
                {
                    CancelTargetMode();
                    uiDirty = true;
                }
                else if (!string.IsNullOrEmpty(archive))
                {
                    archive = "";
                    uiDirty = true;
                }
                else if (logDrawerOpen)
                {
                    logDrawerOpen = false;
                    if (logDrawerPanel != null) logDrawerPanel.gameObject.SetActive(false);
                }
                else if (deckModalOpen)
                {
                    deckModalOpen = false;
                    uiDirty = true;
                }
                else if (confirmReset)
                {
                    confirmReset = false;
                    uiDirty = true;
                }
                else if (endPhaseArmed)
                {
                    DisarmEndPhase();
                    uiDirty = true;
                }
                else if (!string.IsNullOrEmpty(dragHandKey))
                {
                    StopHandDrag();
                    uiDirty = true;
                }
                else if (!PickerOpen && CanDismissSelection())
                {
                    DismissSelection();
                }
            }

            if (pipe != null)
            {
                string line;
                if (pipe.Fault(out line))
                {
                    Fail(line);
                }
                else if (pendingBoard != null)
                {
                    AdvancePlayback();
                }
                else if (pipe.Received(out line))
                {
                    try
                    {
                        var next = JsonUtility.FromJson<TableState>(line);
                        if (!string.IsNullOrEmpty(next.error) || next.human == null)
                            throw new InvalidDataException(next.error ?? "Incomplete match response.");
                        ReceiveBoard(next);
                    }
                    catch (Exception e)
                    {
                        Fail(e.Message);
                    }
                }
                else if (!busy && state != null && state.botPending && !confirmReset && !deckModalOpen && Time.realtimeSinceStartup >= nextBotTime)
                {
                    Send("{\"cmd\":\"tick\",\"version\":" + state.version + "}");
                }
                else if (busy && Time.realtimeSinceStartup - started > 30f)
                {
                    Fail("The simulator did not respond within 30 seconds.");
                }
            }

            UpdateBoardEventVisuals();
            UpdateFloatingHoverInspector();
            UpdateEffectBannerPulse();

            if (endPhaseArmed && Time.realtimeSinceStartup >= endPhaseArmExpire)
            {
                endPhaseArmed = false;
                uiDirty = true;
            }

            if (uiDirty)
            {
                uiDirty = false;
                RefreshAllUI();
            }
            else if (state != null)
            {
                RefreshInspectorIfChanged();
            }
        }

        void FitTableToViewport()
        {
            if (canvasRect == null || tableFrame == null) return;
            Vector2 size = canvasRect.rect.size;
            if (size.x <= 1f || size.y <= 1f) return;
            float s = Mathf.Min(size.x / 1600f, size.y / 900f);
            tableFrame.localScale = new Vector3(s, s, 1f);
        }

        void BuildUserInterface()
        {
            var canvasGo = new GameObject("HolobotCanvas", typeof(RectTransform), typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            canvasRect = canvasGo.GetComponent<RectTransform>();
            rootCanvas = canvasGo.GetComponent<Canvas>();
            rootCanvas.renderMode = RenderMode.ScreenSpaceCamera;
            rootCanvas.worldCamera = uiCamera;
            rootCanvas.planeDistance = 10f;

            var scaler = canvasGo.GetComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1600f, 900f);
            scaler.screenMatchMode = CanvasScaler.ScreenMatchMode.MatchWidthOrHeight;
            scaler.matchWidthOrHeight = 0.5f;

            // Full-bleed background art + airy Concept B ice-sky atmosphere so GrabPass blurs real geometric hololive triangles!
            fullBackgroundArt = theme.CreateImage("BackgroundArt", canvasRect, null, Color.white, false, false);
            HoloTheme.Stretch(fullBackgroundArt.rectTransform);

            var skyWash = theme.CreateImage("SkyAtmosphere", canvasRect, null, HoloTheme.SkyAtmosphereOverlay, false, false);
            HoloTheme.Stretch(skyWash.rectTransform);

            // Centered 1600x900 workspace frame (letterbox-safe on 4:3 and 21:9 while background fills edge-to-edge)
            tableFrame = HoloTheme.CreateRect("TableFrame1600x900", canvasRect);
            tableFrame.anchorMin = new Vector2(0.5f, 0.5f);
            tableFrame.anchorMax = new Vector2(0.5f, 0.5f);
            tableFrame.pivot = new Vector2(0.5f, 0.5f);
            tableFrame.sizeDelta = new Vector2(1600f, 900f);

            // IMPORTANT: Playmat Well renders BEFORE Frosted Glass panels so GrabPass captures background + stage beneath modals!
            BuildPlaymatWell();
            BuildTopHeader();
            BuildLeftSidebar();
            BuildEdgePeekHand();
            BuildMidlineActionBar();
            BuildEventOverlay();
            BuildContextMenu();
            BuildArchiveModal();
            BuildCheerTransferModal();
            BuildSearchModal();
            BuildRematchModal();
            BuildDeckListModal();
            BuildStatusBanner();
        }

        void UpdateFloatingHoverInspector()
        {
            if (inspectorCanvasGroup == null || inspectorPanelRoot == null) return;
            bool shouldShow = state != null && !confirmReset && !deckModalOpen &&
                (inspectorPinned || cardHoverActive || (Time.realtimeSinceStartup - lastCardHoverTime) < 0.45f);
            float targetAlpha = shouldShow ? 1f : 0f;
            float dt = Mathf.Clamp01(Time.unscaledDeltaTime * 14f);
            inspectorCanvasGroup.alpha = Mathf.Lerp(inspectorCanvasGroup.alpha, targetAlpha, dt);
            bool interactive = inspectorCanvasGroup.alpha > 0.25f;
            inspectorCanvasGroup.blocksRaycasts = interactive;
            inspectorCanvasGroup.interactable = interactive;

            float targetX = shouldShow ? 16f : 4f;
            Vector2 pos = inspectorPanelRoot.anchoredPosition;
            pos.x = Mathf.Lerp(pos.x, targetX, dt);
            inspectorPanelRoot.anchoredPosition = pos;
        }

        void MarkCardHoverEnter(string cardId, Slot slot = null)
        {
            if (string.IsNullOrEmpty(cardId)) return;
            hoveredCardId = cardId;
            hoveredSlot = slot;
            cardHoverActive = true;
            lastCardHoverTime = Time.realtimeSinceStartup;
        }

        void MarkCardHoverExit()
        {
            cardHoverActive = false;
            lastCardHoverTime = Time.realtimeSinceStartup;
        }

        void BuildTopHeader()
        {
            // Layout 05 ("Crystal Air Full-Bleed") + Theme 01 ("Holo-Prism Stage"):
            // Floating sculpted frosted-glass top capsules instead of a heavy full-width header bar!
            var brandCapsule = theme.CreateFrostedPanel("FloatingBrandPill", tableFrame, HoloTheme.GlassHeaderTint);
            HoloTheme.PlaceTopLeft(brandCapsule, 16f, 12f, 166f, 40f);

            var logo = theme.CreateImage("LogoMark", brandCapsule, theme.LogoMark, Color.white, false, false);
            HoloTheme.PlaceTopLeft(logo.rectTransform, 14f, 8f, 24f, 24f);

            var brand = theme.CreateText("Brand", brandCapsule, "Holobot", 20.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(brand.rectTransform, 44f, 2f, 114f, 36f);

            // Centered Floating 6-Step Phase Stepper Capsule
            var stepperBg = theme.CreateFrostedPanel("FloatingPhaseStepper", tableFrame, HoloTheme.GlassHeaderTint);
            HoloTheme.PlaceTopLeft(stepperBg, 474f, 12f, 560f, 40f);

            var stepperRow = HoloTheme.CreateRect("StepperRow", stepperBg);
            HoloTheme.Stretch(stepperRow, 12f, 4f, 12f, 4f);
            var hlg = stepperRow.gameObject.AddComponent<HorizontalLayoutGroup>();
            hlg.childAlignment = TextAnchor.MiddleCenter;
            hlg.spacing = 4f;
            hlg.childControlWidth = false;
            hlg.childControlHeight = false;
            hlg.childForceExpandWidth = false;

            float[] pillWidths = { 62f, 60f, 66f, 60f, 106f, 54f };
            for (int i = 0; i < PhaseNames.Length; i++)
            {
                var pillImg = theme.CreateImage("Phase_" + PhaseNames[i], stepperRow, theme.ButtonCapsule, Color.clear, true, false);
                pillImg.rectTransform.sizeDelta = new Vector2(pillWidths[i], 28f);
                var lbl = theme.CreateText("Label", pillImg.transform, PhaseNames[i], 12.5f, HoloTheme.InkSecondary,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.Stretch(lbl.rectTransform, 4f, 0f, 4f, 0f);
                phaseStepPills[i] = pillImg;
                phaseStepLabels[i] = lbl;

                if (i < PhaseNames.Length - 1)
                {
                    var sep = theme.CreateText("Sep_" + i, stepperRow, "›", 13.5f, HoloTheme.InkMuted,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    sep.rectTransform.sizeDelta = new Vector2(12f, 26f);
                }
            }

            // Top-Right Floating Turn & Deck-Cheer Capsule + Round Decks / Rematch Pills
            var infoPill = theme.CreateFrostedPanel("FloatingTurnCapsule", tableFrame, HoloTheme.GlassHeaderTint);
            HoloTheme.PlaceTopLeft(infoPill, 1054f, 12f, 326f, 40f);

            var turnBadge = theme.CreateImage("TurnBadge", infoPill, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(turnBadge.rectTransform, 6f, 5f, 166f, 30f);
            headerTurnLabel = theme.CreateText("TurnText", turnBadge.transform, "Opening table", 12.8f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(headerTurnLabel.rectTransform, 8f, 0f, 8f, 0f);

            headerCheerIconA = theme.CreateImage("CheerIconA", infoPill, null, Color.white, false, false);
            headerCheerIconA.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerIconA.rectTransform, 178f, 7f, 18f, 24f);

            headerCheerTxtA = theme.CreateText("CheerTxtA", infoPill, "White", 11f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(headerCheerTxtA.rectTransform, 198f, 5f, 38f, 30f);

            headerCheerIconB = theme.CreateImage("CheerIconB", infoPill, null, Color.white, false, false);
            headerCheerIconB.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerIconB.rectTransform, 238f, 7f, 18f, 24f);

            headerCheerTxtB = theme.CreateText("CheerTxtB", infoPill, "Green", 11f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(headerCheerTxtB.rectTransform, 258f, 5f, 40f, 30f);

            headerSeedLabel = theme.CreateText("Seed", infoPill, "42", 10.5f, HoloTheme.InkMuted,
                FontStyles.Normal, TextAlignmentOptions.MidlineRight, false);
            HoloTheme.PlaceTopLeft(headerSeedLabel.rectTransform, 294f, 5f, 26f, 30f);

            headerDecksBtn = HoloButton.Create(theme, "DecksButton", tableFrame, "Decks", HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(headerDecksBtn.GetComponent<RectTransform>(), 1388f, 14f, 88f, 36f);
            headerDecksBtn.onClick = () =>
            {
                StopHandDrag();
                CloseContextMenu();
                deckModalOpen = !deckModalOpen;
                if (deckModalOpen) confirmReset = false;
                uiDirty = true;
            };

            headerRematchBtn = HoloButton.Create(theme, "RematchButton", tableFrame, "Rematch", HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(headerRematchBtn.GetComponent<RectTransform>(), 1484f, 14f, 100f, 36f);
            headerRematchBtn.onClick = () =>
            {
                StopHandDrag();
                CloseContextMenu();
                confirmReset = !confirmReset;
                if (confirmReset) deckModalOpen = false;
                uiDirty = true;
            };
        }

        void BuildLeftSidebar()
        {
            // Point 8: Clean, spacious, strictly non-overlapping Card Preview Popover (242 x 560)
            inspectorPanelRoot = theme.CreateFrostedPanel("FloatingHoverPreview", tableFrame, HoloTheme.GlassModalTint, true, true);
            HoloTheme.PlaceTopLeft(inspectorPanelRoot, 14f, 60f, 242f, 560f);
            inspectorCanvasGroup = inspectorPanelRoot.gameObject.AddComponent<CanvasGroup>();
            inspectorCanvasGroup.alpha = 0f;
            inspectorCanvasGroup.blocksRaycasts = false;
            var popTrig = inspectorPanelRoot.gameObject.AddComponent<EventTrigger>();
            var popEnter = new EventTrigger.Entry { eventID = EventTriggerType.PointerEnter };
            popEnter.callback.AddListener(_ => { cardHoverActive = true; lastCardHoverTime = Time.realtimeSinceStartup; });
            popTrig.triggers.Add(popEnter);
            var popExit = new EventTrigger.Entry { eventID = EventTriggerType.PointerExit };
            popExit.callback.AddListener(_ => MarkCardHoverExit());
            popTrig.triggers.Add(popExit);

            var tagPill = theme.CreateImage("HoverTagPill", inspectorPanelRoot, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(tagPill.rectTransform, 12f, 10f, 94f, 22f);
            var tagTxt = theme.CreateText("Tag", tagPill.transform, "PREVIEW", 10f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(tagTxt.rectTransform, 4f, 0f, 4f, 0f);

            // Wide enough so "Pin" / "Pinned" NEVER truncates to "..."
            inspectorPinBtn = HoloButton.Create(theme, "PinPreviewBtn", inspectorPanelRoot, "Pin", HoloButtonKind.Subtle, 10.5f);
            HoloTheme.PlaceTopLeft(inspectorPinBtn.GetComponent<RectTransform>(), 170f, 9f, 60f, 24f);
            HoloTheme.Stretch(inspectorPinBtn.label.rectTransform, 4f, 0f, 4f, 0f);
            inspectorPinBtn.onClick = () =>
            {
                inspectorPinned = !inspectorPinned;
                inspectorPinBtn.SetKind(inspectorPinned ? HoloButtonKind.PrimarySky : HoloButtonKind.Subtle);
                inspectorPinBtn.SetText(inspectorPinned ? "Pinned" : "Pin");
            };

            for (int i = 0; i < 3; i++)
            {
                var colIcon = theme.CreateImage("ColorIcon_" + i, inspectorPanelRoot, null, Color.white, false, false);
                colIcon.preserveAspect = true;
                HoloTheme.PlaceTopLeft(colIcon.rectTransform, 146f - i * 19f, 9f, 18f, 23f);
                colIcon.gameObject.SetActive(false);
                inspectorColorIcons.Add(colIcon);
            }

            // Crisp Card Art (128 x 178)
            var artFrame = theme.CreateImage("ArtShadow", inspectorPanelRoot, theme.PanelShadow,
                new Color(0.03f, 0.18f, 0.34f, 0.24f), true, false);
            HoloTheme.PlaceTopLeft(artFrame.rectTransform, 51f, 36f, 140f, 190f);

            inspectorCardFace = theme.CreateImage("CardImage", inspectorPanelRoot, null, Color.white, false, false);
            inspectorCardFace.preserveAspect = true;
            HoloTheme.PlaceTopLeft(inspectorCardFace.rectTransform, 57f, 40f, 128f, 180f);

            // Bold auto-sized Card Name + single-line Meta
            inspectorTitle = theme.CreateText("CardName", inspectorPanelRoot, "Tokino Sora", 15.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            inspectorTitle.enableAutoSizing = true;
            inspectorTitle.fontSizeMin = 12f;
            inspectorTitle.fontSizeMax = 15.5f;
            HoloTheme.PlaceTopLeft(inspectorTitle.rectTransform, 12f, 224f, 218f, 22f);

            inspectorMeta = theme.CreateText("CardMeta", inspectorPanelRoot, "", 10.8f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            inspectorMeta.enableAutoSizing = true;
            inspectorMeta.fontSizeMin = 9.5f;
            inspectorMeta.fontSizeMax = 10.8f;
            HoloTheme.PlaceTopLeft(inspectorMeta.rectTransform, 12f, 246f, 218f, 18f);

            // Compact Attachment Chips (Cheer + Supports stacked cleanly inside y=268..314)
            var cheerPill = theme.CreateImage("AttachedCheerPill", inspectorPanelRoot, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(cheerPill.rectTransform, 12f, 268f, 218f, 20f);
            inspectorCheerRow = cheerPill.gameObject;
            inspectorCheerText = theme.CreateText("CheerTxt", cheerPill.transform, "", 10.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(inspectorCheerText.rectTransform, 6f, 0f, 6f, 0f);

            var supPill = theme.CreateImage("AttachedSupportPill", inspectorPanelRoot, theme.ButtonCapsule,
                new Color(0.96f, 0.88f, 0.72f, 0.52f), true, false);
            HoloTheme.PlaceTopLeft(supPill.rectTransform, 12f, 290f, 218f, 20f);
            inspectorSupportRow = supPill.gameObject;
            inspectorSupportText = theme.CreateText("SupTxt", supPill.transform, "", 10f, HoloTheme.Hex("#9A3412"),
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(inspectorSupportText.rectTransform, 6f, 0f, 6f, 0f);
            inspectorSupportRow.SetActive(false);

            // Cleanly Framed "SKILLS & EFFECTS" Inner Glass Box (y=314..440 -> 126px height, zero overlap!)
            var fxBox = theme.CreateImage("EffectsBox", inspectorPanelRoot, theme.RoundedBox,
                new Color(1f, 1f, 1f, 0.62f), true, false);
            HoloTheme.PlaceTopLeft(fxBox.rectTransform, 12f, 314f, 218f, 126f);
            var fxRim = theme.CreateImage("Rim", fxBox.transform, theme.RoundedOutline,
                new Color(0.54f, 0.78f, 0.95f, 0.48f), true, false);
            HoloTheme.Stretch(fxRim.rectTransform);

            var fxHead = theme.CreateText("FxHead", fxBox.transform, "SKILLS & EFFECTS", 9.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(fxHead.rectTransform, 8f, 4f, 160f, 16f);

            var summaryViewport = HoloTheme.CreateRect("SummaryViewport", fxBox.transform);
            HoloTheme.PlaceTopLeft(summaryViewport, 8f, 21f, 202f, 99f);
            summaryViewport.gameObject.AddComponent<RectMask2D>();
            var summaryScroll = summaryViewport.gameObject.AddComponent<ScrollRect>();
            summaryScroll.horizontal = false;
            summaryScroll.vertical = true;
            summaryScroll.scrollSensitivity = 18f;

            var summaryContent = HoloTheme.CreateRect("Content", summaryViewport);
            summaryContent.anchorMin = new Vector2(0f, 1f);
            summaryContent.anchorMax = new Vector2(1f, 1f);
            summaryContent.pivot = new Vector2(0.5f, 1f);
            summaryContent.sizeDelta = new Vector2(0f, 99f);
            var csf = summaryContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            inspectorSummary = theme.CreateText("SummaryText", summaryContent, "", 11.4f, HoloTheme.InkPrimary,
                FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
            inspectorSummary.lineSpacing = 4f;
            var vlgSum = summaryContent.gameObject.AddComponent<VerticalLayoutGroup>();
            vlgSum.childControlWidth = true;
            vlgSum.childControlHeight = true;
            vlgSum.childForceExpandWidth = true;
            vlgSum.childForceExpandHeight = false;

            summaryScroll.viewport = summaryViewport;
            summaryScroll.content = summaryContent;

            // Dedicated "ARTS" Section strictly inside the panel (y=446..548 -> 102px tall, 12px bottom margin!)
            var artsHeader = theme.CreateText("ArtsHead", inspectorPanelRoot, "ARTS", 9.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(artsHeader.rectTransform, 14f, 444f, 100f, 15f);

            inspectorArtsRoot = HoloTheme.CreateRect("ArtsStack", inspectorPanelRoot);
            HoloTheme.PlaceTopLeft(inspectorArtsRoot, 12f, 461f, 218f, 88f);
            var artsLayout = inspectorArtsRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            artsLayout.spacing = 6f;
            artsLayout.childControlWidth = true;
            artsLayout.childControlHeight = false;
            artsLayout.childForceExpandWidth = true;
            artsLayout.childForceExpandHeight = false;

            // 2) Compact Collapsible Bottom-Left Live Log Pill + Expandable Frosted Match Log Drawer
            logDrawerPanel = theme.CreateFrostedPanel("FloatingLogDrawer", tableFrame, HoloTheme.GlassModalTint, true, true);
            HoloTheme.PlaceTopLeft(logDrawerPanel, 16f, 548f, 234f, 290f);

            var logHeader = theme.CreateText("LogTitle", logDrawerPanel, "Match log", 15f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(logHeader.rectTransform, 14f, 10f, 126f, 24f);

            var livePill = theme.CreateImage("LivePill", logDrawerPanel, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(livePill.rectTransform, 152f, 12f, 68f, 20f);
            logCountBadge = theme.CreateText("Count", livePill.transform, "Live", 10.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(logCountBadge.rectTransform, 4f, 0f, 4f, 0f);

            var logViewport = HoloTheme.CreateRect("LogViewport", logDrawerPanel);
            HoloTheme.PlaceTopLeft(logViewport, 12f, 38f, 210f, 240f);
            logViewport.gameObject.AddComponent<RectMask2D>();
            var vpImg = logViewport.gameObject.AddComponent<Image>();
            vpImg.color = Color.clear;

            logContentRoot = HoloTheme.CreateRect("LogContent", logViewport);
            logContentRoot.anchorMin = new Vector2(0f, 1f);
            logContentRoot.anchorMax = new Vector2(1f, 1f);
            logContentRoot.pivot = new Vector2(0.5f, 1f);
            logContentRoot.sizeDelta = Vector2.zero;

            var logVlg = logContentRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            logVlg.spacing = 5f;
            logVlg.padding = new RectOffset(2, 4, 2, 6);
            logVlg.childControlWidth = true;
            logVlg.childControlHeight = true;
            logVlg.childForceExpandWidth = true;
            logVlg.childForceExpandHeight = false;

            var logCsf = logContentRoot.gameObject.AddComponent<ContentSizeFitter>();
            logCsf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            logScrollRect = logViewport.gameObject.AddComponent<ScrollRect>();
            logScrollRect.viewport = logViewport;
            logScrollRect.content = logContentRoot;
            logScrollRect.horizontal = false;
            logScrollRect.vertical = true;
            logScrollRect.scrollSensitivity = 22f;
            logDrawerPanel.gameObject.SetActive(false);

            // Compact Bottom-Left Live Log Toggle Pill
            logTogglePillBtn = HoloButton.Create(theme, "LiveLogTogglePill", tableFrame, "● Log · Opening match ▸",
                HoloButtonKind.Neutral, 11.8f);
            HoloTheme.PlaceTopLeft(logTogglePillBtn.GetComponent<RectTransform>(), 16f, 846f, 234f, 36f);
            logTogglePillBtn.label.alignment = TextAlignmentOptions.MidlineLeft;
            logTogglePillBtn.onClick = () =>
            {
                logDrawerOpen = !logDrawerOpen;
                logDrawerPanel.gameObject.SetActive(logDrawerOpen);
            };
        }

        void BuildPlaymatWell()
        {
            // Widescreen Cerulean Playmat Well filling reclaimed Right Sidebar & Bottom Hand Tray space (1322 x 826)!
            playmatWell = HoloTheme.CreateRect("PlaymatWell", tableFrame);
            HoloTheme.PlaceTopLeft(playmatWell, 266f, 62f, 1322f, 826f);

            var wellShadow = theme.CreateImage("WellShadow", playmatWell, theme.PanelShadow,
                new Color(0.02f, 0.16f, 0.32f, 0.24f), true, false);
            HoloTheme.Stretch(wellShadow.rectTransform, -10f, -12f, -10f, -8f);

            // Cerulean-Sapphire textured translucent well surface (clicking uncovered playmat clears selection/target mode)
            var wellSurface = theme.CreateImage("WellSurface", playmatWell, theme.PlaymatWell,
                HoloTheme.PlaymatWellTint, true, true);
            HoloTheme.Stretch(wellSurface.rectTransform);
            var bgClick = wellSurface.gameObject.AddComponent<Button>();
            bgClick.transition = Selectable.Transition.None;
            bgClick.onClick.AddListener(() =>
            {
                CloseContextMenu();
                if (TargetModeActive)
                {
                    CancelTargetMode();
                    uiDirty = true;
                    return;
                }
                if (!PickerOpen && CanDismissSelection()) DismissSelection();
            });

            // Opponent fanned hand backs at top center of well (also serves as animation anchor "opponent/Hand")
            opponentHandFanRoot = HoloTheme.CreateRect("OpponentHandFan", playmatWell);
            HoloTheme.PlaceTopLeft(opponentHandFanRoot, 536f, 4f, 250f, 30f);
            anchorTransforms["opponent/Hand"] = opponentHandFanRoot;
            for (int i = 0; i < 10; i++)
            {
                var back = theme.CreateImage("OppCard_" + i, opponentHandFanRoot, null, Color.white, false, false);
                back.preserveAspect = true;
                back.rectTransform.anchorMin = new Vector2(0.5f, 0.5f);
                back.rectTransform.anchorMax = new Vector2(0.5f, 0.5f);
                back.rectTransform.sizeDelta = new Vector2(20f, 28f);
                opponentHandBacks.Add(back);
            }

            opponentHandLabel = theme.CreateText("OppHandLabel", playmatWell, "AZKi · Hand 5", 14.5f,
                HoloTheme.InkOnDark, FontStyles.Bold, TextAlignmentOptions.MidlineRight, false);
            HoloTheme.PlaceTopLeft(opponentHandLabel.rectTransform, 1020f, 6f, 276f, 24f);

            playerSeatWatermark = theme.CreateText("PlayerWatermark", playmatWell, "Sora", 15f,
                HoloTheme.InkSubtleOnDark, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(playerSeatWatermark.rectTransform, 22f, 756f, 200f, 24f);

            // Midline Phase Divider + Frosted Status Capsule + Round Textured End Phase Medallion
            var divLine = theme.CreateImage("MidlineDivider", playmatWell, null, HoloTheme.PlaymatDivider, false, false);
            HoloTheme.PlaceTopLeft(divLine.rectTransform, 24f, 398f, 1274f, 1.5f);

            var midPill = theme.CreateImage("MidStatusPill", playmatWell, theme.ButtonCapsule,
                new Color(0.96f, 0.99f, 1f, 0.94f), true, false);
            HoloTheme.PlaceTopLeft(midPill.rectTransform, 471f, 381f, 380f, 34f);
            midStatusPillObj = midPill.gameObject;

            var midPillRim = theme.CreateImage("MidStatusRim", midPill.transform, theme.ButtonCapsuleRim,
                new Color(0.52f, 0.80f, 0.98f, 0.72f), true, false);
            HoloTheme.Stretch(midPillRim.rectTransform);

            midlineCheerIcon = theme.CreateImage("RevealedCheerIcon", midPill.transform, null, Color.white, false, false);
            midlineCheerIcon.preserveAspect = true;
            midlineCheerIcon.rectTransform.anchorMin = new Vector2(0f, 0.5f);
            midlineCheerIcon.rectTransform.anchorMax = new Vector2(0f, 0.5f);
            midlineCheerIcon.rectTransform.pivot = new Vector2(0f, 0.5f);
            midlineCheerIcon.rectTransform.anchoredPosition = new Vector2(12f, 0f);
            midlineCheerIcon.rectTransform.sizeDelta = new Vector2(20f, 25f);
            midlineCheerIcon.gameObject.SetActive(false);

            midlineStatusLabel = theme.CreateText("MidStatusText", midPill.transform, "Opening setup", 13.5f,
                HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(midlineStatusLabel.rectTransform, 14f, 0f, 14f, 0f);

            // Point 4: Spacious 2-line auto-sizing Forced-Effect Action Banner (never cuts off sentences!)
            effectBannerRoot = theme.CreateFrostedPanel("EffectActionBanner", playmatWell,
                new Color(1f, 0.985f, 0.93f, 0.97f), true, false);
            HoloTheme.PlaceTopLeft(effectBannerRoot, 341f, 364f, 640f, 66f);

            effectBannerRim = theme.CreateImage("BannerGlowRim", effectBannerRoot, theme.RoundedOutline,
                HoloTheme.AuraSelected, true, false);
            HoloTheme.Stretch(effectBannerRim.rectTransform, -2f, -2f, -2f, -2f);

            effectBannerCardArt = theme.CreateImage("BannerCardThumb", effectBannerRoot, null, Color.white, false, false);
            effectBannerCardArt.preserveAspect = true;
            HoloTheme.PlaceTopLeft(effectBannerCardArt.rectTransform, 12f, 8f, 36f, 50f);

            var tagBg = theme.CreateImage("ActionTagPill", effectBannerRoot, theme.ButtonCapsule,
                HoloTheme.ButtonWarmFill, true, false);
            HoloTheme.PlaceTopLeft(tagBg.rectTransform, 56f, 7f, 118f, 18f);
            effectBannerTag = theme.CreateText("Tag", tagBg.transform, "ACTION REQUIRED", 9.8f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(effectBannerTag.rectTransform, 4f, 0f, 4f, 0f);

            effectBannerLabel = theme.CreateText("BannerText", effectBannerRoot, "", 13f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, true);
            effectBannerLabel.enableAutoSizing = true;
            effectBannerLabel.fontSizeMin = 10.5f;
            effectBannerLabel.fontSizeMax = 13.2f;
            effectBannerLabel.overflowMode = TextOverflowModes.Overflow;
            HoloTheme.PlaceTopLeft(effectBannerLabel.rectTransform, 56f, 26f, 572f, 34f);
            effectBannerRoot.gameObject.SetActive(false);

            // Point 3: Temporary Revealed Cheer Card Showcase (displays flipped-up Cheer card face-up until target is clicked!)
            revealedCheerShowcase = theme.CreateFrostedPanel("RevealedCheerShowcase", playmatWell,
                HoloTheme.GlassModalTint, true, false);
            HoloTheme.PlaceTopLeft(revealedCheerShowcase, 174f, 322f, 114f, 158f);

            revealedCheerAura = theme.CreateImage("RevAura", revealedCheerShowcase, theme.CardAura,
                HoloTheme.AuraEligible, true, false, theme.WaveAuraMaterial);
            HoloTheme.Stretch(revealedCheerAura.rectTransform, -20f, -20f, -20f, -20f);

            revealedCheerCardFace = theme.CreateImage("RevCardArt", revealedCheerShowcase, null, Color.white, false, false);
            revealedCheerCardFace.preserveAspect = true;
            HoloTheme.PlaceTopLeft(revealedCheerCardFace.rectTransform, 15f, 10f, 84f, 117f);

            var revPill = theme.CreateImage("RevTag", revealedCheerShowcase, theme.ButtonCapsule,
                HoloTheme.SkyPrimary, true, false);
            HoloTheme.PlaceTopLeft(revPill.rectTransform, 10f, 131f, 94f, 20f);
            revealedCheerNameLabel = theme.CreateText("RevName", revPill.transform, "REVEALED", 10f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(revealedCheerNameLabel.rectTransform, 4f, 0f, 4f, 0f);
            revealedCheerShowcase.gameObject.SetActive(false);

            // Enlarged Symmetrical Stage Slots (112x156, Back pitch 164px so -90 deg Rested cards 156px wide never overlap!)
            const float cardW = 112f, cardH = 156f;
            CreateSideStageSlots(false, 294f, 116f, cardW, cardH);
            CreateSideStageSlots(true, 498f, 670f, cardW, cardH);

            // Symmetrical Side Resource Piles + Official hOCG Staggered Life Zones (supports 1..10+ Life)
            RegisterPile("opponent/Deck", "Deck", false, 76f, 90f, false);
            RegisterPile("opponent/Power", "Power", false, 76f, 198f, false);
            RegisterPile("opponent/Archive", "Archive", false, 76f, 306f, false);
            RegisterPile("opponent/Cheer", "Cheer", false, 1246f, 90f, false);
            RegisterPile("opponent/Life", "Life", false, 1246f, 266f, true);

            RegisterPile("own/Life", "Life", true, 76f, 518f, true);
            RegisterPile("own/Cheer", "Cheer", true, 76f, 692f, false);
            RegisterPile("own/Archive", "Archive", true, 1246f, 476f, false);
            RegisterPile("own/Power", "Power", true, 1246f, 584f, false);
            RegisterPile("own/Deck", "Deck", true, 1246f, 692f, false);

            // Round Textured End Phase Medallion orb docked cleanly in the open far-right midline corridor (x=1104..1186)
            endPhaseButton = HoloButton.CreateRound(theme, "MidlineEndPhaseOrb", playmatWell, "End\nMain",
                HoloButtonKind.WarmAction, 13.5f);
            HoloTheme.PlaceTopLeft(endPhaseButton.GetComponent<RectTransform>(), 1104f, 357f, 82f, 82f);
            endPhaseButton.gameObject.SetActive(false);
        }

        void CreateSideStageSlots(bool own, float frontY, float backY, float w, float h)
        {
            string prefix = own ? "own/" : "opponent/";
            const float centerX = 661f;
            RegisterStageSlot(prefix + "Center", "Center", centerX, frontY, w, h, false);
            RegisterStageSlot(prefix + "Collab", "Collab", own ? (centerX - 196f) : (centerX + 196f), frontY, w, h, false);
            RegisterStageSlot(prefix + "Oshi", "Oshi", own ? (centerX + 196f) : (centerX - 196f), frontY, w, h, true);

            for (int col = 0; col < 5; col++)
            {
                string zone = "Back" + (col + 1);
                RegisterStageSlot(prefix + zone, zone, centerX + (col - 2) * 164f, backY, w, h, false);
            }
        }

        void RegisterStageSlot(string key, string displayZone, float cx, float cy, float w, float h, bool isOshi)
        {
            var view = HoloStageSlotView.Create(theme, playmatWell, key, displayZone, cx, cy, w, h, isOshi);
            view.onHoverSlot = OnHoverStageSlot;
            view.onHoverExitSlot = _ => MarkCardHoverExit();
            view.onClickSlot = ClickStageCard;
            view.onRightClickSlot = OpenCardContextMenu;
            stageViews[key] = view;
            anchorTransforms[key] = view.root;
        }

        void RegisterPile(string key, string title, bool own, float cx, float cy, bool isLifeZone)
        {
            var view = HoloPileView.Create(theme, playmatWell, key, title, own, cx, cy, isLifeZone);
            view.onHoverCard = id => MarkCardHoverEnter(id);
            view.onClickPile = OnClickPile;
            pileViews[key] = view;
            anchorTransforms[key] = view.root;
        }

        void OnClickPile(string pileKey)
        {
            if (state == null) return;
            if (pileKey == "own/Archive")
            {
                archive = state.humanName;
                uiDirty = true;
            }
            else if (pileKey == "opponent/Archive")
            {
                archive = state.botName;
                uiDirty = true;
            }
        }

        void OnHoverStageSlot(string key)
        {
            if (state == null) return;
            bool own = key.StartsWith("own/");
            Side side = own ? state.human : state.bot;
            if (key.EndsWith("/Oshi"))
            {
                MarkCardHoverEnter(side.oshi ?? "");
                return;
            }
            string zone = key.Substring(key.IndexOf('/') + 1);
            Slot slot = side.slots != null ? side.slots.FirstOrDefault(s => s.zone == zone) : null;
            if (slot != null && !(slot.hidden && string.IsNullOrEmpty(slot.number)) && !string.IsNullOrEmpty(slot.number))
            {
                MarkCardHoverEnter(slot.number, slot);
                if (TargetModeActive && midlineStatusLabel != null)
                {
                    string txt = GetTargetModeMidlineText();
                    if (!string.IsNullOrEmpty(txt)) midlineStatusLabel.text = txt;
                }
            }
        }

        void BuildEdgePeekHand()
        {
            // Frameless compact hand dock at the bottom of the playmat (no tray box, no clipping mask -> 3.2x zoom rises freely over Back row!)
            handDockRoot = HoloTheme.CreateRect("EdgePeekHandDock", tableFrame);
            HoloTheme.PlaceTopLeft(handDockRoot, 266f, 816f, 1322f, 84f);
            anchorTransforms["own/Hand"] = handDockRoot;

            // Subtle floating glass count pill tucked at bottom-left corner
            var badgeBg = theme.CreateImage("HandCountBadge", tableFrame, theme.ButtonCapsule,
                new Color(0.06f, 0.22f, 0.38f, 0.86f), true, false);
            HoloTheme.PlaceTopLeft(badgeBg.rectTransform, 282f, 850f, 108f, 28f);
            var badgeRim = theme.CreateImage("Rim", badgeBg.transform, theme.ButtonCapsuleRim,
                new Color(0.55f, 0.85f, 1f, 0.65f), true, false);
            HoloTheme.Stretch(badgeRim.rectTransform);
            handCountBadgeLabel = theme.CreateText("Count", badgeBg.transform, "Hand · 0", 12.5f,
                HoloTheme.InkOnDark, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(handCountBadgeLabel.rectTransform, 8f, 0f, 8f, 0f);
        }

        void BuildArchiveModal()
        {
            var backdrop = theme.CreateImage("ArchiveModalBackdrop", tableFrame, null,
                new Color(0.04f, 0.16f, 0.30f, 0.40f), false, true);
            HoloTheme.PlaceTopLeft(backdrop.rectTransform, 266f, 62f, 1322f, 826f);
            archiveModalBackdrop = backdrop.gameObject;

            var dismissBtn = backdrop.gameObject.AddComponent<Button>();
            dismissBtn.transition = Selectable.Transition.None;
            dismissBtn.onClick.AddListener(() => { archive = ""; uiDirty = true; });

            var dialog = theme.CreateFrostedPanel("ArchiveDialog", archiveModalBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(740f, 620f);

            var topBar = theme.CreateImage("SkyAccentTop", dialog, theme.Pill, HoloTheme.SkyPrimary, true, false);
            HoloTheme.PlaceTopLeft(topBar.rectTransform, 22f, 12f, 68f, 5f);

            archiveModalTitle = theme.CreateText("ArchiveTitle", dialog, "Archive", 20f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(archiveModalTitle.rectTransform, 22f, 22f, 560f, 30f);

            var closeBtn = HoloButton.Create(theme, "CloseArchiveBtn", dialog, "Close", HoloButtonKind.PrimarySky, 13.5f);
            HoloTheme.PlaceTopLeft(closeBtn.GetComponent<RectTransform>(), 616f, 18f, 102f, 34f);
            closeBtn.onClick = () => { archive = ""; uiDirty = true; };

            var viewport = HoloTheme.CreateRect("ArchiveViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 20f, 64f, 700f, 536f);
            viewport.gameObject.AddComponent<RectMask2D>();
            viewport.gameObject.AddComponent<Image>().color = Color.clear;

            archiveGridContent = HoloTheme.CreateRect("ArchiveGrid", viewport);
            archiveGridContent.anchorMin = new Vector2(0f, 1f);
            archiveGridContent.anchorMax = new Vector2(1f, 1f);
            archiveGridContent.pivot = new Vector2(0.5f, 1f);
            archiveGridContent.sizeDelta = Vector2.zero;

            var grid = archiveGridContent.gameObject.AddComponent<GridLayoutGroup>();
            grid.cellSize = new Vector2(158f, 224f);
            grid.spacing = new Vector2(14f, 14f);
            grid.padding = new RectOffset(8, 8, 6, 12);
            grid.constraint = GridLayoutGroup.Constraint.FixedColumnCount;
            grid.constraintCount = 4;

            var csf = archiveGridContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            var sr = viewport.gameObject.AddComponent<ScrollRect>();
            sr.viewport = viewport;
            sr.content = archiveGridContent;
            sr.horizontal = false;
            sr.vertical = true;
            sr.scrollSensitivity = 26f;

            archiveModalBackdrop.SetActive(false);
        }

        void BuildRematchModal()
        {
            var backdropImg = theme.CreateImage("RematchModalBackdrop", tableFrame, null, HoloTheme.ModalBackdropColor, false, true);
            HoloTheme.Stretch(backdropImg.rectTransform);
            rematchModalBackdrop = backdropImg.gameObject;

            var dismissBtn = backdropImg.gameObject.AddComponent<Button>();
            dismissBtn.transition = Selectable.Transition.None;
            dismissBtn.onClick.AddListener(() => { confirmReset = false; uiDirty = true; });

            var dialog = theme.CreateFrostedPanel("RematchDialog", rematchModalBackdrop.transform, HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(540f, 670f);

            rematchHeaderLabel = theme.CreateText("Title", dialog, "Rematch Options", 20f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(rematchHeaderLabel.rectTransform, 22f, 16f, 380f, 30f);

            var closeBtn = HoloButton.Create(theme, "CloseBtn", dialog, "Keep playing", HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(closeBtn.GetComponent<RectTransform>(), 406f, 16f, 114f, 30f);
            closeBtn.onClick = () => { confirmReset = false; uiDirty = true; };

            rematchSeed42Btn = HoloButton.Create(theme, "Seed42", dialog, "Demo · Seed 42", HoloButtonKind.Neutral, 14f);
            HoloTheme.PlaceTopLeft(rematchSeed42Btn.GetComponent<RectTransform>(), 22f, 56f, 240f, 36f);
            rematchSeed42Btn.onClick = () => Connect(42);

            rematchFreshSeedBtn = HoloButton.Create(theme, "FreshSeed", dialog, "Fresh shuffle", HoloButtonKind.PrimarySky, 14f);
            HoloTheme.PlaceTopLeft(rematchFreshSeedBtn.GetComponent<RectTransform>(), 274f, 56f, 246f, 36f);
            rematchFreshSeedBtn.onClick = () => Connect(Guid.NewGuid().GetHashCode() & int.MaxValue);

            rematchHumanDeckBtn = HoloButton.Create(theme, "HumanDeck", dialog, "Your Deck: Sora ▸", HoloButtonKind.SelectedSky, 13.5f);
            HoloTheme.PlaceTopLeft(rematchHumanDeckBtn.GetComponent<RectTransform>(), 22f, 100f, 240f, 38f);
            rematchHumanDeckBtn.onClick = () =>
            {
                humanDeckSlug = NextDeckSlug(humanDeckSlug);
                Connect(seed);
            };

            rematchBotDeckBtn = HoloButton.Create(theme, "BotDeck", dialog, "Opponent: AZKi ▸", HoloButtonKind.Neutral, 13.5f);
            HoloTheme.PlaceTopLeft(rematchBotDeckBtn.GetComponent<RectTransform>(), 274f, 100f, 246f, 38f);
            rematchBotDeckBtn.onClick = () =>
            {
                botDeckSlug = NextDeckSlug(botDeckSlug);
                Connect(seed);
            };

            rematchSwitchSeatBtn = HoloButton.Create(theme, "SwitchSeat", dialog, "Swap decks", HoloButtonKind.Neutral, 13.5f);
            HoloTheme.PlaceTopLeft(rematchSwitchSeatBtn.GetComponent<RectTransform>(), 22f, 146f, 240f, 36f);
            rematchSwitchSeatBtn.onClick = () =>
            {
                string tmp = humanDeckSlug;
                humanDeckSlug = botDeckSlug;
                botDeckSlug = tmp;
                humanSeat = humanSeat == "A" ? "B" : "A";
                Connect(seed);
            };

            rematchViewDecksBtn = HoloButton.Create(theme, "ViewDecks", dialog, "View Deck Lists", HoloButtonKind.PrimarySky, 13.5f);
            HoloTheme.PlaceTopLeft(rematchViewDecksBtn.GetComponent<RectTransform>(), 274f, 146f, 246f, 36f);
            rematchViewDecksBtn.onClick = () =>
            {
                confirmReset = false;
                deckModalOpen = true;
                uiDirty = true;
            };

            var botTitle = theme.CreateText("BotHeader", dialog, "Choose AI Opponent Policy", 13.5f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(botTitle.rectTransform, 22f, 192f, 340f, 22f);

            var viewport = HoloTheme.CreateRect("BotViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 22f, 218f, 498f, 430f);
            viewport.gameObject.AddComponent<RectMask2D>();
            viewport.gameObject.AddComponent<Image>().color = Color.clear;

            rematchBotListRoot = HoloTheme.CreateRect("BotContent", viewport);
            rematchBotListRoot.anchorMin = new Vector2(0f, 1f);
            rematchBotListRoot.anchorMax = new Vector2(1f, 1f);
            rematchBotListRoot.pivot = new Vector2(0.5f, 1f);
            rematchBotListRoot.sizeDelta = Vector2.zero;

            var vlg = rematchBotListRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            vlg.spacing = 6f;
            vlg.padding = new RectOffset(2, 6, 2, 6);
            vlg.childControlWidth = true;
            vlg.childControlHeight = false;
            vlg.childForceExpandWidth = true;

            var csf = rematchBotListRoot.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            var sr = viewport.gameObject.AddComponent<ScrollRect>();
            sr.viewport = viewport;
            sr.content = rematchBotListRoot;
            sr.horizontal = false;
            sr.vertical = true;
            sr.scrollSensitivity = 24f;

            foreach (var bot in BotOptions)
            {
                string policyKey = bot.Key;
                var btn = HoloButton.Create(theme, "Bot_" + policyKey, rematchBotListRoot, "Play vs " + bot.Value,
                    HoloButtonKind.Neutral, 14f);
                btn.GetComponent<RectTransform>().sizeDelta = new Vector2(0f, 38f);
                btn.onClick = () =>
                {
                    botPolicy = policyKey;
                    Connect(seed);
                };
                rematchBotButtons.Add(btn);
            }

            rematchModalBackdrop.SetActive(false);
        }

        string NextDeckSlug(string currentSlug)
        {
            if (state == null || state.decks == null || state.decks.Length == 0) return currentSlug;
            int idx = Array.FindIndex(state.decks, d => d.slug == currentSlug);
            return state.decks[(idx + 1 + state.decks.Length) % state.decks.Length].slug;
        }

        string DeckDisplayName(string slug)
        {
            if (state != null && state.decks != null)
            {
                var found = Array.Find(state.decks, d => d.slug == slug);
                if (found != null && !string.IsNullOrEmpty(found.name)) return found.name;
            }
            return slug;
        }

        void BuildDeckListModal()
        {
            // Positioned over Playmat + Right Drawer (x=266..1588) so the Left Card Preview stays 100% uncovered!
            var backdrop = theme.CreateImage("DeckListModalBackdrop", tableFrame, null,
                new Color(0.04f, 0.16f, 0.30f, 0.42f), false, true);
            HoloTheme.PlaceTopLeft(backdrop.rectTransform, 266f, 62f, 1322f, 826f);
            deckModalBackdrop = backdrop.gameObject;

            var dismissBtn = backdrop.gameObject.AddComponent<Button>();
            dismissBtn.transition = Selectable.Transition.None;
            dismissBtn.onClick.AddListener(() => { deckModalOpen = false; uiDirty = true; });

            var dialog = theme.CreateFrostedPanel("DeckListDialog", deckModalBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(1180f, 776f);

            var title = theme.CreateText("DeckListTitle", dialog, "Current Deck Lists", 21f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(title.rectTransform, 22f, 14f, 260f, 32f);

            var hint = theme.CreateText("DeckHint", dialog, "Hover any card to inspect its art & English summary on the left.",
                12.5f, HoloTheme.InkSecondary, FontStyles.Normal, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(hint.rectTransform, 250f, 16f, 520f, 28f);

            var closeBtn = HoloButton.Create(theme, "CloseDeckBtn", dialog, "Close (Esc)", HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(closeBtn.GetComponent<RectTransform>(), 1044f, 14f, 114f, 32f);
            closeBtn.onClick = () => { deckModalOpen = false; uiDirty = true; };

            // Deck selector tabs row
            deckTabsRoot = HoloTheme.CreateRect("DeckTabsRow", dialog);
            HoloTheme.PlaceTopLeft(deckTabsRoot, 22f, 54f, 1136f, 38f);
            var tabHlg = deckTabsRoot.gameObject.AddComponent<HorizontalLayoutGroup>();
            tabHlg.spacing = 10f;
            tabHlg.childControlWidth = true;
            tabHlg.childControlHeight = true;
            tabHlg.childForceExpandWidth = true;
            tabHlg.childForceExpandHeight = true;

            // Selected deck banner (Oshi thumbnail + counts + quick Play / Opponent buttons)
            var banner = theme.CreateImage("DeckBanner", dialog, theme.RoundedBox,
                new Color(1f, 1f, 1f, 0.68f), true, false);
            HoloTheme.PlaceTopLeft(banner.rectTransform, 22f, 100f, 1136f, 76f);

            deckOshiPreview = theme.CreateImage("OshiThumb", banner.transform, null, Color.white, false, true);
            deckOshiPreview.preserveAspect = true;
            HoloTheme.PlaceTopLeft(deckOshiPreview.rectTransform, 12f, 6f, 46f, 64f);

            deckDetailTitle = theme.CreateText("DeckName", banner.transform, "Deck", 18.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(deckDetailTitle.rectTransform, 70f, 10f, 560f, 28f);

            deckDetailMeta = theme.CreateText("DeckMeta", banner.transform, "1 Oshi · 50 Main · 20 Cheer", 13f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(deckDetailMeta.rectTransform, 70f, 40f, 580f, 24f);

            deckPlayAsHumanBtn = HoloButton.Create(theme, "PlayAsDeckBtn", banner.transform, "Play this deck", HoloButtonKind.PrimarySky, 13.5f);
            HoloTheme.PlaceTopLeft(deckPlayAsHumanBtn.GetComponent<RectTransform>(), 756f, 19f, 178f, 38f);

            deckSetAsBotBtn = HoloButton.Create(theme, "SetBotDeckBtn", banner.transform, "Set as opponent", HoloButtonKind.Neutral, 13.5f);
            HoloTheme.PlaceTopLeft(deckSetAsBotBtn.GetComponent<RectTransform>(), 946f, 19f, 178f, 38f);

            // Scrollable Deck Cards Content
            var viewport = HoloTheme.CreateRect("DeckCardsViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 22f, 184f, 1136f, 574f);
            viewport.gameObject.AddComponent<RectMask2D>();
            viewport.gameObject.AddComponent<Image>().color = Color.clear;

            deckCardsScrollContent = HoloTheme.CreateRect("DeckCardsContent", viewport);
            deckCardsScrollContent.anchorMin = new Vector2(0f, 1f);
            deckCardsScrollContent.anchorMax = new Vector2(1f, 1f);
            deckCardsScrollContent.pivot = new Vector2(0.5f, 1f);
            deckCardsScrollContent.sizeDelta = Vector2.zero;

            var vlg = deckCardsScrollContent.gameObject.AddComponent<VerticalLayoutGroup>();
            vlg.spacing = 12f;
            vlg.padding = new RectOffset(4, 12, 4, 14);
            vlg.childControlWidth = true;
            vlg.childControlHeight = true;
            vlg.childForceExpandWidth = true;
            vlg.childForceExpandHeight = false;

            var csf = deckCardsScrollContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            deckCardsScrollRect = viewport.gameObject.AddComponent<ScrollRect>();
            deckCardsScrollRect.viewport = viewport;
            deckCardsScrollRect.content = deckCardsScrollContent;
            deckCardsScrollRect.horizontal = false;
            deckCardsScrollRect.vertical = true;
            deckCardsScrollRect.scrollSensitivity = 32f;

            deckModalBackdrop.SetActive(false);
        }

        void BuildStatusBanner()
        {
            var backdrop = theme.CreateImage("StatusOverlay", tableFrame, null, new Color(0.05f, 0.20f, 0.36f, 0.32f), false, true);
            HoloTheme.Stretch(backdrop.rectTransform);
            statusBannerModal = backdrop.gameObject;

            var card = theme.CreateFrostedPanel("StatusCard", statusBannerModal.transform, HoloTheme.GlassModalTint, true, true);
            card.anchorMin = new Vector2(0.5f, 0.5f);
            card.anchorMax = new Vector2(0.5f, 0.5f);
            card.pivot = new Vector2(0.5f, 0.5f);
            card.sizeDelta = new Vector2(560f, 210f);

            statusBannerText = theme.CreateText("StatusText", card, "Opening your match…", 20f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.Center, true);
            HoloTheme.PlaceTopLeft(statusBannerText.rectTransform, 28f, 26f, 504f, 110f);

            reconnectButton = HoloButton.Create(theme, "ReconnectBtn", card, "Reconnect", HoloButtonKind.PrimarySky, 15f);
            HoloTheme.PlaceTopLeft(reconnectButton.GetComponent<RectTransform>(), 180f, 146f, 200f, 42f);
            reconnectButton.onClick = () => Connect(seed);
        }

        void RefreshAllUI()
        {
            RefreshHeader();

            if (!string.IsNullOrEmpty(fault))
            {
                statusBannerModal.SetActive(true);
                statusBannerText.text = "Cannot open the table\n<size=14><color=#486989>" + fault + "</color></size>";
                reconnectButton.gameObject.SetActive(true);
                rematchModalBackdrop.SetActive(false);
                deckModalBackdrop.SetActive(false);
                searchModalBackdrop.SetActive(false);
                return;
            }

            if (state == null)
            {
                statusBannerModal.SetActive(true);
                statusBannerText.text = "Opening your match…";
                reconnectButton.gameObject.SetActive(false);
                rematchModalBackdrop.SetActive(false);
                deckModalBackdrop.SetActive(false);
                searchModalBackdrop.SetActive(false);
                return;
            }

            statusBannerModal.SetActive(false);
            RefreshStageAndPiles();
            RefreshEdgePeekHand();
            RefreshInspectorIfChanged(true);
            RefreshMatchLog();
            RefreshMidlineActionBar();
            RefreshArchiveModal();
            RefreshCheerTransferModal();
            RefreshSearchModal();
            RefreshRematchModal();
            RefreshDeckListModal();
        }

        void RefreshHeader()
        {
            headerSeedLabel.text = "Seed " + seed;
            headerDecksBtn.SetKind(deckModalOpen ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral);
            headerRematchBtn.SetText(confirmReset ? "Keep playing" : "Rematch");
            headerRematchBtn.SetKind(confirmReset ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral);

            // Show active player's Cheer colours dynamically
            if (state != null && state.decks != null)
            {
                var myDeck = Array.Find(state.decks, d => d.slug == (state.humanDeck ?? humanDeckSlug));
                string[] cols = (myDeck != null && myDeck.cheerColors != null) ? myDeck.cheerColors : new string[0];
                bool hasA = cols.Length >= 1;
                bool hasB = cols.Length >= 2;
                headerCheerIconA.gameObject.SetActive(hasA);
                headerCheerTxtA.gameObject.SetActive(hasA);
                if (hasA)
                {
                    headerCheerIconA.sprite = ColourIconSprite(cols[0]);
                    headerCheerTxtA.text = Title(cols[0]);
                }
                headerCheerIconB.gameObject.SetActive(hasB);
                headerCheerTxtB.gameObject.SetActive(hasB);
                if (hasB)
                {
                    headerCheerIconB.sprite = ColourIconSprite(cols[1]);
                    headerCheerTxtB.text = Title(cols[1]);
                }
            }

            if (state == null)
            {
                headerTurnLabel.text = "Opening table";
                UpdatePhaseStepper(-1);
                return;
            }

            headerTurnLabel.text = state.gameOver ? state.result :
                (state.turn == 0 ? "Opening setup" : "Turn " + state.turn + " · " + state.active);

            int activeIdx = -1;
            if (!state.gameOver && state.turn > 0 && !string.IsNullOrEmpty(state.phase))
            {
                for (int i = 0; i < PhaseNames.Length; i++)
                {
                    if (state.phase.IndexOf(PhaseNames[i], StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        activeIdx = i;
                        break;
                    }
                }
            }
            UpdatePhaseStepper(activeIdx);
        }

        void UpdatePhaseStepper(int activePhaseIndex)
        {
            for (int i = 0; i < PhaseNames.Length; i++)
            {
                bool active = i == activePhaseIndex;
                bool passed = activePhaseIndex >= 0 && i < activePhaseIndex;
                phaseStepPills[i].color = active ? HoloTheme.SkyPrimary : Color.clear;
                phaseStepLabels[i].color = active ? Color.white :
                    (passed ? HoloTheme.SkyDeep : HoloTheme.InkSecondary);
            }
        }

        void RefreshStageAndPiles()
        {
            // Opponent hand fan
            int count = Mathf.Min(10, state.bot.count);
            for (int i = 0; i < opponentHandBacks.Count; i++)
            {
                bool show = i < count;
                opponentHandBacks[i].gameObject.SetActive(show);
                if (show)
                {
                    float t = i - (count - 1) * 0.5f;
                    opponentHandBacks[i].rectTransform.anchoredPosition = new Vector2(t * 18f, -Mathf.Abs(t) * 0.45f);
                    opponentHandBacks[i].rectTransform.localRotation = Quaternion.Euler(0f, 0f, -t * 1.6f);
                }
            }
            opponentHandLabel.text = state.botName + "  ·  Hand " + state.bot.count;
            playerSeatWatermark.text = state.humanName;

            // Midline status capsule vs. Eye-Catching Forced-Effect Action Banner (Item 3)
            bool hasForcedBanner = !busy && !state.botPending && !state.gameOver && !PickerOpen && !CheerTransferOpen &&
                                   !TargetModeActive && !string.IsNullOrEmpty(state.effectBannerText);
            if (effectBannerRoot != null)
            {
                effectBannerRoot.gameObject.SetActive(hasForcedBanner);
                if (midStatusPillObj != null) midStatusPillObj.SetActive(!hasForcedBanner);
                if (hasForcedBanner)
                {
                    if (state.effectBannerText != lastEffectBannerText)
                    {
                        lastEffectBannerText = state.effectBannerText;
                        effectBannerPopTime = Time.realtimeSinceStartup;
                    }
                    effectBannerLabel.text = state.effectBannerText;
                    Sprite thumb = !string.IsNullOrEmpty(state.effectBannerCard) ? CardSprite(state.effectBannerCard) : null;
                    bool hasThumb = thumb != null;
                    effectBannerCardArt.gameObject.SetActive(hasThumb);
                    if (hasThumb) effectBannerCardArt.sprite = thumb;
                    float tx = hasThumb ? 56f : 18f;
                    float tw = hasThumb ? 572f : 604f;
                    HoloTheme.PlaceTopLeft(effectBannerLabel.rectTransform, tx, 26f, tw, 34f);
                    HoloTheme.PlaceTopLeft(effectBannerTag.transform.parent.GetComponent<RectTransform>(), tx, 7f, 118f, 18f);
                }
                else
                {
                    lastEffectBannerText = "";
                }
            }

            // Point 3: Show Temporary Flipped-Up Revealed Cheer Card Showcase until recipient is chosen!
            bool showRevealedCheer = !busy && !state.botPending && !state.gameOver && !PickerOpen && !CheerTransferOpen &&
                                     !string.IsNullOrEmpty(state.revealedCheer);
            if (revealedCheerShowcase != null)
            {
                revealedCheerShowcase.gameObject.SetActive(showRevealedCheer);
                if (showRevealedCheer)
                {
                    if (state.revealedCheer != lastRevealedCheerId)
                    {
                        lastRevealedCheerId = state.revealedCheer;
                        revealedCheerPopTime = Time.realtimeSinceStartup;
                    }
                    revealedCheerCardFace.sprite = CardSprite(state.revealedCheer);
                    CardInfo rcInfo;
                    revealedCheerNameLabel.text = catalog.TryGetValue(state.revealedCheer, out rcInfo)
                        ? rcInfo.display_name_en : "REVEALED";
                }
                else
                {
                    lastRevealedCheerId = "";
                }
            }

            CardInfo cheerInfo;
            if (!hasForcedBanner && !busy && !string.IsNullOrEmpty(state.revealedCheer) && catalog.TryGetValue(state.revealedCheer, out cheerInfo))
            {
                midlineCheerIcon.gameObject.SetActive(true);
                midlineCheerIcon.sprite = ColourIconSprite(cheerInfo.colors != null && cheerInfo.colors.Length > 0 ? cheerInfo.colors[0] : "none");
                midlineStatusLabel.rectTransform.offsetMin = new Vector2(34f, 0f);
                midlineStatusLabel.text = cheerInfo.display_name_en + " · Click a recipient";
            }
            else if (!hasForcedBanner)
            {
                midlineCheerIcon.gameObject.SetActive(false);
                midlineStatusLabel.rectTransform.offsetMin = new Vector2(12f, 0f);
                string phase = state.gameOver ? state.result :
                    (state.turn == 0 ? "Opening setup" : state.active + "  /  " + state.phase);
                string targetStatus = TargetModeActive ? GetTargetModeMidlineText() : null;
                midlineStatusLabel.text = !string.IsNullOrEmpty(targetStatus) ? targetStatus :
                    (pendingBoard != null ? EventDescription() :
                    (state.botPending ? (state.botName + " is playing…") : phase));
            }

            BindSideStage(state.bot, false);
            BindSideStage(state.human, true);
            BindSidePiles(state.bot, false);
            BindSidePiles(state.human, true);
        }

        void UpdateEffectBannerPulse()
        {
            if (effectBannerRoot != null && effectBannerRoot.gameObject.activeSelf)
            {
                float elapsed = Time.realtimeSinceStartup - effectBannerPopTime;
                float pop = elapsed < 0.25f ? (1f + Mathf.Sin((elapsed / 0.25f) * Mathf.PI) * 0.045f) : 1f;
                effectBannerRoot.localScale = new Vector3(pop, pop, 1f);
                if (effectBannerRim != null)
                {
                    Color c = HoloTheme.AuraSelected;
                    c.a = 0.62f + 0.38f * (0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * 4.5f));
                    effectBannerRim.color = c;
                }
            }
            if (revealedCheerShowcase != null && revealedCheerShowcase.gameObject.activeSelf)
            {
                float elapsed = Time.realtimeSinceStartup - revealedCheerPopTime;
                float pop = elapsed < 0.28f ? Mathf.Lerp(0.75f, 1f, Mathf.SmoothStep(0f, 1f, elapsed / 0.28f)) : 1f;
                revealedCheerShowcase.localScale = new Vector3(pop, pop, 1f);
                if (revealedCheerAura != null)
                {
                    Color c = HoloTheme.AuraEligible;
                    c.a = 0.78f + 0.22f * Mathf.Sin(Time.unscaledTime * 3.2f);
                    revealedCheerAura.color = c;
                }
            }
        }

        void BindSideStage(Side side, bool own)
        {
            string prefix = own ? "own/" : "opponent/";
            var slotMap = new Dictionary<string, Slot>();
            if (side.slots != null)
            {
                foreach (var s in side.slots) slotMap[s.zone] = s;
            }

            string[] zones = { "Center", "Collab", "Back1", "Back2", "Back3", "Back4", "Back5" };
            foreach (string z in zones)
            {
                string key = prefix + z;
                HoloStageSlotView view;
                if (!stageViews.TryGetValue(key, out view)) continue;

                Slot slot;
                slotMap.TryGetValue(z, out slot);
                bool occupied = slot != null && (slot.hidden || !string.IsNullOrEmpty(slot.number));
                bool hidden = slot != null && slot.hidden && string.IsNullOrEmpty(slot.number);
                Sprite face = hidden ? TableSprite("BackB") : (occupied ? CardSprite(slot.number) : null);
                List<AttachedCheer> cheers = null;
                if (slot != null) attached.TryGetValue(slot, out cheers);

                int maxHp = slot != null ? slot.hp : 0;
                int remHp = slot != null ? Mathf.Max(0, slot.hp - slot.damage) : 0;
                bool canClick = availableCards.Contains(key) && !busy && !confirmReset && !deckModalOpen && !PickerOpen && !CheerTransferOpen;
                bool dropHere = !string.IsNullOrEmpty(dragHandKey) && HasDrop(key);
                CardFocusState focusState = FocusFor(key);
                bool dimNonTargets = IsForcedBoardTargetSelection() && occupied && focusState == CardFocusState.None;
                string dmgPrev = null;
                bool dmgLethal = false;
                if (!own && occupied)
                    TryGetArtDamagePreviewForTarget(key, remHp, out dmgPrev, out dmgLethal);

                view.Bind(theme, occupied, face, slot != null && slot.rested,
                    remHp, maxHp, cheers, ColourIconSprite, CardSprite, focusState, canClick, dropHere,
                    dimNonTargets, slot != null ? slot.supportAttachments : null, dmgPrev, dmgLethal);
            }

            // Oshi slot
            string oshiKey = prefix + "Oshi";
            HoloStageSlotView oshiView;
            if (stageViews.TryGetValue(oshiKey, out oshiView))
            {
                bool hasOshi = !string.IsNullOrEmpty(side.oshi);
                bool canClickOshi = availableCards.Contains(oshiKey) && !busy && !confirmReset && !deckModalOpen && !PickerOpen && !CheerTransferOpen;
                CardFocusState oshiFocus = FocusFor(oshiKey);
                bool dimOshi = IsForcedBoardTargetSelection() && hasOshi && oshiFocus == CardFocusState.None;
                oshiView.Bind(theme, hasOshi, CardSprite(side.oshi), false, 0, 0, null,
                    ColourIconSprite, CardSprite, oshiFocus, canClickOshi, false, dimOshi);
            }
        }

        void BindSidePiles(Side side, bool own)
        {
            string prefix = own ? "own/" : "opponent/";
            int oshiMaxLife = 6;
            CardInfo oshiCard;
            if (!string.IsNullOrEmpty(side.oshi) && catalog.TryGetValue(side.oshi, out oshiCard) && oshiCard.life > 0)
                oshiMaxLife = oshiCard.life;

            pileViews[prefix + "Deck"].Bind(side.deck, TableSprite("BackB"), null, FocusFor(prefix + "Deck"), false);
            pileViews[prefix + "Power"].Bind(side.power, TableSprite("BackB"), null, FocusFor(prefix + "Power"), false);
            pileViews[prefix + "Cheer"].Bind(side.cheer, TableSprite("BackA"), null, FocusFor(prefix + "Cheer"), false);
            pileViews[prefix + "Life"].Bind(side.life, TableSprite("BackA"), null, FocusFor(prefix + "Life"), false, oshiMaxLife);

            int archLen = side.archive != null ? side.archive.Length : 0;
            string topArch = archLen > 0 ? side.archive[archLen - 1] : null;
            pileViews[prefix + "Archive"].Bind(archLen, CardSprite(topArch), topArch,
                FocusFor(prefix + "Archive"), !confirmReset && !deckModalOpen && !PickerOpen);
        }

        void OnHandHoverChanged(int idx, bool entered)
        {
            if (entered)
            {
                hoveredHandIndex = idx;
                if (idx >= 0 && idx < handCardViews.Count)
                    handCardViews[idx].slotRoot.SetAsLastSibling();
            }
            else if (hoveredHandIndex == idx)
            {
                hoveredHandIndex = -1;
                MarkCardHoverExit();
            }
            ApplyHandNeighborPush();
        }

        void ApplyHandNeighborPush()
        {
            for (int i = 0; i < handCardViews.Count; i++)
            {
                if (!handCardViews[i].gameObject.activeSelf) continue;
                if (hoveredHandIndex < 0 || i == hoveredHandIndex)
                {
                    handCardViews[i].SetNeighborPush(0f);
                }
                else
                {
                    int delta = i - hoveredHandIndex;
                    float sign = delta < 0 ? -1f : 1f;
                    float mag = 58f / Mathf.Abs(delta);
                    handCardViews[i].SetNeighborPush(sign * mag);
                }
            }
        }

        void RefreshEdgePeekHand()
        {
            bool inspecting = !PickerOpen && state.inspected != null && state.inspected.Length > 0;
            string[] cards = inspecting ? state.inspected : state.human.hand;
            if (cards == null) cards = new string[0];

            if (handCountBadgeLabel != null)
                handCountBadgeLabel.text = (inspecting ? "Inspect · " : "Hand · ") + cards.Length;

            while (handCardViews.Count < cards.Length)
            {
                var cardView = HoloHandCardView.Create(theme, handDockRoot, 58f, 81f);
                cardView.onHoverCard = id => MarkCardHoverEnter(id);
                cardView.onHoverIndexChanged = OnHandHoverChanged;
                cardView.onClickHandCard = ClickHandCard;
                cardView.onRightClickHandCard = OpenCardContextMenu;
                cardView.onBeginDragCard = BeginHandDrag;
                cardView.onDragCard = UpdateHandDrag;
                cardView.onEndDragCard = EndHandDrag;
                handCardViews.Add(cardView);
            }

            const float dockW = 1322f;
            float pitch = cards.Length <= 1 ? 0f : Mathf.Min(64f, 940f / (cards.Length - 1));
            float spread = cards.Length == 0 ? 0f : (cards.Length - 1) * pitch;
            float startX = (dockW - spread) * 0.5f;

            if (hoveredHandIndex >= cards.Length) hoveredHandIndex = -1;

            for (int i = 0; i < handCardViews.Count; i++)
            {
                bool show = i < cards.Length;
                handCardViews[i].gameObject.SetActive(show);
                if (!show)
                {
                    handCardViews[i].ResetHoverState();
                    continue;
                }

                string key = (inspecting ? "inspected/" : "hand/") + i;
                var rt = handCardViews[i].slotRoot;
                rt.anchorMin = new Vector2(0f, 0.5f);
                rt.anchorMax = new Vector2(0f, 0.5f);
                rt.pivot = new Vector2(0.5f, 0.5f);

                float dist = cards.Length < 2 ? 0f : (2f * i / (cards.Length - 1) - 1f);
                float tilt = -dist * 4.2f;
                float arcY = -10f - dist * dist * 5.5f;
                float targetX = startX + i * pitch;

                CardFocusState focus = FocusFor(key);
                bool canSelect = !busy && !confirmReset && !deckModalOpen && !PickerOpen && string.IsNullOrEmpty(archive) && availableCards.Contains(key);
                bool canDrag = !inspecting && !busy && !confirmReset && !deckModalOpen && !PickerOpen && string.IsNullOrEmpty(archive) &&
                               state.drops != null && state.drops.Any(d => d.hand == key);
                bool menuLocked = ContextMenuOpen && contextMenuKey == key;

                handCardViews[i].Bind(i, key, cards[i], CardSprite(cards[i]), focus, canSelect, canDrag,
                    tilt, targetX, arcY, key == dragHandKey, menuLocked);
                anchorTransforms[key] = rt;
            }

            for (int i = 0; i < cards.Length; i++)
                handCardViews[i].slotRoot.SetSiblingIndex(i);
            if (hoveredHandIndex >= 0 && hoveredHandIndex < cards.Length)
                handCardViews[hoveredHandIndex].slotRoot.SetAsLastSibling();
            ApplyHandNeighborPush();
        }

        void RefreshArchiveModal()
        {
            if (archiveModalBackdrop == null) return;
            bool open = !string.IsNullOrEmpty(archive) && !confirmReset && !deckModalOpen && !PickerOpen;
            archiveModalBackdrop.SetActive(open);
            if (!open) return;

            string[] cards = (archive == state.humanName ? state.human.archive : state.bot.archive) ?? new string[0];
            string key = archive + "|" + cards.Length + "|" + (cards.Length > 0 ? cards[cards.Length - 1] : "");
            if (key == renderedArchiveKey) return;
            renderedArchiveKey = key;

            archiveModalTitle.text = archive + " Archive · " + cards.Length + " cards";
            for (int i = archiveGridContent.childCount - 1; i >= 0; i--)
                Destroy(archiveGridContent.GetChild(i).gameObject);

            for (int i = cards.Length - 1; i >= 0; i--)
            {
                string cid = cards[i];
                var cell = HoloTheme.CreateRect("ArchCard_" + i, archiveGridContent);
                var bg = theme.CreateImage("Bg", cell, theme.RoundedBox, new Color(1f, 1f, 1f, 0.90f), true, true);
                HoloTheme.Stretch(bg.rectTransform);
                var rim = theme.CreateImage("Rim", cell, theme.RoundedOutline, new Color(0.55f, 0.78f, 0.94f, 0.55f), true, false);
                HoloTheme.Stretch(rim.rectTransform);
                var face = theme.CreateImage("Art", cell, CardSprite(cid), Color.white, false, false);
                face.preserveAspect = true;
                HoloTheme.PlaceTopLeft(face.rectTransform, 14f, 8f, 130f, 182f);

                CardInfo info;
                string disp = catalog.TryGetValue(cid, out info) ? info.display_name_en : cid;
                var lbl = theme.CreateText("Name", cell, disp, 11.5f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.PlaceTopLeft(lbl.rectTransform, 6f, 194f, 146f, 24f);

                string hoverCid = cid;
                var trig = bg.gameObject.AddComponent<EventTrigger>();
                var ent = new EventTrigger.Entry { eventID = EventTriggerType.PointerEnter };
                ent.callback.AddListener(_ => MarkCardHoverEnter(hoverCid));
                trig.triggers.Add(ent);
                var ex = new EventTrigger.Entry { eventID = EventTriggerType.PointerExit };
                ex.callback.AddListener(_ => MarkCardHoverExit());
                trig.triggers.Add(ex);
            }
        }

        void ResolveActiveInspectorTarget(out string cardNumber, out Slot slotRef)
        {
            cardNumber = hoveredCardId;
            slotRef = hoveredSlot;

            if (string.IsNullOrEmpty(cardNumber) && state != null)
            {
                string key = selectedCards.LastOrDefault();
                if (!string.IsNullOrEmpty(key))
                {
                    Side side = key.StartsWith("opponent/") ? state.bot : state.human;
                    Slot sel = side.slots != null ? side.slots.FirstOrDefault(s => key.EndsWith("/" + s.zone)) : null;
                    if (sel != null && !(sel.hidden && string.IsNullOrEmpty(sel.number)))
                    {
                        cardNumber = sel.number;
                        slotRef = sel;
                    }
                    else if (key.StartsWith("hand/") || key.StartsWith("inspected/"))
                    {
                        string[] arr = key.StartsWith("hand/") ? state.human.hand : state.inspected;
                        int idx;
                        if (arr != null && int.TryParse(key.Split('/')[1], out idx) && idx >= 0 && idx < arr.Length)
                            cardNumber = arr[idx];
                    }
                    else if (key.EndsWith("/Oshi"))
                    {
                        cardNumber = side.oshi;
                    }
                }

                // Friendly default preview so the Card Preview panel never starts empty!
                if (string.IsNullOrEmpty(cardNumber))
                {
                    Slot centerSlot = state.human.slots != null
                        ? state.human.slots.FirstOrDefault(s => s.zone == "Center" && !string.IsNullOrEmpty(s.number))
                        : null;
                    if (centerSlot != null)
                    {
                        cardNumber = centerSlot.number;
                        slotRef = centerSlot;
                    }
                    else if (state.human.hand != null && state.human.hand.Length > 0)
                    {
                        cardNumber = state.human.hand[0];
                    }
                    else
                    {
                        cardNumber = state.human.oshi;
                    }
                }
            }
        }

        void RefreshInspectorIfChanged(bool force = false)
        {
            string cardId;
            Slot slot;
            ResolveActiveInspectorTarget(out cardId, out slot);
            CardInfo info;
            if (string.IsNullOrEmpty(cardId) || !catalog.TryGetValue(cardId, out info)) return;

            string compositeKey = cardId + "|" + (slot != null ? (slot.zone + ":" + slot.damage + ":" + (slot.attachments != null ? slot.attachments.Length : 0)) : "noslot");
            if (!force && compositeKey == lastShownInspectorKey) return;
            lastShownInspectorKey = compositeKey;

            inspectorCardFace.sprite = CardSprite(cardId);
            inspectorTitle.text = info.display_name_en;

            string stats = Title(info.card_type) +
                (info.limited ? " · LIMITED" : "") +
                (string.IsNullOrEmpty(info.bloom_level) ? "" : " · " + Title(info.bloom_level)) +
                (info.hp > 0 ? (" · HP " + (slot != null && slot.hp > 0 ? (Mathf.Max(0, slot.hp - slot.damage) + "/" + slot.hp) : info.hp.ToString()))
                             : (info.life > 0 ? " · Life " + info.life : ""));
            inspectorMeta.text = info.card_id + "  ·  " + stats;

            string[] cols = info.colors ?? new string[0];
            for (int i = 0; i < inspectorColorIcons.Count; i++)
            {
                bool show = i < cols.Length;
                inspectorColorIcons[i].gameObject.SetActive(show);
                if (show) inspectorColorIcons[i].sprite = ColourIconSprite(cols[i]);
            }

            List<AttachedCheer> slotCheers = null;
            if (slot != null) attached.TryGetValue(slot, out slotCheers);
            if (slot != null)
            {
                inspectorCheerRow.SetActive(true);
                string cheerStr = (slotCheers == null || slotCheers.Count == 0)
                    ? "Attached Cheer: None"
                    : string.Join("  ·  ", slotCheers.Select(g => Title(g.ColorName) + " ×" + g.Count).ToArray());
                inspectorCheerText.text = cheerStr;
            }
            else
            {
                inspectorCheerRow.SetActive(false);
            }

            if (slot != null && slot.supportAttachments != null && slot.supportAttachments.Length > 0)
            {
                inspectorSupportRow.SetActive(true);
                var grouped = slot.supportAttachments
                    .GroupBy(a => a.name + "|" + a.subtype)
                    .Select(g =>
                    {
                        var first = g.First();
                        string st = string.IsNullOrEmpty(first.subtype) ? "Sup" : first.subtype;
                        return first.name + (g.Count() > 1 ? (" ×" + g.Count()) : "") + " (" + st + ")";
                    }).ToArray();
                inspectorSupportText.text = string.Join(" · ", grouped);
            }
            else
            {
                inspectorSupportRow.SetActive(false);
            }

            inspectorSummary.text = info.summary_en ?? "";

            // Rebuild compact Art cost cards
            foreach (var go in inspectorArtCards) Destroy(go);
            inspectorArtCards.Clear();

            var arts = info.arts ?? new ArtInfo[0];
            for (int i = 0; i < arts.Length && i < 2; i++)
            {
                var art = arts[i];
                var cardBg = theme.CreateImage("ArtInfo_" + i, inspectorArtsRoot, theme.ButtonCapsule,
                    new Color(1f, 1f, 1f, 0.86f), true, false);
                cardBg.rectTransform.sizeDelta = new Vector2(0f, 40f);
                var cardRim = theme.CreateImage("Rim", cardBg.transform, theme.ButtonCapsuleRim,
                    new Color(0.54f, 0.78f, 0.95f, 0.55f), true, false);
                HoloTheme.Stretch(cardRim.rectTransform);

                var titleTxt = theme.CreateText("ArtTitle", cardBg.transform,
                    "Art " + (i + 1) + " · <color=#0284C7>" + art.printed_damage + "</color>", 12f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                HoloTheme.PlaceTopLeft(titleTxt.rectTransform, 12f, 3f, 130f, 18f);

                var costs = art.cost ?? new CostInfo[0];
                int totalIcons = costs.Sum(c => c.amount);
                string costText = totalIcons == 0
                    ? "Free"
                    : string.Join(" + ", costs.Select(c => c.amount + " " + (c.color == "colorless" ? "Any" : Title(c.color))).ToArray());

                var costLbl = theme.CreateText("CostText", cardBg.transform, costText, 10f, HoloTheme.InkSecondary,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                HoloTheme.PlaceTopLeft(costLbl.rectTransform, 12f, 21f, 132f, 15f);

                if (totalIcons == 0)
                {
                    var freeIcon = theme.CreateImage("Free", cardBg.transform, TableSprite("costfree"), Color.white, false, false);
                    freeIcon.preserveAspect = true;
                    HoloTheme.PlaceTopLeft(freeIcon.rectTransform, 188f, 9f, 18f, 22f);
                }
                else
                {
                    float iconX = 208f - Mathf.Min(4, totalIcons) * 16f;
                    int drawn = 0;
                    foreach (var cost in costs)
                    {
                        Sprite sp = ColourIconSprite(cost.color);
                        for (int n = 0; n < cost.amount && drawn < 4; n++, drawn++)
                        {
                            var ic = theme.CreateImage("CostIcon_" + drawn, cardBg.transform, sp, Color.white, false, false);
                            ic.preserveAspect = true;
                            HoloTheme.PlaceTopLeft(ic.rectTransform, iconX, 10f, 15f, 19f);
                            iconX += 16f;
                        }
                    }
                }

                inspectorArtCards.Add(cardBg.gameObject);
            }
        }

        void RefreshMatchLog()
        {
            var lines = state.log ?? new string[0];
            if (renderedLogVersion == state.version && renderedLogLength == lines.Length) return;
            renderedLogVersion = state.version;
            renderedLogLength = lines.Length;

            logCountBadge.text = lines.Length + " events";
            if (logTogglePillBtn != null)
            {
                string latest = lines.Length > 0 ? lines[lines.Length - 1] : "Opening match";
                if (latest.Length > 26) latest = latest.Substring(0, 24) + "…";
                logTogglePillBtn.SetText("<color=#22C55E>●</color> " + latest + " ▸");
            }

            for (int i = logContentRoot.childCount - 1; i >= 0; i--)
                Destroy(logContentRoot.GetChild(i).gameObject);

            for (int i = lines.Length - 1; i >= 0; i--)
            {
                bool newest = i == lines.Length - 1;
                var row = HoloTheme.CreateRect("LogRow_" + i, logContentRoot);
                var rowLayout = row.gameObject.AddComponent<HorizontalLayoutGroup>();
                rowLayout.spacing = 7f;
                rowLayout.padding = new RectOffset(4, 4, 2, 2);
                rowLayout.childControlWidth = true;
                rowLayout.childControlHeight = true;
                rowLayout.childForceExpandWidth = false;
                rowLayout.childForceExpandHeight = true;

                var bar = theme.CreateImage("AccentBar", row, theme.Pill,
                    newest ? HoloTheme.SkyPrimary : new Color(0.55f, 0.78f, 0.94f, 0.45f), true, false);
                var barLe = bar.gameObject.AddComponent<LayoutElement>();
                barLe.minWidth = 3.5f;
                barLe.preferredWidth = 3.5f;

                var txt = theme.CreateText("Line", row, lines[i], 12.2f,
                    newest ? HoloTheme.InkPrimary : HoloTheme.InkSecondary,
                    newest ? FontStyles.Bold : FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
                var txtLe = txt.gameObject.AddComponent<LayoutElement>();
                txtLe.flexibleWidth = 1f;
            }

            Canvas.ForceUpdateCanvases();
            if (logScrollRect != null) logScrollRect.verticalNormalizedPosition = 1f;
        }

        void RefreshRematchModal()
        {
            bool show = confirmReset && state != null;
            rematchModalBackdrop.SetActive(show);
            if (!show) return;

            string curHuman = !string.IsNullOrEmpty(state.humanDeck) ? state.humanDeck : humanDeckSlug;
            string curBot = !string.IsNullOrEmpty(state.botDeck) ? state.botDeck : botDeckSlug;
            rematchHeaderLabel.text = "Match Setup · " + state.humanName + " vs " + state.botName;
            rematchHumanDeckBtn.SetText("Your Deck: " + DeckDisplayName(curHuman) + " ▸");
            rematchBotDeckBtn.SetText("Opponent: " + DeckDisplayName(curBot) + " ▸");
            rematchSwitchSeatBtn.SetText("Swap decks · Replay seed " + seed);

            for (int i = 0; i < BotOptions.Length && i < rematchBotButtons.Count; i++)
            {
                bool current = BotOptions[i].Key == botPolicy;
                rematchBotButtons[i].SetText((current ? "✓ Active: " : "Play vs ") + BotOptions[i].Value);
                rematchBotButtons[i].SetKind(current ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral);
            }
        }

        void RefreshDeckListModal()
        {
            bool show = deckModalOpen && state != null && state.decks != null && state.decks.Length > 0;
            deckModalBackdrop.SetActive(show);
            if (!show) return;

            if (string.IsNullOrEmpty(activeViewedDeckSlug) ||
                Array.Find(state.decks, d => d.slug == activeViewedDeckSlug) == null)
            {
                activeViewedDeckSlug = !string.IsNullOrEmpty(state.humanDeck) ? state.humanDeck : state.decks[0].slug;
            }

            string curHuman = !string.IsNullOrEmpty(state.humanDeck) ? state.humanDeck : humanDeckSlug;
            string curBot = !string.IsNullOrEmpty(state.botDeck) ? state.botDeck : botDeckSlug;
            string modalKey = activeViewedDeckSlug + "|" + curHuman + "|" + curBot + "|" + state.decks.Length;
            if (modalKey == renderedDeckModalKey) return;
            renderedDeckModalKey = modalKey;

            for (int i = deckTabsRoot.childCount - 1; i >= 0; i--)
                Destroy(deckTabsRoot.GetChild(i).gameObject);

            foreach (var deck in state.decks)
            {
                string slug = deck.slug;
                bool active = slug == activeViewedDeckSlug;
                string badge = slug == curHuman ? " (You)" : (slug == curBot ? " (Opp)" : "");
                var tabBtn = HoloButton.Create(theme, "DeckTab_" + slug, deckTabsRoot, deck.name + badge,
                    active ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral, 14f);
                tabBtn.onClick = () =>
                {
                    activeViewedDeckSlug = slug;
                    renderedDeckModalKey = "";
                    uiDirty = true;
                };
            }

            DeckInfo selected = Array.Find(state.decks, d => d.slug == activeViewedDeckSlug) ?? state.decks[0];
            deckOshiPreview.sprite = CardSprite(selected.oshi);
            var oshiHover = deckOshiPreview.gameObject.GetComponent<EventTrigger>() ?? deckOshiPreview.gameObject.AddComponent<EventTrigger>();
            oshiHover.triggers.Clear();
            var oshiEnter = new EventTrigger.Entry { eventID = EventTriggerType.PointerEnter };
            string oshiIdCopy = selected.oshi;
            oshiEnter.callback.AddListener(_ => { hoveredCardId = oshiIdCopy; hoveredSlot = null; });
            oshiHover.triggers.Add(oshiEnter);

            int mainTotal = selected.main != null ? selected.main.Sum(e => e.quantity) : 0;
            int cheerTotal = selected.cheer != null ? selected.cheer.Sum(e => e.quantity) : 0;
            int uniqueMain = selected.main != null ? selected.main.Length : 0;
            string cheerCols = (selected.cheerColors != null && selected.cheerColors.Length > 0)
                ? string.Join(" / ", selected.cheerColors.Select(Title).ToArray())
                : "None";

            string roleBadge = selected.slug == curHuman ? "  ·  Currently Your Deck" :
                (selected.slug == curBot ? "  ·  Currently Opponent" : "");
            deckDetailTitle.text = (selected.fullName ?? selected.name) + roleBadge;
            deckDetailMeta.text = "1 Oshi (" + selected.oshi + ")  ·  " + mainTotal + " Main (" + uniqueMain + " unique)  ·  " +
                                  cheerTotal + " Cheer (" + cheerCols + ")";

            string capturedSlug = selected.slug;
            deckPlayAsHumanBtn.SetText(capturedSlug == curHuman ? "✓ Playing this deck" : "Play this deck");
            deckPlayAsHumanBtn.onClick = () =>
            {
                humanDeckSlug = capturedSlug;
                deckModalOpen = false;
                Connect(seed);
            };
            deckSetAsBotBtn.SetText(capturedSlug == curBot ? "✓ Current opponent" : "Set as opponent");
            deckSetAsBotBtn.onClick = () =>
            {
                botDeckSlug = capturedSlug;
                deckModalOpen = false;
                Connect(seed);
            };

            for (int i = deckCardsScrollContent.childCount - 1; i >= 0; i--)
                Destroy(deckCardsScrollContent.GetChild(i).gameObject);

            AddDeckSection("Oshi (1)", new[] { new DeckEntry { card_id = selected.oshi, quantity = 1 } });
            AddDeckSection("Main Deck (" + mainTotal + ")", selected.main ?? new DeckEntry[0]);
            AddDeckSection("Cheer Deck (" + cheerTotal + ")", selected.cheer ?? new DeckEntry[0]);

            Canvas.ForceUpdateCanvases();
            if (deckCardsScrollRect != null) deckCardsScrollRect.verticalNormalizedPosition = 1f;
        }

        void AddDeckSection(string heading, DeckEntry[] entries)
        {
            var hdr = theme.CreateText("SecHdr_" + heading, deckCardsScrollContent, heading, 15f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            var hdrLe = hdr.gameObject.AddComponent<LayoutElement>();
            hdrLe.minHeight = 24f;
            hdrLe.preferredHeight = 24f;

            var gridRt = HoloTheme.CreateRect("SecGrid_" + heading, deckCardsScrollContent);
            var grid = gridRt.gameObject.AddComponent<GridLayoutGroup>();
            grid.cellSize = new Vector2(174f, 250f);
            grid.spacing = new Vector2(12f, 12f);
            grid.padding = new RectOffset(2, 2, 2, 6);
            grid.constraint = GridLayoutGroup.Constraint.FixedColumnCount;
            grid.constraintCount = 6;
            var gridCsf = gridRt.gameObject.AddComponent<ContentSizeFitter>();
            gridCsf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            foreach (var entry in entries)
            {
                var cell = HoloTheme.CreateRect("DeckCard_" + entry.card_id, gridRt);
                var bg = theme.CreateImage("Bg", cell, theme.RoundedBox,
                    new Color(1f, 1f, 1f, 0.88f), true, true);
                HoloTheme.Stretch(bg.rectTransform);

                var border = theme.CreateImage("Rim", cell, theme.RoundedOutline,
                    new Color(0.55f, 0.78f, 0.94f, 0.55f), true, false);
                HoloTheme.Stretch(border.rectTransform);

                var face = theme.CreateImage("Art", cell, CardSprite(entry.card_id), Color.white, false, false);
                face.preserveAspect = true;
                HoloTheme.PlaceTopLeft(face.rectTransform, 14f, 8f, 146f, 204f);

                // Crisp ×N copy-count pill at top-right
                var qtyPill = theme.CreateImage("QtyPill", cell, theme.Pill, HoloTheme.SkyPrimary, true, false);
                HoloTheme.PlaceTopLeft(qtyPill.rectTransform, 124f, 6f, 44f, 24f);
                var qtyTxt = theme.CreateText("Qty", qtyPill.transform, "×" + entry.quantity, 13f, Color.white,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.Stretch(qtyTxt.rectTransform, 2f, 0f, 2f, 0f);

                CardInfo info;
                string dispName = catalog.TryGetValue(entry.card_id, out info) ? info.display_name_en : entry.card_id;
                var nameTxt = theme.CreateText("Name", cell, dispName, 11.5f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.PlaceTopLeft(nameTxt.rectTransform, 6f, 213f, 162f, 17f);

                var idTxt = theme.CreateText("Id", cell, entry.card_id, 10.5f, HoloTheme.InkSecondary,
                    FontStyles.Normal, TextAlignmentOptions.Center, false);
                HoloTheme.PlaceTopLeft(idTxt.rectTransform, 6f, 230f, 162f, 16f);

                string hoverCard = entry.card_id;
                var trig = bg.gameObject.AddComponent<EventTrigger>();
                var ent = new EventTrigger.Entry { eventID = EventTriggerType.PointerEnter };
                ent.callback.AddListener(_ => { hoveredCardId = hoverCard; hoveredSlot = null; });
                trig.triggers.Add(ent);
            }
        }
    }
}
