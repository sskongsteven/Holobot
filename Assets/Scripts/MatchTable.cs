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
            new KeyValuePair<string, string>("ppo_v2", "HolobotNet-v2 Transformer")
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
        Image headerCheerWhiteIcon;
        Image headerCheerGreenIcon;
        TextMeshProUGUI headerSeedLabel;
        HoloButton headerRematchBtn;

        // Left Sidebar: Card Preview (top) + Match Log (bottom)
        string hoveredCardId = "";
        Slot hoveredSlot;
        string lastShownInspectorKey = "";
        Image inspectorCardFace;
        readonly List<Image> inspectorColorIcons = new List<Image>();
        TextMeshProUGUI inspectorTitle;
        TextMeshProUGUI inspectorMeta;
        GameObject inspectorCheerRow;
        TextMeshProUGUI inspectorCheerText;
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

        Image midlineCheerIcon;
        TextMeshProUGUI midlineStatusLabel;

        readonly Dictionary<string, HoloStageSlotView> stageViews = new Dictionary<string, HoloStageSlotView>();
        readonly Dictionary<string, HoloPileView> pileViews = new Dictionary<string, HoloPileView>();
        readonly Dictionary<string, RectTransform> anchorTransforms = new Dictionary<string, RectTransform>();

        // Bottom Centered Frosted Hand Tray
        RectTransform handTrayPanel;
        TextMeshProUGUI handTrayTitle;
        HoloButton showHandButton;
        ScrollRect handScrollRect;
        RectTransform handContentRoot;
        readonly List<HoloHandCardView> handCardViews = new List<HoloHandCardView>();

        // Status / Fault Overlay
        GameObject statusBannerModal;
        TextMeshProUGUI statusBannerText;
        HoloButton reconnectButton;

        // Rematch Modal
        GameObject rematchModalBackdrop;
        TextMeshProUGUI rematchHeaderLabel;
        HoloButton rematchSwitchSeatBtn;
        HoloButton rematchSeed42Btn;
        HoloButton rematchFreshSeedBtn;
        RectTransform rematchBotListRoot;
        readonly List<HoloButton> rematchBotButtons = new List<HoloButton>();

        // Match & Selection State
        string fault = "", archive = "";
        readonly List<string> selectedCards = new List<string>();
        readonly HashSet<string> availableCards = new HashSet<string>();
        int[] visibleOptions = new int[0];
        bool busy, confirmReset;
        float started, nextBotTime;
        int seed = 42;
        string humanSeat = "A";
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
            if (headerCheerWhiteIcon != null) headerCheerWhiteIcon.sprite = TableSprite("White");
            if (headerCheerGreenIcon != null) headerCheerGreenIcon.sprite = TableSprite("Green");
            for (int i = 0; i < opponentHandBacks.Count; i++)
                opponentHandBacks[i].sprite = TableSprite("BackB");
        }

        void Connect(int nextSeed)
        {
            pendingBoard = null;
            CloseArtPicker();
            StopHandDrag();
            ClosePipe();
            state = null;
            hoveredCardId = "";
            hoveredSlot = null;
            archive = "";
            fault = "";
            selectedCards.Clear();
            seed = nextSeed;
            confirmReset = false;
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
                Send("{\"cmd\":\"start\",\"paced\":true,\"human\":\"" + humanSeat + "\",\"policy\":\"" + botPolicy + "\",\"seed\":" + seed + "}");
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
            StopHandDrag();
            busy = false;
            fault = message;
            uiDirty = true;
            Debug.LogError(message);
            ClosePipe();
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
                if (confirmReset)
                {
                    confirmReset = false;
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
                else if (!busy && state != null && state.botPending && !confirmReset && Time.realtimeSinceStartup >= nextBotTime)
                {
                    Send("{\"cmd\":\"tick\",\"version\":" + state.version + "}");
                }
                else if (busy && Time.realtimeSinceStartup - started > 30f)
                {
                    Fail("The simulator did not respond within 30 seconds.");
                }
            }

            UpdateBoardEventVisuals();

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
            BuildHandTray();
            BuildRightDrawer();
            BuildEventOverlay();
            BuildSearchModal();
            BuildRematchModal();
            BuildStatusBanner();
        }

        void BuildTopHeader()
        {
            var header = theme.CreateFrostedPanel("TopHeader", tableFrame, HoloTheme.GlassHeaderTint);
            HoloTheme.PlaceTopLeft(header, 12f, 8f, 1576f, 46f);

            var logo = theme.CreateImage("LogoMark", header, theme.LogoMark, Color.white, false, false);
            HoloTheme.PlaceTopLeft(logo.rectTransform, 14f, 10f, 26f, 26f);

            var brand = theme.CreateText("Brand", header, "Holobot", 22.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(brand.rectTransform, 46f, 5f, 118f, 36f);

            var subtitle = theme.CreateText("Subtitle", header, "START01 / MATCH TABLE", 11.5f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(subtitle.rectTransform, 154f, 7f, 185f, 32f);

            // Centered 6-Step Phase Stepper capsule
            var stepperBg = theme.CreateImage("PhaseStepperTrack", header, theme.PillOutline,
                new Color(1f, 1f, 1f, 0.72f), true, false);
            HoloTheme.PlaceTopLeft(stepperBg.rectTransform, 350f, 6f, 608f, 34f);

            var stepperRow = HoloTheme.CreateRect("StepperRow", stepperBg.transform);
            HoloTheme.Stretch(stepperRow, 10f, 3f, 10f, 3f);
            var hlg = stepperRow.gameObject.AddComponent<HorizontalLayoutGroup>();
            hlg.childAlignment = TextAnchor.MiddleCenter;
            hlg.spacing = 4f;
            hlg.childControlWidth = false;
            hlg.childControlHeight = false;
            hlg.childForceExpandWidth = false;

            float[] pillWidths = { 66f, 64f, 70f, 64f, 110f, 58f };
            for (int i = 0; i < PhaseNames.Length; i++)
            {
                var pillImg = theme.CreateImage("Phase_" + PhaseNames[i], stepperRow, theme.Pill, Color.clear, true, false);
                pillImg.rectTransform.sizeDelta = new Vector2(pillWidths[i], 26f);
                var lbl = theme.CreateText("Label", pillImg.transform, PhaseNames[i], 13f, HoloTheme.InkSecondary,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.Stretch(lbl.rectTransform, 4f, 0f, 4f, 0f);
                phaseStepPills[i] = pillImg;
                phaseStepLabels[i] = lbl;

                if (i < PhaseNames.Length - 1)
                {
                    var sep = theme.CreateText("Sep_" + i, stepperRow, "›", 14f, HoloTheme.InkMuted,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    sep.rectTransform.sizeDelta = new Vector2(14f, 26f);
                }
            }

            // Turn Status Badge
            var turnPill = theme.CreateImage("TurnBadge", header, theme.Pill, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(turnPill.rectTransform, 972f, 8f, 190f, 30f);
            headerTurnLabel = theme.CreateText("TurnText", turnPill.transform, "Opening table", 13.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(headerTurnLabel.rectTransform, 8f, 0f, 8f, 0f);

            // Deck Cheer Icons & Seed
            var cheerCaption = theme.CreateText("CheerTitle", header, "Cheer", 12.5f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(cheerCaption.rectTransform, 1176f, 8f, 46f, 30f);

            headerCheerWhiteIcon = theme.CreateImage("WhiteIcon", header, null, Color.white, false, false);
            headerCheerWhiteIcon.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerWhiteIcon.rectTransform, 1222f, 8f, 22f, 28f);

            var whiteTxt = theme.CreateText("WhiteTxt", header, "White", 12f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(whiteTxt.rectTransform, 1246f, 8f, 44f, 30f);

            headerCheerGreenIcon = theme.CreateImage("GreenIcon", header, null, Color.white, false, false);
            headerCheerGreenIcon.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerGreenIcon.rectTransform, 1292f, 8f, 22f, 28f);

            var greenTxt = theme.CreateText("GreenTxt", header, "Green", 12f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(greenTxt.rectTransform, 1316f, 8f, 48f, 30f);

            headerSeedLabel = theme.CreateText("Seed", header, "Seed 42", 12.5f, HoloTheme.InkSecondary,
                FontStyles.Normal, TextAlignmentOptions.MidlineRight, false);
            HoloTheme.PlaceTopLeft(headerSeedLabel.rectTransform, 1366f, 8f, 72f, 30f);

            headerRematchBtn = HoloButton.Create(theme, "RematchButton", header, "Rematch", HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(headerRematchBtn.GetComponent<RectTransform>(), 1448f, 8f, 116f, 30f);
            headerRematchBtn.onClick = () =>
            {
                StopHandDrag();
                confirmReset = !confirmReset;
                uiDirty = true;
            };
        }

        void BuildLeftSidebar()
        {
            // TOP CARD: Persistent Card Preview Inspector
            var previewCard = theme.CreateFrostedPanel("CardPreviewPanel", tableFrame, HoloTheme.GlassPanelTint);
            HoloTheme.PlaceTopLeft(previewCard, 12f, 62f, 268f, 522f);

            var headerLbl = theme.CreateText("Header", previewCard, "Card Preview", 16.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(headerLbl.rectTransform, 16f, 12f, 160f, 24f);

            for (int i = 0; i < 3; i++)
            {
                var colIcon = theme.CreateImage("ColorIcon_" + i, previewCard, null, Color.white, false, false);
                colIcon.preserveAspect = true;
                HoloTheme.PlaceTopLeft(colIcon.rectTransform, 232f - i * 24f, 10f, 21f, 27f);
                colIcon.gameObject.SetActive(false);
                inspectorColorIcons.Add(colIcon);
            }

            // Crisp framed card image preview
            var artFrame = theme.CreateImage("ArtShadow", previewCard, theme.PanelShadow,
                new Color(0.03f, 0.18f, 0.34f, 0.22f), true, false);
            HoloTheme.PlaceTopLeft(artFrame.rectTransform, 49f, 40f, 170f, 232f);

            inspectorCardFace = theme.CreateImage("CardImage", previewCard, null, Color.white, false, false);
            inspectorCardFace.preserveAspect = true;
            HoloTheme.PlaceTopLeft(inspectorCardFace.rectTransform, 55f, 44f, 158f, 221f);

            inspectorTitle = theme.CreateText("CardName", previewCard, "Tokino Sora", 18f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.TopLeft, true);
            HoloTheme.PlaceTopLeft(inspectorTitle.rectTransform, 16f, 272f, 236f, 42f);

            inspectorMeta = theme.CreateText("CardMeta", previewCard, "", 12f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.TopLeft, true);
            HoloTheme.PlaceTopLeft(inspectorMeta.rectTransform, 16f, 314f, 236f, 30f);

            var cheerPill = theme.CreateImage("AttachedCheerPill", previewCard, theme.RoundedBox, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(cheerPill.rectTransform, 16f, 344f, 236f, 24f);
            inspectorCheerRow = cheerPill.gameObject;
            inspectorCheerText = theme.CreateText("CheerTxt", cheerPill.transform, "", 12f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(inspectorCheerText.rectTransform, 6f, 0f, 6f, 0f);

            // Scrollable English summary so long ability text never clips
            var summaryViewport = HoloTheme.CreateRect("SummaryViewport", previewCard);
            HoloTheme.PlaceTopLeft(summaryViewport, 16f, 372f, 236f, 64f);
            summaryViewport.gameObject.AddComponent<RectMask2D>();
            var summaryScroll = summaryViewport.gameObject.AddComponent<ScrollRect>();
            summaryScroll.horizontal = false;
            summaryScroll.vertical = true;
            summaryScroll.scrollSensitivity = 18f;

            var summaryContent = HoloTheme.CreateRect("Content", summaryViewport);
            summaryContent.anchorMin = new Vector2(0f, 1f);
            summaryContent.anchorMax = new Vector2(1f, 1f);
            summaryContent.pivot = new Vector2(0.5f, 1f);
            summaryContent.sizeDelta = new Vector2(0f, 64f);
            var csf = summaryContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            inspectorSummary = theme.CreateText("SummaryText", summaryContent, "", 12.5f, HoloTheme.InkPrimary,
                FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
            var vlgSum = summaryContent.gameObject.AddComponent<VerticalLayoutGroup>();
            vlgSum.childControlWidth = true;
            vlgSum.childControlHeight = true;
            vlgSum.childForceExpandWidth = true;
            vlgSum.childForceExpandHeight = false;

            summaryScroll.viewport = summaryViewport;
            summaryScroll.content = summaryContent;

            // Art cost rows at bottom of Card Preview
            inspectorArtsRoot = HoloTheme.CreateRect("ArtsStack", previewCard);
            HoloTheme.PlaceTopLeft(inspectorArtsRoot, 16f, 440f, 236f, 74f);
            var artsLayout = inspectorArtsRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            artsLayout.spacing = 4f;
            artsLayout.childControlWidth = true;
            artsLayout.childControlHeight = false;
            artsLayout.childForceExpandWidth = true;
            artsLayout.childForceExpandHeight = false;

            // BOTTOM CARD: Always-Visible Match Log
            var logCard = theme.CreateFrostedPanel("MatchLogPanel", tableFrame, HoloTheme.GlassPanelTint);
            HoloTheme.PlaceTopLeft(logCard, 12f, 594f, 268f, 294f);

            var logHeader = theme.CreateText("LogTitle", logCard, "Match log", 16f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(logHeader.rectTransform, 16f, 10f, 150f, 24f);

            var livePill = theme.CreateImage("LivePill", logCard, theme.Pill, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(livePill.rectTransform, 190f, 12f, 62f, 20f);
            logCountBadge = theme.CreateText("Count", livePill.transform, "Live", 11f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(logCountBadge.rectTransform, 4f, 0f, 4f, 0f);

            var logViewport = HoloTheme.CreateRect("LogViewport", logCard);
            HoloTheme.PlaceTopLeft(logViewport, 12f, 40f, 244f, 242f);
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
        }

        void BuildPlaymatWell()
        {
            playmatWell = HoloTheme.CreateRect("PlaymatWell", tableFrame);
            HoloTheme.PlaceTopLeft(playmatWell, 292f, 62f, 1016f, 704f);

            var wellShadow = theme.CreateImage("WellShadow", playmatWell, theme.PanelShadow,
                new Color(0.02f, 0.16f, 0.32f, 0.22f), true, false);
            HoloTheme.Stretch(wellShadow.rectTransform, -10f, -12f, -10f, -8f);

            // Cerulean-Sapphire translucent well surface (clicking uncovered playmat clears card selection)
            var wellSurface = theme.CreateImage("WellSurface", playmatWell, theme.PlaymatWell,
                HoloTheme.PlaymatWellTint, true, true);
            HoloTheme.Stretch(wellSurface.rectTransform);
            var bgClick = wellSurface.gameObject.AddComponent<Button>();
            bgClick.transition = Selectable.Transition.None;
            bgClick.onClick.AddListener(() =>
            {
                if (!PickerOpen && CanDismissSelection()) DismissSelection();
            });

            // Opponent fanned hand backs at top center of well
            opponentHandFanRoot = HoloTheme.CreateRect("OpponentHandFan", playmatWell);
            HoloTheme.PlaceTopLeft(opponentHandFanRoot, 390f, 6f, 236f, 32f);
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
            HoloTheme.PlaceTopLeft(opponentHandLabel.rectTransform, 750f, 10f, 246f, 26f);

            playerSeatWatermark = theme.CreateText("PlayerWatermark", playmatWell, "Sora", 15f,
                HoloTheme.InkSubtleOnDark, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(playerSeatWatermark.rectTransform, 20f, 670f, 180f, 24f);

            // Midline Phase Divider + Frosted Status Capsule
            var divLine = theme.CreateImage("MidlineDivider", playmatWell, null, HoloTheme.PlaymatDivider, false, false);
            HoloTheme.PlaceTopLeft(divLine.rectTransform, 24f, 353f, 968f, 1.5f);

            var midPill = theme.CreateImage("MidStatusPill", playmatWell, theme.PillOutline,
                new Color(0.96f, 0.99f, 1f, 0.93f), true, false);
            HoloTheme.PlaceTopLeft(midPill.rectTransform, 344f, 338f, 328f, 31f);

            midlineCheerIcon = theme.CreateImage("RevealedCheerIcon", midPill.transform, null, Color.white, false, false);
            midlineCheerIcon.preserveAspect = true;
            midlineCheerIcon.rectTransform.anchorMin = new Vector2(0f, 0.5f);
            midlineCheerIcon.rectTransform.anchorMax = new Vector2(0f, 0.5f);
            midlineCheerIcon.rectTransform.pivot = new Vector2(0f, 0.5f);
            midlineCheerIcon.rectTransform.anchoredPosition = new Vector2(10f, 0f);
            midlineCheerIcon.rectTransform.sizeDelta = new Vector2(20f, 25f);
            midlineCheerIcon.gameObject.SetActive(false);

            midlineStatusLabel = theme.CreateText("MidStatusText", midPill.transform, "Opening setup", 13.5f,
                HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(midlineStatusLabel.rectTransform, 12f, 0f, 12f, 0f);

            // Build Symmetrical Stage Slots (card size 92x128, Back pitch 138px so -90 deg Rested cards 128px wide never overlap!)
            const float cardW = 92f, cardH = 128f;
            CreateSideStageSlots(false, 266f, 114f, cardW, cardH);
            CreateSideStageSlots(true, 442f, 596f, cardW, cardH);

            // Build Side Resource Piles + 6 Crystal Life Pips
            RegisterPile("opponent/Deck", "Deck", false, 64f, 84f, false);
            RegisterPile("opponent/Power", "Power", false, 64f, 182f, false);
            RegisterPile("opponent/Archive", "Archive", false, 64f, 280f, false);
            RegisterPile("opponent/Cheer", "Cheer", false, 952f, 102f, false);
            RegisterPile("opponent/Life", "Life", false, 944f, 224f, true);

            RegisterPile("own/Life", "Life", true, 72f, 476f, true);
            RegisterPile("own/Cheer", "Cheer", true, 64f, 600f, false);
            RegisterPile("own/Archive", "Archive", true, 952f, 424f, false);
            RegisterPile("own/Power", "Power", true, 952f, 522f, false);
            RegisterPile("own/Deck", "Deck", true, 952f, 620f, false);
        }

        void CreateSideStageSlots(bool own, float frontY, float backY, float w, float h)
        {
            string prefix = own ? "own/" : "opponent/";
            RegisterStageSlot(prefix + "Center", "Center", 508f, frontY, w, h, false);
            RegisterStageSlot(prefix + "Collab", "Collab", own ? 334f : 682f, frontY, w, h, false);
            RegisterStageSlot(prefix + "Oshi", "Oshi", own ? 682f : 334f, frontY, w, h, true);

            for (int col = 0; col < 5; col++)
            {
                string zone = "Back" + (col + 1);
                RegisterStageSlot(prefix + zone, zone, 232f + col * 138f, backY, w, h, false);
            }
        }

        void RegisterStageSlot(string key, string displayZone, float cx, float cy, float w, float h, bool isOshi)
        {
            var view = HoloStageSlotView.Create(theme, playmatWell, key, displayZone, cx, cy, w, h, isOshi);
            view.onHoverSlot = OnHoverStageSlot;
            view.onClickSlot = ClickStageCard;
            stageViews[key] = view;
            anchorTransforms[key] = view.root;
        }

        void RegisterPile(string key, string title, bool own, float cx, float cy, bool withLifePips)
        {
            var view = HoloPileView.Create(theme, playmatWell, key, title, own, cx, cy, withLifePips);
            view.onHoverCard = id => { hoveredCardId = id; hoveredSlot = null; };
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
                hoveredCardId = side.oshi ?? "";
                hoveredSlot = null;
                return;
            }
            string zone = key.Substring(key.IndexOf('/') + 1);
            Slot slot = side.slots != null ? side.slots.FirstOrDefault(s => s.zone == zone) : null;
            if (slot != null && !(slot.hidden && string.IsNullOrEmpty(slot.number)) && !string.IsNullOrEmpty(slot.number))
            {
                hoveredCardId = slot.number;
                hoveredSlot = slot;
            }
        }

        void BuildHandTray()
        {
            handTrayPanel = theme.CreateFrostedPanel("BottomHandTray", tableFrame, HoloTheme.GlassPanelTint);
            HoloTheme.PlaceTopLeft(handTrayPanel, 292f, 774f, 1016f, 114f);

            handTrayTitle = theme.CreateText("TrayTitle", handTrayPanel, "Your Hand · 0", 14f,
                HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.TopLeft, false);
            HoloTheme.PlaceTopLeft(handTrayTitle.rectTransform, 16f, 10f, 220f, 24f);

            showHandButton = HoloButton.Create(theme, "ShowHandBtn", handTrayPanel, "Show hand", HoloButtonKind.PrimarySky, 12.5f);
            HoloTheme.PlaceTopLeft(showHandButton.GetComponent<RectTransform>(), 896f, 8f, 106f, 26f);
            showHandButton.onClick = () =>
            {
                archive = "";
                uiDirty = true;
            };
            showHandButton.gameObject.SetActive(false);

            var viewport = HoloTheme.CreateRect("HandViewport", handTrayPanel);
            HoloTheme.PlaceTopLeft(viewport, 160f, 2f, 730f, 110f);
            viewport.gameObject.AddComponent<RectMask2D>();
            var vpImg = viewport.gameObject.AddComponent<Image>();
            vpImg.color = Color.clear;

            handContentRoot = HoloTheme.CreateRect("HandContent", viewport);
            handContentRoot.anchorMin = new Vector2(0f, 0.5f);
            handContentRoot.anchorMax = new Vector2(0f, 0.5f);
            handContentRoot.pivot = new Vector2(0f, 0.5f);
            handContentRoot.sizeDelta = new Vector2(730f, 108f);

            handScrollRect = viewport.gameObject.AddComponent<ScrollRect>();
            handScrollRect.viewport = viewport;
            handScrollRect.content = handContentRoot;
            handScrollRect.horizontal = true;
            handScrollRect.vertical = false;
            handScrollRect.scrollSensitivity = 25f;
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
            dialog.sizeDelta = new Vector2(500f, 610f);

            rematchHeaderLabel = theme.CreateText("Title", dialog, "Rematch Options", 20f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(rematchHeaderLabel.rectTransform, 22f, 16f, 340f, 30f);

            var closeBtn = HoloButton.Create(theme, "CloseBtn", dialog, "Keep playing", HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(closeBtn.GetComponent<RectTransform>(), 366f, 16f, 114f, 30f);
            closeBtn.onClick = () => { confirmReset = false; uiDirty = true; };

            rematchSeed42Btn = HoloButton.Create(theme, "Seed42", dialog, "Demo · Seed 42", HoloButtonKind.Neutral, 14f);
            HoloTheme.PlaceTopLeft(rematchSeed42Btn.GetComponent<RectTransform>(), 22f, 58f, 220f, 38f);
            rematchSeed42Btn.onClick = () => Connect(42);

            rematchFreshSeedBtn = HoloButton.Create(theme, "FreshSeed", dialog, "Fresh shuffle", HoloButtonKind.PrimarySky, 14f);
            HoloTheme.PlaceTopLeft(rematchFreshSeedBtn.GetComponent<RectTransform>(), 254f, 58f, 226f, 38f);
            rematchFreshSeedBtn.onClick = () => Connect(Guid.NewGuid().GetHashCode() & int.MaxValue);

            rematchSwitchSeatBtn = HoloButton.Create(theme, "SwitchSeat", dialog, "Switch deck", HoloButtonKind.Neutral, 14f);
            HoloTheme.PlaceTopLeft(rematchSwitchSeatBtn.GetComponent<RectTransform>(), 22f, 104f, 458f, 38f);
            rematchSwitchSeatBtn.onClick = () =>
            {
                humanSeat = humanSeat == "A" ? "B" : "A";
                Connect(seed);
            };

            var botTitle = theme.CreateText("BotHeader", dialog, "Choose AI Opponent Policy", 13.5f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(botTitle.rectTransform, 22f, 152f, 320f, 22f);

            var viewport = HoloTheme.CreateRect("BotViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 22f, 180f, 458f, 410f);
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
                searchModalBackdrop.SetActive(false);
                return;
            }

            if (state == null)
            {
                statusBannerModal.SetActive(true);
                statusBannerText.text = "Opening your match…";
                reconnectButton.gameObject.SetActive(false);
                rematchModalBackdrop.SetActive(false);
                searchModalBackdrop.SetActive(false);
                return;
            }

            statusBannerModal.SetActive(false);
            RefreshStageAndPiles();
            RefreshHandTray();
            RefreshInspectorIfChanged(true);
            RefreshMatchLog();
            RefreshRightDrawer();
            RefreshSearchModal();
            RefreshRematchModal();
        }

        void RefreshHeader()
        {
            headerSeedLabel.text = "Seed " + seed;
            headerRematchBtn.SetText(confirmReset ? "Keep playing" : "Rematch");
            headerRematchBtn.SetKind(confirmReset ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral);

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
            UpdateRightPhaseSegments(activePhaseIndex);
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

            // Midline phase / action status capsule
            CardInfo cheerInfo;
            if (!busy && !string.IsNullOrEmpty(state.revealedCheer) && catalog.TryGetValue(state.revealedCheer, out cheerInfo))
            {
                midlineCheerIcon.gameObject.SetActive(true);
                midlineCheerIcon.sprite = ColourIconSprite(cheerInfo.colors != null && cheerInfo.colors.Length > 0 ? cheerInfo.colors[0] : "none");
                midlineStatusLabel.rectTransform.offsetMin = new Vector2(34f, 0f);
                midlineStatusLabel.text = cheerInfo.display_name_en + " · Click a recipient";
            }
            else
            {
                midlineCheerIcon.gameObject.SetActive(false);
                midlineStatusLabel.rectTransform.offsetMin = new Vector2(12f, 0f);
                string phase = state.gameOver ? state.result :
                    (state.turn == 0 ? "Opening setup" : state.active + "  /  " + state.phase);
                midlineStatusLabel.text = pickedArt > 0 ? ("Art " + pickedArt + " · Click a glowing target") :
                    (pendingBoard != null ? EventDescription() :
                    (state.botPending ? (state.botName + " is playing…") : phase));
            }

            BindSideStage(state.bot, false);
            BindSideStage(state.human, true);
            BindSidePiles(state.bot, false);
            BindSidePiles(state.human, true);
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
                bool canClick = availableCards.Contains(key) && !busy && !confirmReset && !PickerOpen;
                bool dropHere = !string.IsNullOrEmpty(dragHandKey) && HasDrop(key);

                view.Bind(theme, occupied, face, slot != null && slot.rested,
                    remHp, maxHp, cheers, ColourIconSprite, CardSprite, FocusFor(key), canClick, dropHere);
            }

            // Oshi slot
            string oshiKey = prefix + "Oshi";
            HoloStageSlotView oshiView;
            if (stageViews.TryGetValue(oshiKey, out oshiView))
            {
                bool hasOshi = !string.IsNullOrEmpty(side.oshi);
                bool canClickOshi = availableCards.Contains(oshiKey) && !busy && !confirmReset && !PickerOpen;
                oshiView.Bind(theme, hasOshi, CardSprite(side.oshi), false, 0, 0, null,
                    ColourIconSprite, CardSprite, FocusFor(oshiKey), canClickOshi, false);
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
                FocusFor(prefix + "Archive"), !confirmReset && !PickerOpen);
        }

        void RefreshHandTray()
        {
            bool inspecting = !PickerOpen && state.inspected != null && state.inspected.Length > 0;
            bool archived = !inspecting && archive.Length > 0;
            string[] cards = inspecting ? state.inspected :
                (archived ? (archive == state.humanName ? state.human.archive : state.bot.archive) : state.human.hand);
            if (cards == null) cards = new string[0];

            string title = inspecting ? "Private inspection" :
                (archived ? (archive + " archive") : "Your Hand");
            handTrayTitle.text = title + " · " + cards.Length;
            showHandButton.gameObject.SetActive(archived && !PickerOpen);

            while (handCardViews.Count < cards.Length)
            {
                var cardView = HoloHandCardView.Create(theme, handContentRoot, 72f, 101f);
                cardView.onHoverCard = id => { hoveredCardId = id; hoveredSlot = null; };
                cardView.onClickHandCard = key =>
                {
                    if (!busy && !confirmReset && !PickerOpen && availableCards.Contains(key))
                        ToggleCard(key);
                };
                cardView.onBeginDragCard = BeginHandDrag;
                cardView.onDragCard = UpdateHandDrag;
                cardView.onEndDragCard = EndHandDrag;
                handCardViews.Add(cardView);
            }

            const float cardW = 72f, pitch = 78f;
            float viewportW = 730f;
            float spread = cards.Length == 0 ? 0f : (cards.Length - 1) * pitch + cardW;
            bool scroll = spread + 20f > viewportW;
            float contentW = scroll ? (spread + 24f) : viewportW;
            handContentRoot.sizeDelta = new Vector2(contentW, 108f);
            float startX = scroll ? 12f + cardW * 0.5f : (viewportW - spread) * 0.5f + cardW * 0.5f;

            for (int i = 0; i < handCardViews.Count; i++)
            {
                bool show = i < cards.Length;
                handCardViews[i].gameObject.SetActive(show);
                if (!show) continue;

                string key = (inspecting ? "inspected/" : "hand/") + i;
                var rt = handCardViews[i].slotRoot;
                rt.anchorMin = new Vector2(0f, 0.5f);
                rt.anchorMax = new Vector2(0f, 0.5f);
                rt.pivot = new Vector2(0.5f, 0.5f);

                float dist = cards.Length < 2 ? 0f : (2f * i / (cards.Length - 1) - 1f);
                float tilt = scroll ? 0f : (-dist * 3.2f);
                float arcY = scroll ? -3f : (-3f - dist * dist * 3.5f);
                rt.anchoredPosition = new Vector2(startX + i * pitch, arcY);

                CardFocusState focus = archived ? CardFocusState.None : FocusFor(key);
                bool canSelect = !archived && !busy && !confirmReset && !PickerOpen && availableCards.Contains(key);
                bool canDrag = !archived && !inspecting && !busy && !confirmReset && !PickerOpen &&
                               state.drops != null && state.drops.Any(d => d.hand == key);

                handCardViews[i].Bind(key, cards[i], CardSprite(cards[i]), focus, canSelect, canDrag, tilt);
                anchorTransforms[key] = rt;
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

            inspectorSummary.text = info.summary_en ?? "";

            // Rebuild compact Art cost cards
            foreach (var go in inspectorArtCards) Destroy(go);
            inspectorArtCards.Clear();

            var arts = info.arts ?? new ArtInfo[0];
            for (int i = 0; i < arts.Length; i++)
            {
                var art = arts[i];
                var cardBg = theme.CreateImage("ArtInfo_" + i, inspectorArtsRoot, theme.RoundedBox,
                    new Color(1f, 1f, 1f, 0.72f), true, false);
                cardBg.rectTransform.sizeDelta = new Vector2(0f, 35f);

                var titleTxt = theme.CreateText("ArtTitle", cardBg.transform,
                    "Art " + (i + 1) + " · " + art.printed_damage + " dmg", 12.5f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                HoloTheme.PlaceTopLeft(titleTxt.rectTransform, 8f, 1f, 140f, 18f);

                var costs = art.cost ?? new CostInfo[0];
                int totalIcons = costs.Sum(c => c.amount);
                string costText = totalIcons == 0
                    ? "No Cheer required"
                    : string.Join(" + ", costs.Select(c => c.amount + " " + (c.color == "colorless" ? "any colour" : Title(c.color))).ToArray());

                var costLbl = theme.CreateText("CostText", cardBg.transform, costText, 11f, HoloTheme.InkSecondary,
                    FontStyles.Normal, TextAlignmentOptions.MidlineLeft, false);
                HoloTheme.PlaceTopLeft(costLbl.rectTransform, 8f, 18f, 175f, 15f);

                if (totalIcons == 0)
                {
                    var freeIcon = theme.CreateImage("Free", cardBg.transform, TableSprite("costfree"), Color.white, false, false);
                    freeIcon.preserveAspect = true;
                    HoloTheme.PlaceTopLeft(freeIcon.rectTransform, 210f, 4f, 18f, 22f);
                }
                else
                {
                    float iconX = 228f - Mathf.Min(4, totalIcons) * 18f;
                    int drawn = 0;
                    foreach (var cost in costs)
                    {
                        Sprite sp = ColourIconSprite(cost.color);
                        for (int n = 0; n < cost.amount && drawn < 4; n++, drawn++)
                        {
                            var ic = theme.CreateImage("CostIcon_" + drawn, cardBg.transform, sp, Color.white, false, false);
                            ic.preserveAspect = true;
                            HoloTheme.PlaceTopLeft(ic.rectTransform, iconX, 4f, 16f, 20f);
                            iconX += 18f;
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

            rematchHeaderLabel.text = "New match as " + state.humanName + "?";
            rematchSwitchSeatBtn.SetText("Switch to " + state.botName + "  ·  Replay seed " + seed);

            for (int i = 0; i < BotOptions.Length && i < rematchBotButtons.Count; i++)
            {
                bool current = BotOptions[i].Key == botPolicy;
                rematchBotButtons[i].SetText((current ? "✓ Active: " : "Play vs ") + BotOptions[i].Value);
                rematchBotButtons[i].SetKind(current ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral);
            }
        }
    }
}
