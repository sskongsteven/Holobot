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
            new KeyValuePair<string, string>("ppo_v2", "HolobotNet-v2 Transformer (Strongest)"),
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
        RectTransform headerTurnCapsule;
        TextMeshProUGUI headerTurnLabel;
        Image headerCheerIconA;
        TextMeshProUGUI headerCheerTxtA;
        Image headerCheerIconB;
        TextMeshProUGUI headerCheerTxtB;
        TextMeshProUGUI headerSeedLabel;
        HoloButton headerLangBtn;
        HoloButton headerSpeedBtn;
        HoloButton headerDecksBtn;
        HoloButton headerRematchBtn;
        int botSpeedMode = 0; // 0 = 1x, 1 = 2x, 2 = Skip bot anims

        // Floating Auto-Hide Hover Card Preview Popover + Collapsible Bottom-Left Live Log Drawer (Layout 05!)
        string hoveredCardId = "";
        string hoveredSlotKey = "";
        Slot hoveredSlot;
        bool cardHoverActive;
        float lastCardHoverTime;
        Vector2 lastCanvasSize;
        bool inspectorPinned;
        bool logDrawerOpen;
        RectTransform inspectorPanelRoot;
        CanvasGroup inspectorCanvasGroup;
        TextMeshProUGUI inspectorTagLabel;
        HoloButton inspectorPinBtn;
        TextMeshProUGUI inspectorFxHeaderLabel;
        TextMeshProUGUI inspectorArtsHeaderLabel;
        RectTransform logDrawerPanel;
        TextMeshProUGUI logHeaderLabel;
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
        RectTransform inspectorEffectsBox;
        RectTransform inspectorSummaryViewport;
        ScrollRect inspectorSummaryScroll;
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
        TextMeshProUGUI archiveSummaryLabel;
        HoloButton archiveCloseBtn;
        RectTransform archiveGridContent;
        string renderedArchiveKey = "";

        // Status / Fault Overlay
        GameObject statusBannerModal;
        TextMeshProUGUI statusBannerText;
        HoloButton reconnectButton;

        // Rematch Modal
        GameObject rematchModalBackdrop;
        TextMeshProUGUI rematchHeaderLabel;
        HoloButton rematchCloseBtn;
        HoloButton rematchHumanDeckBtn;
        HoloButton rematchBotDeckBtn;
        HoloButton rematchSwitchSeatBtn;
        HoloButton rematchViewDecksBtn;
        HoloButton rematchSeed42Btn;
        HoloButton rematchFreshSeedBtn;
        TextMeshProUGUI rematchLangHeaderLabel;
        readonly List<HoloButton> rematchLangButtons = new List<HoloButton>();
        TextMeshProUGUI rematchBotHeaderLabel;
        RectTransform rematchBotListRoot;
        readonly List<HoloButton> rematchBotButtons = new List<HoloButton>();

        // Deck Lists Viewer Modal
        GameObject deckModalBackdrop;
        TextMeshProUGUI deckModalTitleLabel;
        TextMeshProUGUI deckModalHintLabel;
        HoloButton deckModalCloseBtn;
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
        string humanDeckSlug = "fuwamoco";
        string botDeckSlug = "irys";
        string activeViewedDeckSlug = "";
        string renderedDeckModalKey = "";
        string botPolicy = "ppo_v2";
        bool uiDirty = true;
        bool pendingLangSync;

        string CardsFolder { get { return Path.Combine(Application.streamingAssetsPath, "Cards"); } }

        void Awake()
        {
            // Unlock smooth high-FPS rendering (disable forced 30/60 Editor VSync throttle)
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = 144;

            uiCamera = GetComponent<Camera>();
            if (uiCamera == null) uiCamera = gameObject.AddComponent<Camera>();
            uiCamera.clearFlags = CameraClearFlags.SolidColor;
            uiCamera.backgroundColor = HoloTheme.Hex("#9AD6FA");
            uiCamera.orthographic = true;
            uiCamera.orthographicSize = 5f;
            uiCamera.nearClipPlane = 0.3f;
            uiCamera.farClipPlane = 100f;

            EnsureEventSystem();
            HoloLoc.Load();
            theme = new HoloTheme();
            BuildUserInterface();
            ApplyLanguageToStaticLabels();
        }

        public void SetLanguage(HoloLanguage lang)
        {
            HoloLoc.SetLanguage(lang);
            if (theme != null) theme.ApplyLanguageFontOrder(lang);
            ApplyLanguageToStaticLabels();

            // Invalidate cached views so every panel/modal re-renders in the newly selected language immediately
            lastShownInspectorKey = "";
            renderedArchiveKey = "";
            renderedDeckModalKey = "";
            renderedCardDetailKey = "";
            renderedLogVersion = -1;
            renderedLogLength = -1;
            if (ContextMenuOpen) CloseContextMenu();
            uiDirty = true;

            if (rootCanvas != null)
            {
                var allTmp = rootCanvas.GetComponentsInChildren<TextMeshProUGUI>(true);
                for (int i = 0; i < allTmp.Length; i++)
                {
                    if (allTmp[i] != null) allTmp[i].ForceMeshUpdate(true, true);
                }
            }

            // Sync Python simulator bridge live so match logs, forced-effect banners, prompts, and deck names switch immediately!
            if (pipe != null && state != null)
            {
                if (!busy && pendingBoard == null)
                {
                    pendingLangSync = false;
                    Send("{\"cmd\":\"set_lang\",\"lang\":\"" + HoloLoc.Code + "\"}");
                }
                else
                {
                    pendingLangSync = true;
                }
            }
        }

        void ApplyLanguageToStaticLabels()
        {
            if (headerLangBtn != null) headerLangBtn.SetText(HoloLoc.HeaderButtonLabel());
            if (headerDecksBtn != null) headerDecksBtn.SetText(HoloLoc.T("header.decks"));
            for (int i = 0; i < phaseStepLabels.Length; i++)
            {
                if (phaseStepLabels[i] != null) phaseStepLabels[i].text = HoloLoc.PhaseLabel(i);
            }

            if (inspectorTagLabel != null) inspectorTagLabel.text = HoloLoc.T("inspector.preview");
            if (inspectorPinBtn != null) inspectorPinBtn.SetText(HoloLoc.T(inspectorPinned ? "inspector.pinned" : "inspector.pin"));
            if (inspectorFxHeaderLabel != null) inspectorFxHeaderLabel.text = HoloLoc.T("inspector.skills_effects");
            if (inspectorArtsHeaderLabel != null) inspectorArtsHeaderLabel.text = HoloLoc.T("inspector.arts");
            if (logHeaderLabel != null) logHeaderLabel.text = HoloLoc.T("log.title");

            if (archiveCloseBtn != null) archiveCloseBtn.SetText(HoloLoc.T("header.close"));
            if (reconnectButton != null) reconnectButton.SetText(HoloLoc.T("status.reconnect"));

            if (rematchCloseBtn != null) rematchCloseBtn.SetText(HoloLoc.T("rematch.keep_playing"));
            if (rematchSeed42Btn != null) rematchSeed42Btn.SetText(HoloLoc.T("rematch.seed42"));
            if (rematchFreshSeedBtn != null) rematchFreshSeedBtn.SetText(HoloLoc.T("rematch.fresh_shuffle"));
            if (rematchViewDecksBtn != null) rematchViewDecksBtn.SetText(HoloLoc.T("rematch.view_decks"));
            if (rematchLangHeaderLabel != null) rematchLangHeaderLabel.text = HoloLoc.T("rematch.lang_header");
            if (rematchBotHeaderLabel != null) rematchBotHeaderLabel.text = HoloLoc.T("rematch.bot_header");
            for (int i = 0; i < rematchLangButtons.Count; i++)
            {
                HoloLanguage l = (HoloLanguage)i;
                bool active = HoloLoc.Current == l;
                rematchLangButtons[i].SetKind(active ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral);
                rematchLangButtons[i].SetText((active ? "✓ " : "") + HoloLoc.LanguageDisplayName(l));
            }

            if (deckModalTitleLabel != null) deckModalTitleLabel.text = HoloLoc.T("decks.title");
            if (deckModalHintLabel != null) deckModalHintLabel.text = HoloLoc.T("decks.hint");
            if (deckModalCloseBtn != null) deckModalCloseBtn.SetText(HoloLoc.T("detail.close_esc"));

            if (cardDetailCloseBtn != null) cardDetailCloseBtn.SetText(HoloLoc.T("detail.close_esc"));
            if (cardDetailRestedText != null) cardDetailRestedText.text = HoloLoc.T("badge.rested");

            if (searchHintLabel != null) searchHintLabel.text = HoloLoc.T("search.hint");
            if (cheerTransferDestHeader != null) cheerTransferDestHeader.text = HoloLoc.T("transfer.dest_header");
            if (cheerTransferSrcHeader != null) cheerTransferSrcHeader.text = HoloLoc.T("transfer.src_header");
            if (cheerTransferMoveAllBtn != null) cheerTransferMoveAllBtn.SetText(HoloLoc.T("transfer.move_all"));
            if (cheerTransferResetBtn != null) cheerTransferResetBtn.SetText(HoloLoc.T("transfer.reset"));
            if (cheerTransferSkipBtn != null) cheerTransferSkipBtn.SetText(HoloLoc.T("transfer.skip"));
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

        static string FormatBloomLevel(string value)
        {
            if (string.IsNullOrEmpty(value)) return "";
            string low = value.Trim().ToLowerInvariant();
            if (low == "1st") return "1st";
            if (low == "2nd") return "2nd";
            if (low == "debut") return "Debut";
            if (low == "spot") return "Spot";
            return Title(value);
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
            CloseCardDetailModal();
            CancelTargetMode();
            DisarmEndPhase();
            StopHandDrag();
            ClosePipe();
            state = null;
            hoveredCardId = "";
            hoveredSlotKey = "";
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
                Send("{\"cmd\":\"start\",\"paced\":true,\"human\":\"" + humanSeat +
                     "\",\"humanDeck\":\"" + humanDeckSlug + "\",\"botDeck\":\"" + botDeckSlug +
                     "\",\"policy\":\"" + botPolicy + "\",\"seed\":" + seed +
                     ",\"lang\":\"" + HoloLoc.Code + "\"}");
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
            CloseCardDetailModal();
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
                else if (CardDetailOpen)
                {
                    CloseCardDetailModal();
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
                            throw new InvalidDataException(next.error ?? HoloLoc.T("status.incomplete"));
                        ReceiveBoard(next);
                    }
                    catch (Exception e)
                    {
                        Fail(e.Message);
                    }
                }
                else if (!busy && pendingLangSync && state != null)
                {
                    pendingLangSync = false;
                    Send("{\"cmd\":\"set_lang\",\"lang\":\"" + HoloLoc.Code + "\"}");
                }
                else if (!busy && state != null && state.botPending && !confirmReset && !deckModalOpen && !CardDetailOpen && Time.realtimeSinceStartup >= nextBotTime)
                {
                    Send("{\"cmd\":\"tick\",\"version\":" + state.version + "}");
                }
                else if (busy && Time.realtimeSinceStartup - started > 30f)
                {
                    Fail(HoloLoc.T("status.timeout"));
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
            if ((size - lastCanvasSize).sqrMagnitude < 0.25f) return;
            lastCanvasSize = size;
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
            BuildCardDetailModal();
            BuildStatusBanner();
        }

        void UpdateFloatingHoverInspector()
        {
            if (inspectorCanvasGroup == null || inspectorPanelRoot == null) return;
            bool shouldShow = state != null && !confirmReset && !CardDetailOpen &&
                (inspectorPinned || cardHoverActive || (Time.realtimeSinceStartup - lastCardHoverTime) < 0.45f);
            float targetAlpha = shouldShow ? 1f : 0f;
            float targetX = shouldShow ? 10f : 0f;

            // Slide Match Log drawer right beside the Hover Preview so they never overlap!
            if (logDrawerPanel != null && logDrawerOpen)
            {
                float logTargetX = shouldShow ? 266f : 16f;
                Vector2 lp = logDrawerPanel.anchoredPosition;
                if (Mathf.Abs(lp.x - logTargetX) > 0.25f)
                {
                    lp.x = Mathf.Lerp(lp.x, logTargetX, Mathf.Clamp01(Time.unscaledDeltaTime * 16f));
                    logDrawerPanel.anchoredPosition = lp;
                }
                else if (lp.x != logTargetX)
                {
                    lp.x = logTargetX;
                    logDrawerPanel.anchoredPosition = lp;
                }
            }

            bool alphaDone = Mathf.Abs(inspectorCanvasGroup.alpha - targetAlpha) < 0.004f;
            bool posDone = Mathf.Abs(inspectorPanelRoot.anchoredPosition.x - targetX) < 0.15f;
            if (alphaDone && posDone)
            {
                if (inspectorCanvasGroup.alpha != targetAlpha) inspectorCanvasGroup.alpha = targetAlpha;
                bool doneInteractive = targetAlpha > 0.25f;
                if (inspectorCanvasGroup.blocksRaycasts != doneInteractive)
                {
                    inspectorCanvasGroup.blocksRaycasts = doneInteractive;
                    inspectorCanvasGroup.interactable = doneInteractive;
                }
                return;
            }

            float dt = Mathf.Clamp01(Time.unscaledDeltaTime * 14f);
            inspectorCanvasGroup.alpha = Mathf.Lerp(inspectorCanvasGroup.alpha, targetAlpha, dt);
            bool interactive = inspectorCanvasGroup.alpha > 0.25f;
            inspectorCanvasGroup.blocksRaycasts = interactive;
            inspectorCanvasGroup.interactable = interactive;

            Vector2 pos = inspectorPanelRoot.anchoredPosition;
            pos.x = Mathf.Lerp(pos.x, targetX, dt);
            inspectorPanelRoot.anchoredPosition = pos;
        }

        void MarkCardHoverEnter(string cardId, Slot slot = null, string slotKey = null)
        {
            if (string.IsNullOrEmpty(cardId)) return;
            hoveredCardId = cardId;
            hoveredSlot = slot;
            hoveredSlotKey = slotKey ?? "";
            cardHoverActive = true;
            lastCardHoverTime = Time.realtimeSinceStartup;
        }

        void ClearStaleCardHover()
        {
            cardHoverActive = false;
            lastCardHoverTime = -10f;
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

            // Live Language Switcher Pill docked cleanly between Brand Pill (ends 182) and Phase Stepper (starts 340)
            headerLangBtn = HoloButton.Create(theme, "LanguageButton", tableFrame, HoloLoc.HeaderButtonLabel(), HoloButtonKind.Neutral, 12f);
            HoloTheme.PlaceTopLeft(headerLangBtn.GetComponent<RectTransform>(), 190f, 14f, 114f, 36f);
            headerLangBtn.label.enableAutoSizing = true;
            headerLangBtn.label.fontSizeMin = 9.5f;
            headerLangBtn.label.fontSizeMax = 12f;
            headerLangBtn.onClick = () =>
            {
                SetLanguage(HoloLoc.CycleNext());
            };

            // Centered Floating 6-Step Phase Stepper Capsule (x=340..880 -> clear 40px gap even before dual-color Turn Capsule!)
            var stepperBg = theme.CreateFrostedPanel("FloatingPhaseStepper", tableFrame, HoloTheme.GlassHeaderTint);
            HoloTheme.PlaceTopLeft(stepperBg, 340f, 12f, 540f, 40f);

            var stepperRow = HoloTheme.CreateRect("StepperRow", stepperBg);
            HoloTheme.Stretch(stepperRow, 10f, 4f, 10f, 4f);
            var hlg = stepperRow.gameObject.AddComponent<HorizontalLayoutGroup>();
            hlg.childAlignment = TextAnchor.MiddleCenter;
            hlg.spacing = 4f;
            hlg.childControlWidth = false;
            hlg.childControlHeight = false;
            hlg.childForceExpandWidth = false;

            float[] pillWidths = { 60f, 58f, 64f, 58f, 102f, 52f };
            for (int i = 0; i < PhaseNames.Length; i++)
            {
                var pillImg = theme.CreateImage("Phase_" + PhaseNames[i], stepperRow, theme.ButtonCapsule, Color.clear, true, false);
                pillImg.rectTransform.sizeDelta = new Vector2(pillWidths[i], 28f);
                var lbl = theme.CreateText("Label", pillImg.transform, HoloLoc.PhaseLabel(i), 12.2f, HoloTheme.InkSecondary,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                lbl.enableAutoSizing = true;
                lbl.fontSizeMin = 9.2f;
                lbl.fontSizeMax = 12.2f;
                HoloTheme.Stretch(lbl.rectTransform, 4f, 0f, 4f, 0f);
                phaseStepPills[i] = pillImg;
                phaseStepLabels[i] = lbl;

                if (i < PhaseNames.Length - 1)
                {
                    var sep = theme.CreateText("Sep_" + i, stepperRow, "›", 13f, HoloTheme.InkMuted,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    sep.rectTransform.sizeDelta = new Vector2(11f, 26f);
                }
            }

            // Top-Right Floating Turn & Deck-Cheer Capsule (adapts width cleanly for mono-color vs dual-color decks!)
            headerTurnCapsule = theme.CreateFrostedPanel("FloatingTurnCapsule", tableFrame, HoloTheme.GlassHeaderTint);
            HoloTheme.PlaceTopLeft(headerTurnCapsule, 976f, 12f, 308f, 40f);

            var turnBadge = theme.CreateImage("TurnBadge", headerTurnCapsule, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(turnBadge.rectTransform, 6f, 5f, 184f, 30f);
            headerTurnLabel = theme.CreateText("TurnText", turnBadge.transform, HoloLoc.T("header.opening_table"), 12.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            headerTurnLabel.enableAutoSizing = true;
            headerTurnLabel.fontSizeMin = 10.5f;
            headerTurnLabel.fontSizeMax = 12.5f;
            HoloTheme.Stretch(headerTurnLabel.rectTransform, 8f, 0f, 8f, 0f);

            headerCheerIconA = theme.CreateImage("CheerIconA", headerTurnCapsule, null, Color.white, false, false);
            headerCheerIconA.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerIconA.rectTransform, 198f, 8f, 18f, 24f);

            headerCheerTxtA = theme.CreateText("CheerTxtA", headerTurnCapsule, HoloLoc.ColorName("white"), 11.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(headerCheerTxtA.rectTransform, 220f, 5f, 54f, 30f);

            headerCheerIconB = theme.CreateImage("CheerIconB", headerTurnCapsule, null, Color.white, false, false);
            headerCheerIconB.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerIconB.rectTransform, 276f, 8f, 18f, 24f);

            headerCheerTxtB = theme.CreateText("CheerTxtB", headerTurnCapsule, HoloLoc.ColorName("green"), 11.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(headerCheerTxtB.rectTransform, 298f, 5f, 54f, 30f);

            headerSeedLabel = null;

            headerSpeedBtn = HoloButton.Create(theme, "SpeedButton", tableFrame, HoloLoc.T("header.speed_1x"), HoloButtonKind.Neutral, 12.2f);
            HoloTheme.PlaceTopLeft(headerSpeedBtn.GetComponent<RectTransform>(), 1284f, 14f, 96f, 36f);
            headerSpeedBtn.label.enableAutoSizing = true;
            headerSpeedBtn.label.fontSizeMin = 9.5f;
            headerSpeedBtn.label.fontSizeMax = 12.2f;
            headerSpeedBtn.onClick = () =>
            {
                botSpeedMode = (botSpeedMode + 1) % 3;
                uiDirty = true;
            };

            headerDecksBtn = HoloButton.Create(theme, "DecksButton", tableFrame, HoloLoc.T("header.decks"), HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(headerDecksBtn.GetComponent<RectTransform>(), 1388f, 14f, 84f, 36f);
            headerDecksBtn.label.enableAutoSizing = true;
            headerDecksBtn.label.fontSizeMin = 10f;
            headerDecksBtn.label.fontSizeMax = 13f;
            headerDecksBtn.onClick = () =>
            {
                StopHandDrag();
                CloseContextMenu();
                deckModalOpen = !deckModalOpen;
                if (deckModalOpen) confirmReset = false;
                uiDirty = true;
            };

            headerRematchBtn = HoloButton.Create(theme, "RematchButton", tableFrame, HoloLoc.T("header.rematch"), HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(headerRematchBtn.GetComponent<RectTransform>(), 1480f, 14f, 104f, 36f);
            headerRematchBtn.label.enableAutoSizing = true;
            headerRematchBtn.label.fontSizeMin = 10f;
            headerRematchBtn.label.fontSizeMax = 13f;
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
            // Spacious, ultra-readable Card Preview Popover (248 x 668 -> leaves y=736..888 clear for Log Pill!)
            inspectorPanelRoot = theme.CreateFrostedPanel("FloatingHoverPreview", tableFrame, HoloTheme.GlassModalTint, true, true);
            HoloTheme.PlaceTopLeft(inspectorPanelRoot, 10f, 60f, 248f, 668f);
            inspectorCanvasGroup = inspectorPanelRoot.gameObject.AddComponent<CanvasGroup>();
            inspectorCanvasGroup.alpha = 0f;
            inspectorCanvasGroup.blocksRaycasts = false;
            var popRelay = inspectorPanelRoot.gameObject.AddComponent<HoloPointerRelay>();
            popRelay.onEnter = () => { cardHoverActive = true; lastCardHoverTime = Time.realtimeSinceStartup; };
            popRelay.onExit = () => MarkCardHoverExit();

            var tagPill = theme.CreateImage("HoverTagPill", inspectorPanelRoot, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(tagPill.rectTransform, 12f, 9f, 92f, 22f);
            inspectorTagLabel = theme.CreateText("Tag", tagPill.transform, HoloLoc.T("inspector.preview"), 10f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(inspectorTagLabel.rectTransform, 4f, 0f, 4f, 0f);

            inspectorPinBtn = HoloButton.Create(theme, "PinPreviewBtn", inspectorPanelRoot, HoloLoc.T("inspector.pin"), HoloButtonKind.Subtle, 10.5f);
            HoloTheme.PlaceTopLeft(inspectorPinBtn.GetComponent<RectTransform>(), 176f, 8f, 60f, 24f);
            HoloTheme.Stretch(inspectorPinBtn.label.rectTransform, 4f, 0f, 4f, 0f);
            inspectorPinBtn.onClick = () =>
            {
                inspectorPinned = !inspectorPinned;
                inspectorPinBtn.SetKind(inspectorPinned ? HoloButtonKind.PrimarySky : HoloButtonKind.Subtle);
                inspectorPinBtn.SetText(HoloLoc.T(inspectorPinned ? "inspector.pinned" : "inspector.pin"));
            };

            for (int i = 0; i < 3; i++)
            {
                var colIcon = theme.CreateImage("ColorIcon_" + i, inspectorPanelRoot, null, Color.white, false, false);
                colIcon.preserveAspect = true;
                HoloTheme.PlaceTopLeft(colIcon.rectTransform, 152f - i * 19f, 8f, 18f, 23f);
                colIcon.gameObject.SetActive(false);
                inspectorColorIcons.Add(colIcon);
            }

            // Crisp Centered Card Art (122 x 170 -> gains +100px vertical room for large readable Skills & Arts!)
            var artFrame = theme.CreateImage("ArtShadow", inspectorPanelRoot, theme.PanelShadow,
                new Color(0.03f, 0.18f, 0.34f, 0.24f), true, false);
            HoloTheme.PlaceTopLeft(artFrame.rectTransform, 57f, 34f, 134f, 180f);

            inspectorCardFace = theme.CreateImage("CardImage", inspectorPanelRoot, null, Color.white, false, true);
            inspectorCardFace.preserveAspect = true;
            HoloTheme.PlaceTopLeft(inspectorCardFace.rectTransform, 63f, 38f, 122f, 170f);
            var previewClick = inspectorCardFace.gameObject.AddComponent<HoloPointerRelay>();
            previewClick.onClick = pev =>
            {
                if (pev == null || pev.button == PointerEventData.InputButton.Left)
                {
                    string cid;
                    Slot sl;
                    ResolveActiveInspectorTarget(out cid, out sl);
                    if (!string.IsNullOrEmpty(hoveredSlotKey) && sl != null)
                        OpenCardDetailModal(hoveredSlotKey);
                    else if (!string.IsNullOrEmpty(cid))
                        OpenCardDetailModal("", cid);
                }
            };

            // Bold auto-sized Card Name + single-line Meta
            inspectorTitle = theme.CreateText("CardName", inspectorPanelRoot, HoloLoc.T("inspector.card_preview"), 16f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            inspectorTitle.enableAutoSizing = true;
            inspectorTitle.fontSizeMin = 12.5f;
            inspectorTitle.fontSizeMax = 16f;
            HoloTheme.PlaceTopLeft(inspectorTitle.rectTransform, 12f, 214f, 224f, 22f);

            inspectorMeta = theme.CreateText("CardMeta", inspectorPanelRoot, "", 11.2f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            inspectorMeta.enableAutoSizing = true;
            inspectorMeta.fontSizeMin = 8.8f;
            inspectorMeta.fontSizeMax = 11.2f;
            HoloTheme.PlaceTopLeft(inspectorMeta.rectTransform, 12f, 237f, 224f, 18f);

            // Compact Attachment Chips (Cheer + Supports; dynamically collapsed when inspecting hand cards)
            var cheerPill = theme.CreateImage("AttachedCheerPill", inspectorPanelRoot, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(cheerPill.rectTransform, 12f, 258f, 224f, 21f);
            inspectorCheerRow = cheerPill.gameObject;
            inspectorCheerText = theme.CreateText("CheerTxt", cheerPill.transform, "", 10.8f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(inspectorCheerText.rectTransform, 6f, 0f, 6f, 0f);

            var supPill = theme.CreateImage("AttachedSupportPill", inspectorPanelRoot, theme.ButtonCapsule,
                new Color(0.96f, 0.88f, 0.72f, 0.56f), true, false);
            HoloTheme.PlaceTopLeft(supPill.rectTransform, 12f, 282f, 224f, 21f);
            inspectorSupportRow = supPill.gameObject;
            inspectorSupportText = theme.CreateText("SupTxt", supPill.transform, "", 10.4f, HoloTheme.Hex("#9A3412"),
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(inspectorSupportText.rectTransform, 6f, 0f, 6f, 0f);
            inspectorSupportRow.SetActive(false);

            // High-Contrast Crisp "SKILLS & EFFECTS" Box (bright 0.86 white-ice backdrop for effortless reading!)
            var fxBox = theme.CreateImage("EffectsBox", inspectorPanelRoot, theme.RoundedBox,
                new Color(1f, 1f, 1f, 0.86f), true, false);
            inspectorEffectsBox = fxBox.rectTransform;
            HoloTheme.PlaceTopLeft(inspectorEffectsBox, 12f, 306f, 224f, 214f);
            var fxRim = theme.CreateImage("Rim", fxBox.transform, theme.RoundedOutline,
                new Color(0.46f, 0.74f, 0.94f, 0.55f), true, false);
            HoloTheme.Stretch(fxRim.rectTransform);

            inspectorFxHeaderLabel = theme.CreateText("FxHead", fxBox.transform, HoloLoc.T("inspector.skills_effects"), 10f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(inspectorFxHeaderLabel.rectTransform, 10f, 5f, 180f, 17f);

            var summaryViewport = HoloTheme.CreateRect("SummaryViewport", fxBox.transform);
            inspectorSummaryViewport = summaryViewport;
            HoloTheme.PlaceTopLeft(summaryViewport, 8f, 24f, 208f, 184f);
            summaryViewport.gameObject.AddComponent<RectMask2D>();
            var sumVpImg = summaryViewport.gameObject.AddComponent<Image>();
            sumVpImg.color = Color.clear;
            sumVpImg.raycastTarget = true;
            var summaryScroll = summaryViewport.gameObject.AddComponent<ScrollRect>();
            summaryScroll.horizontal = false;
            summaryScroll.vertical = true;
            summaryScroll.scrollSensitivity = 42f;
            summaryScroll.movementType = ScrollRect.MovementType.Clamped;
            inspectorSummaryScroll = summaryScroll;

            var summaryContent = HoloTheme.CreateRect("Content", summaryViewport);
            summaryContent.anchorMin = new Vector2(0f, 1f);
            summaryContent.anchorMax = new Vector2(1f, 1f);
            summaryContent.pivot = new Vector2(0.5f, 1f);
            summaryContent.sizeDelta = new Vector2(0f, 184f);
            var csf = summaryContent.gameObject.AddComponent<ContentSizeFitter>();
            csf.verticalFit = ContentSizeFitter.FitMode.PreferredSize;

            inspectorSummary = theme.CreateText("SummaryText", summaryContent, "", 12.6f, HoloTheme.InkPrimary,
                FontStyles.Normal, TextAlignmentOptions.TopJustified, true);
            inspectorSummary.lineSpacing = 5f;
            inspectorSummary.paragraphSpacing = 8f;
            inspectorSummary.raycastTarget = false;
            var vlgSum = summaryContent.gameObject.AddComponent<VerticalLayoutGroup>();
            vlgSum.padding = new RectOffset(2, 4, 2, 10);
            vlgSum.childControlWidth = true;
            vlgSum.childControlHeight = true;
            vlgSum.childForceExpandWidth = true;
            vlgSum.childForceExpandHeight = false;

            summaryScroll.viewport = summaryViewport;
            summaryScroll.content = summaryContent;

            // Dedicated "ARTS" Section strictly inside the panel (y=526..656 -> 130px tall, fits 2 full Art cards with zero clipping!)
            inspectorArtsHeaderLabel = theme.CreateText("ArtsHead", inspectorPanelRoot, HoloLoc.T("inspector.arts"), 10f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(inspectorArtsHeaderLabel.rectTransform, 14f, 526f, 100f, 16f);

            inspectorArtsRoot = HoloTheme.CreateRect("ArtsStack", inspectorPanelRoot);
            HoloTheme.PlaceTopLeft(inspectorArtsRoot, 12f, 545f, 224f, 110f);
            var artsLayout = inspectorArtsRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            artsLayout.spacing = 8f;
            artsLayout.childControlWidth = true;
            artsLayout.childControlHeight = false;
            artsLayout.childForceExpandWidth = true;
            artsLayout.childForceExpandHeight = false;

            // 2) Compact Collapsible Bottom-Left Live Log Pill + Expandable Frosted Match Log Drawer
            logDrawerPanel = theme.CreateFrostedPanel("FloatingLogDrawer", tableFrame, HoloTheme.GlassModalTint, true, true);
            HoloTheme.PlaceTopLeft(logDrawerPanel, 16f, 548f, 234f, 290f);

            logHeaderLabel = theme.CreateText("LogTitle", logDrawerPanel, HoloLoc.T("log.title"), 15f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(logHeaderLabel.rectTransform, 14f, 10f, 126f, 24f);

            var livePill = theme.CreateImage("LivePill", logDrawerPanel, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(livePill.rectTransform, 152f, 12f, 68f, 20f);
            logCountBadge = theme.CreateText("Count", livePill.transform, HoloLoc.T("log.live"), 10.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(logCountBadge.rectTransform, 4f, 0f, 4f, 0f);

            var logViewport = HoloTheme.CreateRect("LogViewport", logDrawerPanel);
            HoloTheme.PlaceTopLeft(logViewport, 12f, 38f, 210f, 232f);
            var logMask = logViewport.gameObject.AddComponent<RectMask2D>();
            logMask.softness = new Vector2Int(0, 14);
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
            logScrollRect.scrollSensitivity = 42f;
            logScrollRect.movementType = ScrollRect.MovementType.Clamped;
            logDrawerPanel.gameObject.SetActive(false);

            // Compact Bottom-Left Live Log Toggle Pill
            logTogglePillBtn = HoloButton.Create(theme, "LiveLogTogglePill", tableFrame,
                HoloLoc.T("log.pill_opening").TrimEnd(' ', '▸'),
                HoloButtonKind.Neutral, 11.8f);
            HoloTheme.PlaceTopLeft(logTogglePillBtn.GetComponent<RectTransform>(), 16f, 846f, 234f, 36f);
            logTogglePillBtn.label.alignment = TextAlignmentOptions.MidlineLeft;
            logTogglePillBtn.label.textWrappingMode = TextWrappingModes.NoWrap;
            logTogglePillBtn.label.enableAutoSizing = true;
            logTogglePillBtn.label.fontSizeMin = 9.8f;
            logTogglePillBtn.label.fontSizeMax = 11.8f;
            logTogglePillBtn.label.overflowMode = TextOverflowModes.Ellipsis;
            logTogglePillBtn.label.margin = new Vector4(0f, 0f, 16f, 0f);
            var logChevron = theme.CreateText("Chevron", logTogglePillBtn.transform, "▸", 11.5f,
                HoloTheme.InkSecondary, FontStyles.Bold, TextAlignmentOptions.MidlineRight, false);
            logChevron.raycastTarget = false;
            HoloTheme.Stretch(logChevron.rectTransform, 0f, 0f, 12f, 0f);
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

            // Opponent fanned hand backs tucked cleanly along top edge of well (clean gap above Back3!)
            opponentHandFanRoot = HoloTheme.CreateRect("OpponentHandFan", playmatWell);
            HoloTheme.PlaceTopLeft(opponentHandFanRoot, 536f, -3f, 250f, 26f);
            anchorTransforms["opponent/Hand"] = opponentHandFanRoot;
            for (int i = 0; i < 10; i++)
            {
                var back = theme.CreateImage("OppCard_" + i, opponentHandFanRoot, null, Color.white, false, false);
                back.preserveAspect = true;
                back.rectTransform.anchorMin = new Vector2(0.5f, 0.5f);
                back.rectTransform.anchorMax = new Vector2(0.5f, 0.5f);
                back.rectTransform.sizeDelta = new Vector2(18f, 25f);
                opponentHandBacks.Add(back);
            }

            opponentHandLabel = theme.CreateText("OppHandLabel", playmatWell, HoloLoc.T("playmat.opp_hand_default"), 14.5f,
                HoloTheme.InkOnDark, FontStyles.Bold, TextAlignmentOptions.MidlineRight, false);
            HoloTheme.PlaceTopLeft(opponentHandLabel.rectTransform, 1020f, 6f, 276f, 24f);

            playerSeatWatermark = theme.CreateText("PlayerWatermark", playmatWell, HoloLoc.T("playmat.you"), 15f,
                HoloTheme.InkSubtleOnDark, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(playerSeatWatermark.rectTransform, 22f, 756f, 200f, 24f);

            // Midline Phase Divider + Frosted Status Capsule + Round Textured End Phase Medallion
            var divLine = theme.CreateImage("MidlineDivider", playmatWell, null, HoloTheme.PlaymatDivider, false, false);
            HoloTheme.PlaceTopLeft(divLine.rectTransform, 24f, 398f, 1274f, 1.5f);

            var midPill = theme.CreateImage("MidStatusPill", playmatWell, theme.ButtonCapsule,
                new Color(0.96f, 0.99f, 1f, 0.94f), true, false);
            HoloTheme.PlaceTopLeft(midPill.rectTransform, 471f, 381f, 380f, 32f);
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

            midlineStatusLabel = theme.CreateText("MidStatusText", midPill.transform, HoloLoc.T("header.opening_setup"), 13.5f,
                HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.Center, false);
            midlineStatusLabel.enableAutoSizing = true;
            midlineStatusLabel.fontSizeMin = 10.5f;
            midlineStatusLabel.fontSizeMax = 13.5f;
            midlineStatusLabel.textWrappingMode = TextWrappingModes.NoWrap;
            midlineStatusLabel.overflowMode = TextOverflowModes.Ellipsis;
            HoloTheme.Stretch(midlineStatusLabel.rectTransform, 14f, 0f, 14f, 0f);

            // Point 4: Sleek Midline Forced-Effect Action Banner (46px frosted capsule — clean matching silhouette, zero boxy outer frame!)
            effectBannerRoot = HoloTheme.CreateRect("EffectActionBanner", playmatWell);
            HoloTheme.PlaceTopLeft(effectBannerRoot, 341f, 375f, 640f, 46f);

            var bannerShadow = theme.CreateImage("BannerShadow", effectBannerRoot, theme.PanelShadow,
                new Color(0.02f, 0.14f, 0.28f, 0.28f), true, false);
            HoloTheme.Stretch(bannerShadow.rectTransform, -6f, -8f, -6f, -2f);

            var bannerSurface = theme.CreateImage("BannerSurface", effectBannerRoot, theme.ButtonCapsule,
                new Color(0.985f, 0.992f, 1f, 0.97f), true, false);
            HoloTheme.Stretch(bannerSurface.rectTransform);

            effectBannerRim = theme.CreateImage("BannerGlowRim", effectBannerRoot, theme.ButtonCapsuleRim,
                new Color(0.28f, 0.72f, 0.98f, 0.82f), true, false);
            HoloTheme.Stretch(effectBannerRim.rectTransform);

            effectBannerCardArt = theme.CreateImage("BannerCardThumb", effectBannerRoot, null, Color.white, false, false);
            effectBannerCardArt.preserveAspect = true;
            HoloTheme.PlaceTopLeft(effectBannerCardArt.rectTransform, 10f, 5f, 26f, 36f);

            var tagBg = theme.CreateImage("ActionTagPill", effectBannerRoot, theme.ButtonCapsule,
                HoloTheme.ButtonWarmFill, true, false);
            HoloTheme.PlaceTopLeft(tagBg.rectTransform, 42f, 13f, 114f, 20f);
            effectBannerTag = theme.CreateText("Tag", tagBg.transform, HoloLoc.T("midline.action_required"), 9.5f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(effectBannerTag.rectTransform, 4f, 0f, 4f, 0f);

            effectBannerLabel = theme.CreateText("BannerText", effectBannerRoot, "", 12.6f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, true);
            effectBannerLabel.enableAutoSizing = true;
            effectBannerLabel.fontSizeMin = 10f;
            effectBannerLabel.fontSizeMax = 12.8f;
            effectBannerLabel.overflowMode = TextOverflowModes.Overflow;
            HoloTheme.PlaceTopLeft(effectBannerLabel.rectTransform, 164f, 4f, 466f, 38f);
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
            revealedCheerNameLabel = theme.CreateText("RevName", revPill.transform, HoloLoc.T("midline.revealed"), 10f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(revealedCheerNameLabel.rectTransform, 4f, 0f, 4f, 0f);
            revealedCheerShowcase.gameObject.SetActive(false);

            // Enlarged Symmetrical Stage Slots (112x156, Front rows spaced 6px wider around midline so HUD pills never overlap Oshi/Center!)
            const float cardW = 112f, cardH = 156f;
            CreateSideStageSlots(false, 288f, 116f, cardW, cardH);
            CreateSideStageSlots(true, 500f, 674f, cardW, cardH);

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
            endPhaseButton = HoloButton.CreateRound(theme, "MidlineEndPhaseOrb", playmatWell, HoloLoc.T("midline.end_main"),
                HoloButtonKind.WarmAction, 13.5f);
            HoloTheme.PlaceTopLeft(endPhaseButton.GetComponent<RectTransform>(), 1104f, 357f, 82f, 82f);
            endPhaseButton.gameObject.SetActive(false);

            // Dedicated Aiming Arc Layer positioned IN FRONT of cards/piles but BEHIND midline HUD pills & banners!
            aimArcLayer = HoloTheme.CreateRect("AimArcLayer", playmatWell);
            HoloTheme.Stretch(aimArcLayer);
            if (midStatusPillObj != null) midStatusPillObj.transform.SetAsLastSibling();
            if (effectBannerRoot != null) effectBannerRoot.SetAsLastSibling();
            if (revealedCheerShowcase != null) revealedCheerShowcase.SetAsLastSibling();
            if (endPhaseButton != null) endPhaseButton.transform.SetAsLastSibling();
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
            view.onRightClickSlot = RightClickCardInspect;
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
                MarkCardHoverEnter(slot.number, slot, key);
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
            handCountBadgeLabel = theme.CreateText("Count", badgeBg.transform, HoloLoc.F("hand.badge", 0), 12.5f,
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
            dismissBtn.onClick.AddListener(() => { archive = ""; ClearStaleCardHover(); uiDirty = true; });

            var dialog = theme.CreateFrostedPanel("ArchiveDialog", archiveModalBackdrop.transform,
                HoloTheme.GlassModalTint, true, true);
            dialog.anchorMin = new Vector2(0.5f, 0.5f);
            dialog.anchorMax = new Vector2(0.5f, 0.5f);
            dialog.pivot = new Vector2(0.5f, 0.5f);
            dialog.sizeDelta = new Vector2(740f, 620f);

            var topBar = theme.CreateImage("SkyAccentTop", dialog, null,
                new Color(HoloTheme.SkyPrimary.r, HoloTheme.SkyPrimary.g, HoloTheme.SkyPrimary.b, 0.72f), false, false);
            HoloTheme.PlaceTopLeft(topBar.rectTransform, 22f, 10f, 696f, 3f);

            archiveModalTitle = theme.CreateText("ArchiveTitle", dialog, HoloLoc.PileTitle("Archive"), 20f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(archiveModalTitle.rectTransform, 22f, 18f, 560f, 28f);

            archiveSummaryLabel = theme.CreateText("ArchiveSummary", dialog, "", 12f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            archiveSummaryLabel.enableAutoSizing = true;
            archiveSummaryLabel.fontSizeMin = 10.5f;
            archiveSummaryLabel.fontSizeMax = 12.2f;
            HoloTheme.PlaceTopLeft(archiveSummaryLabel.rectTransform, 22f, 48f, 580f, 22f);

            archiveCloseBtn = HoloButton.Create(theme, "CloseArchiveBtn", dialog, HoloLoc.T("header.close"), HoloButtonKind.PrimarySky, 13.5f);
            HoloTheme.PlaceTopLeft(archiveCloseBtn.GetComponent<RectTransform>(), 616f, 18f, 102f, 34f);
            archiveCloseBtn.onClick = () => { archive = ""; ClearStaleCardHover(); uiDirty = true; };

            var viewport = HoloTheme.CreateRect("ArchiveViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 20f, 76f, 700f, 524f);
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
            sr.scrollSensitivity = 42f;
            sr.movementType = ScrollRect.MovementType.Clamped;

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
            dialog.sizeDelta = new Vector2(540f, 410f);

            rematchHeaderLabel = theme.CreateText("Title", dialog, HoloLoc.T("rematch.title"), 19f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            rematchHeaderLabel.enableAutoSizing = true;
            rematchHeaderLabel.fontSizeMin = 13f;
            rematchHeaderLabel.fontSizeMax = 19f;
            HoloTheme.PlaceTopLeft(rematchHeaderLabel.rectTransform, 22f, 16f, 376f, 30f);

            rematchCloseBtn = HoloButton.Create(theme, "CloseBtn", dialog, HoloLoc.T("rematch.keep_playing"), HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(rematchCloseBtn.GetComponent<RectTransform>(), 406f, 16f, 114f, 30f);
            rematchCloseBtn.onClick = () => { confirmReset = false; uiDirty = true; };

            rematchSeed42Btn = HoloButton.Create(theme, "Seed42", dialog, HoloLoc.T("rematch.seed42"), HoloButtonKind.Neutral, 14f);
            HoloTheme.PlaceTopLeft(rematchSeed42Btn.GetComponent<RectTransform>(), 22f, 56f, 240f, 36f);
            rematchSeed42Btn.onClick = () => Connect(42);

            rematchFreshSeedBtn = HoloButton.Create(theme, "FreshSeed", dialog, HoloLoc.T("rematch.fresh_shuffle"), HoloButtonKind.PrimarySky, 14f);
            HoloTheme.PlaceTopLeft(rematchFreshSeedBtn.GetComponent<RectTransform>(), 274f, 56f, 246f, 36f);
            rematchFreshSeedBtn.onClick = () => Connect(Guid.NewGuid().GetHashCode() & int.MaxValue);

            rematchHumanDeckBtn = HoloButton.Create(theme, "HumanDeck", dialog, HoloLoc.F("rematch.your_deck", "FUWAMOCO"), HoloButtonKind.SelectedSky, 13.5f);
            rematchHumanDeckBtn.label.enableAutoSizing = true;
            rematchHumanDeckBtn.label.fontSizeMin = 10f;
            rematchHumanDeckBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(rematchHumanDeckBtn.GetComponent<RectTransform>(), 22f, 100f, 240f, 38f);
            rematchHumanDeckBtn.onClick = () =>
            {
                humanDeckSlug = NextDeckSlug(humanDeckSlug);
                Connect(seed);
            };

            rematchBotDeckBtn = HoloButton.Create(theme, "BotDeck", dialog, HoloLoc.F("rematch.opp_deck", "IRyS"), HoloButtonKind.Neutral, 13.5f);
            rematchBotDeckBtn.label.enableAutoSizing = true;
            rematchBotDeckBtn.label.fontSizeMin = 10f;
            rematchBotDeckBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(rematchBotDeckBtn.GetComponent<RectTransform>(), 274f, 100f, 246f, 38f);
            rematchBotDeckBtn.onClick = () =>
            {
                botDeckSlug = NextDeckSlug(botDeckSlug);
                Connect(seed);
            };

            rematchSwitchSeatBtn = HoloButton.Create(theme, "SwitchSeat", dialog, HoloLoc.T("rematch.swap_decks"), HoloButtonKind.Neutral, 13.5f);
            rematchSwitchSeatBtn.label.enableAutoSizing = true;
            rematchSwitchSeatBtn.label.fontSizeMin = 10f;
            rematchSwitchSeatBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(rematchSwitchSeatBtn.GetComponent<RectTransform>(), 22f, 146f, 240f, 36f);
            rematchSwitchSeatBtn.onClick = () =>
            {
                string tmp = humanDeckSlug;
                humanDeckSlug = botDeckSlug;
                botDeckSlug = tmp;
                humanSeat = humanSeat == "A" ? "B" : "A";
                Connect(seed);
            };

            rematchViewDecksBtn = HoloButton.Create(theme, "ViewDecks", dialog, HoloLoc.T("rematch.view_decks"), HoloButtonKind.PrimarySky, 13.5f);
            HoloTheme.PlaceTopLeft(rematchViewDecksBtn.GetComponent<RectTransform>(), 274f, 146f, 246f, 36f);
            rematchViewDecksBtn.onClick = () =>
            {
                confirmReset = false;
                deckModalOpen = true;
                uiDirty = true;
            };

            // Direct 3-Language Selector Row (English / 日本語 / 繁體中文)
            rematchLangHeaderLabel = theme.CreateText("LangHeader", dialog, HoloLoc.T("rematch.lang_header"), 13.5f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(rematchLangHeaderLabel.rectTransform, 22f, 192f, 340f, 22f);

            rematchLangButtons.Clear();
            float langBtnW = 158f;
            for (int i = 0; i < 3; i++)
            {
                HoloLanguage langOpt = (HoloLanguage)i;
                bool active = HoloLoc.Current == langOpt;
                var lbtn = HoloButton.Create(theme, "Lang_" + langOpt, dialog,
                    (active ? "✓ " : "") + HoloLoc.LanguageDisplayName(langOpt),
                    active ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral, 13.5f);
                HoloTheme.PlaceTopLeft(lbtn.GetComponent<RectTransform>(), 22f + i * (langBtnW + 12f), 218f, langBtnW, 34f);
                lbtn.onClick = () => SetLanguage(langOpt);
                rematchLangButtons.Add(lbtn);
            }

            rematchBotHeaderLabel = theme.CreateText("BotHeader", dialog, HoloLoc.T("rematch.bot_header"), 13.5f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(rematchBotHeaderLabel.rectTransform, 22f, 262f, 340f, 22f);

            var viewport = HoloTheme.CreateRect("BotViewport", dialog);
            HoloTheme.PlaceTopLeft(viewport, 22f, 288f, 498f, 104f);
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
            sr.scrollSensitivity = 42f;
            sr.movementType = ScrollRect.MovementType.Clamped;

            foreach (var bot in BotOptions)
            {
                string policyKey = bot.Key;
                var btn = HoloButton.Create(theme, "Bot_" + policyKey, rematchBotListRoot, "Play vs " + bot.Value,
                    HoloButtonKind.Neutral, 14f);
                btn.label.enableAutoSizing = true;
                btn.label.fontSizeMin = 10.5f;
                btn.label.fontSizeMax = 14f;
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

            deckModalTitleLabel = theme.CreateText("DeckListTitle", dialog, HoloLoc.T("decks.title"), 21f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(deckModalTitleLabel.rectTransform, 22f, 14f, 260f, 32f);

            deckModalHintLabel = theme.CreateText("DeckHint", dialog, HoloLoc.T("decks.hint"),
                12.5f, HoloTheme.InkSecondary, FontStyles.Normal, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(deckModalHintLabel.rectTransform, 250f, 16f, 560f, 28f);

            deckModalCloseBtn = HoloButton.Create(theme, "CloseDeckBtn", dialog, HoloLoc.T("detail.close_esc"), HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(deckModalCloseBtn.GetComponent<RectTransform>(), 1044f, 14f, 114f, 32f);
            deckModalCloseBtn.onClick = () => { deckModalOpen = false; ClearStaleCardHover(); uiDirty = true; };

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
            deckCardsScrollRect.scrollSensitivity = 46f;
            deckCardsScrollRect.movementType = ScrollRect.MovementType.Clamped;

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

            statusBannerText = theme.CreateText("StatusText", card, HoloLoc.T("status.opening"), 20f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.Center, true);
            HoloTheme.PlaceTopLeft(statusBannerText.rectTransform, 28f, 26f, 504f, 110f);

            reconnectButton = HoloButton.Create(theme, "ReconnectBtn", card, HoloLoc.T("status.reconnect"), HoloButtonKind.PrimarySky, 15f);
            HoloTheme.PlaceTopLeft(reconnectButton.GetComponent<RectTransform>(), 180f, 146f, 200f, 42f);
            reconnectButton.onClick = () => Connect(seed);
        }

        void RefreshAllUI()
        {
            RefreshHeader();

            if (!string.IsNullOrEmpty(fault))
            {
                statusBannerModal.SetActive(true);
                statusBannerText.text = HoloLoc.T("status.cannot_open") + "\n<size=14><color=#486989>" + fault + "</color></size>";
                reconnectButton.gameObject.SetActive(true);
                rematchModalBackdrop.SetActive(false);
                deckModalBackdrop.SetActive(false);
                searchModalBackdrop.SetActive(false);
                if (cardDetailModalBackdrop != null) cardDetailModalBackdrop.SetActive(false);
                return;
            }

            if (state == null)
            {
                statusBannerModal.SetActive(true);
                statusBannerText.text = HoloLoc.T("status.opening");
                reconnectButton.gameObject.SetActive(false);
                rematchModalBackdrop.SetActive(false);
                deckModalBackdrop.SetActive(false);
                searchModalBackdrop.SetActive(false);
                if (cardDetailModalBackdrop != null) cardDetailModalBackdrop.SetActive(false);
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
            RefreshCardDetailModal();
        }

        void RefreshHeader()
        {
            if (headerSeedLabel != null) headerSeedLabel.text = HoloLoc.F("header.seed", seed);
            if (headerLangBtn != null) headerLangBtn.SetText(HoloLoc.HeaderButtonLabel());
            if (headerSpeedBtn != null)
            {
                headerSpeedBtn.SetText(botSpeedMode == 0 ? HoloLoc.T("header.speed_1x") : (botSpeedMode == 1 ? HoloLoc.T("header.speed_2x") : HoloLoc.T("header.speed_skip")));
                headerSpeedBtn.SetKind(botSpeedMode == 0 ? HoloButtonKind.Neutral : HoloButtonKind.PrimarySky);
            }
            headerDecksBtn.SetKind(deckModalOpen ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral);
            headerRematchBtn.SetText(confirmReset ? HoloLoc.T("header.close") : HoloLoc.T("header.rematch"));
            headerRematchBtn.SetKind(confirmReset ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral);

            // Show active player's Cheer colours dynamically & tighten capsule width for mono-color decks
            if (state != null && state.decks != null)
            {
                var myDeck = Array.Find(state.decks, d => d.slug == (state.humanDeck ?? humanDeckSlug));
                string[] cols = (myDeck != null && myDeck.cheerColors != null) ? myDeck.cheerColors : new string[0];
                bool hasA = cols.Length >= 1;
                bool hasB = cols.Length >= 2;
                if (headerTurnCapsule != null)
                {
                    float w = hasB ? 356f : (hasA ? 280f : 196f);
                    HoloTheme.PlaceTopLeft(headerTurnCapsule, 1276f - w, 12f, w, 40f);
                }
                headerCheerIconA.gameObject.SetActive(hasA);
                headerCheerTxtA.gameObject.SetActive(hasA);
                if (hasA)
                {
                    headerCheerIconA.sprite = ColourIconSprite(cols[0]);
                    headerCheerTxtA.text = HoloLoc.ColorName(cols[0]);
                }
                headerCheerIconB.gameObject.SetActive(hasB);
                headerCheerTxtB.gameObject.SetActive(hasB);
                if (hasB)
                {
                    headerCheerIconB.sprite = ColourIconSprite(cols[1]);
                    headerCheerTxtB.text = HoloLoc.ColorName(cols[1]);
                }
            }

            if (state == null)
            {
                headerTurnLabel.text = HoloLoc.T("header.opening_table");
                UpdatePhaseStepper(-1);
                return;
            }

            string setupTurnText = state.turnOrder == "first" ? HoloLoc.T("header.setup_first") :
                (state.turnOrder == "second" ? HoloLoc.T("header.setup_second") : HoloLoc.T("header.opening_setup"));
            headerTurnLabel.text = state.gameOver ? state.result :
                (state.turn == 0 ? setupTurnText : HoloLoc.F("header.turn_active", state.turn, state.active));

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
            opponentHandLabel.text = HoloLoc.F("playmat.opp_hand", state.botName, state.bot.count);
            playerSeatWatermark.text = state.humanName;

            // Midline status capsule vs. Eye-Catching Forced-Effect Action Banner (Item 3)
            bool modalBlocking = confirmReset || deckModalOpen || CardDetailOpen || !string.IsNullOrEmpty(archive);
            bool showRevealedCheer = !busy && !state.botPending && !state.gameOver && !PickerOpen && !CheerTransferOpen &&
                                     !modalBlocking && !string.IsNullOrEmpty(state.revealedCheer);
            bool hasForcedBanner = !busy && !state.botPending && !state.gameOver && !PickerOpen && !CheerTransferOpen &&
                                   !modalBlocking && !TargetModeActive && !string.IsNullOrEmpty(state.effectBannerText);
            bool hasInlineGlobalBtns = !busy && !state.botPending && !state.gameOver && !PickerOpen && !CheerTransferOpen &&
                                       !TargetModeActive && !modalBlocking &&
                                       state.options != null && state.options.Any(o => string.IsNullOrEmpty(o.phaseEnd) && (o.cards == null || o.cards.Length == 0));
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
                    // Shift left neatly when inline global buttons (Keep Hand / Mulligan / Finish Setup) share the midline!
                    float bannerX = hasInlineGlobalBtns ? 204f : 341f;
                    float bannerW = hasInlineGlobalBtns ? 604f : 640f;
                    HoloTheme.PlaceTopLeft(effectBannerRoot, bannerX, 375f, bannerW, 42f);

                    effectBannerLabel.text = state.effectBannerText;
                    if (effectBannerTag != null)
                    {
                        var tagImg = effectBannerTag.transform.parent != null
                            ? effectBannerTag.transform.parent.GetComponent<Image>() : null;
                        if (state.turn == 0 && state.turnOrder == "first")
                        {
                            effectBannerTag.text = HoloLoc.T("midline.you_go_1st");
                            if (tagImg != null) tagImg.color = HoloTheme.SkyPrimary;
                        }
                        else if (state.turn == 0 && state.turnOrder == "second")
                        {
                            effectBannerTag.text = HoloLoc.T("midline.you_go_2nd");
                            if (tagImg != null) tagImg.color = HoloTheme.ButtonWarmFill;
                        }
                        else
                        {
                            effectBannerTag.text = HoloLoc.T("midline.action_required");
                            if (tagImg != null) tagImg.color = HoloTheme.ButtonWarmFill;
                        }
                    }
                    Sprite thumb = (!showRevealedCheer && !string.IsNullOrEmpty(state.effectBannerCard)) ? CardSprite(state.effectBannerCard) : null;
                    bool hasThumb = thumb != null;
                    effectBannerCardArt.gameObject.SetActive(hasThumb);
                    if (hasThumb) effectBannerCardArt.sprite = thumb;
                    float tagX = hasThumb ? 42f : 12f;
                    float tx = tagX + 122f;
                    float tw = Mathf.Max(220f, bannerW - tx - 12f);
                    HoloTheme.PlaceTopLeft(effectBannerTag.transform.parent.GetComponent<RectTransform>(), tagX, 11f, 114f, 20f);
                    HoloTheme.PlaceTopLeft(effectBannerLabel.rectTransform, tx, 2f, tw, 38f);
                }
                else
                {
                    lastEffectBannerText = "";
                }
            }

            // Point 3: Show Temporary Flipped-Up Revealed Cheer Card Showcase until recipient is chosen!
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
                        ? HoloLoc.CardDisplayName(rcInfo, state.revealedCheer) : HoloLoc.T("midline.revealed");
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
                midlineStatusLabel.text = HoloLoc.F("midline.click_recipient", HoloLoc.CardDisplayName(cheerInfo, state.revealedCheer));
            }
            else if (!hasForcedBanner)
            {
                midlineCheerIcon.gameObject.SetActive(false);
                midlineStatusLabel.rectTransform.offsetMin = new Vector2(12f, 0f);
                string setupPhaseTxt = state.turnOrder == "first" ? HoloLoc.T("header.setup_first") :
                    (state.turnOrder == "second" ? HoloLoc.T("header.setup_second") : HoloLoc.T("header.opening_setup"));
                string shortReason = state.reason ?? "";
                int parenIdx = shortReason.IndexOf('(');
                if (parenIdx > 0) shortReason = shortReason.Substring(0, parenIdx).Trim();
                string gameOverTxt = string.IsNullOrEmpty(shortReason)
                    ? state.result
                    : (state.result + " · " + shortReason);
                string phase = state.gameOver ? gameOverTxt :
                    (state.turn == 0 ? setupPhaseTxt : state.active + "  /  " + HoloLoc.PhaseFromEngine(state.phase));
                string targetStatus = TargetModeActive ? GetTargetModeMidlineText() : null;
                midlineStatusLabel.text = !string.IsNullOrEmpty(targetStatus) ? targetStatus :
                    (pendingBoard != null ? EventDescription() :
                    (state.botPending ? HoloLoc.F("midline.bot_playing", state.botName) : phase));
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
                    Color c = new Color(0.26f, 0.72f, 0.98f, 1f);
                    c.a = 0.52f + 0.36f * (0.5f + 0.5f * Mathf.Sin(Time.unscaledTime * 3.8f));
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
                bool canClick = availableCards.Contains(key) && !busy && !confirmReset && !deckModalOpen && !PickerOpen && !CheerTransferOpen && !CardDetailOpen;
                bool dropHere = !string.IsNullOrEmpty(dragHandKey) && HasDrop(key);
                CardFocusState focusState = FocusFor(key);
                bool dimNonTargets = IsForcedBoardTargetSelection() && occupied && focusState == CardFocusState.None;
                string dmgPrev = null;
                bool dmgLethal = false;
                if (!own && occupied)
                    TryGetArtDamagePreviewForTarget(key, remHp, out dmgPrev, out dmgLethal);

                view.Bind(theme, occupied, face, slot != null && slot.rested,
                    remHp, maxHp, cheers, ColourIconSprite, CardSprite, focusState, canClick, dropHere,
                    dimNonTargets, slot != null ? slot.supportAttachments : null, dmgPrev, dmgLethal,
                    slot != null ? slot.attackBonus : 0, slot != null && slot.lockedRest, slot != null && slot.chickenArmed);
            }

            // Oshi slot
            string oshiKey = prefix + "Oshi";
            HoloStageSlotView oshiView;
            if (stageViews.TryGetValue(oshiKey, out oshiView))
            {
                bool hasOshi = !string.IsNullOrEmpty(side.oshi);
                bool canClickOshi = availableCards.Contains(oshiKey) && !busy && !confirmReset && !deckModalOpen && !PickerOpen && !CheerTransferOpen && !CardDetailOpen;
                CardFocusState oshiFocus = FocusFor(oshiKey);
                bool dimOshi = IsForcedBoardTargetSelection() && hasOshi && oshiFocus == CardFocusState.None;
                oshiView.Bind(theme, hasOshi, CardSprite(side.oshi), false, 0, 0, null,
                    ColourIconSprite, CardSprite, oshiFocus, canClickOshi, false, dimOshi,
                    null, null, false, 0, false, false, side.oshiUsed, side.spUsed);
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

            // Lift bottom hand dock slightly during Opening Hand / Setup so all 7 opening cards are immediately readable!
            if (handDockRoot != null)
            {
                float dockY = (state.turn == 0 && !state.gameOver) ? 794f : 816f;
                HoloTheme.PlaceTopLeft(handDockRoot, 266f, dockY, 1322f, 84f);
            }

            if (handCountBadgeLabel != null)
                handCountBadgeLabel.text = HoloLoc.F(inspecting ? "hand.inspect_badge" : "hand.badge", cards.Length);

            while (handCardViews.Count < cards.Length)
            {
                var cardView = HoloHandCardView.Create(theme, handDockRoot, 58f, 81f);
                cardView.onHoverCard = id => MarkCardHoverEnter(id);
                cardView.onHoverIndexChanged = OnHandHoverChanged;
                cardView.onClickHandCard = ClickHandCard;
                cardView.onRightClickHandCard = RightClickCardInspect;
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
            string key = HoloLoc.Code + "|" + archive + "|" + cards.Length + "|" + (cards.Length > 0 ? cards[cards.Length - 1] : "");
            if (key == renderedArchiveKey) return;
            renderedArchiveKey = key;

            archiveModalTitle.text = HoloLoc.F("archive.title", archive, cards.Length);
            if (archiveSummaryLabel != null)
            {
                int holomemCnt = 0, supportCnt = 0, cheerCnt = 0;
                int sakeCnt = 0, cultureCnt = 0, adventCnt = 0, promiseCnt = 0, flowGlowCnt = 0, gamersCnt = 0;
                foreach (string cid in cards)
                {
                    CardInfo ci;
                    if (!catalog.TryGetValue(cid, out ci)) continue;
                    string ct = (ci.card_type ?? "").ToLowerInvariant();
                    if (ct == "holomem") holomemCnt++;
                    else if (ct == "support") supportCnt++;
                    else if (ct == "cheer") cheerCnt++;
                    if (ci.tags != null)
                    {
                        foreach (string tg in ci.tags)
                        {
                            if (tg == "#Lamy's Sake" && ct == "support") sakeCnt++;
                            else if (tg == "#Culture" && ct == "support") cultureCnt++;
                            else if (tg == "#Advent") adventCnt++;
                            else if (tg == "#Promise") promiseCnt++;
                            else if (tg == "#FLOW GLOW") flowGlowCnt++;
                            else if (tg == "#Gamers") gamersCnt++;
                        }
                    }
                }
                Side archSide = archive == state.humanName ? state.human : state.bot;
                string archOshi = archSide != null ? (archSide.oshi ?? "") : "";
                var tagNotes = new List<string>();
                if (sakeCnt > 0 || archOshi == "hBP09-007")
                    tagNotes.Add(HoloLoc.F("archive.tag_sake", sakeCnt + (archOshi == "hBP09-007" ? "/5" : "")));
                if (cultureCnt > 0 || archOshi == "hBP10-004")
                    tagNotes.Add(HoloLoc.F("archive.tag_culture", cultureCnt + (archOshi == "hBP10-004" ? "/5" : "")));
                if (adventCnt > 0) tagNotes.Add("#Advent: " + adventCnt);
                if (promiseCnt > 0) tagNotes.Add("#Promise: " + promiseCnt);
                if (flowGlowCnt > 0) tagNotes.Add("#FLOW GLOW: " + flowGlowCnt);
                if (gamersCnt > 0) tagNotes.Add(HoloLoc.F("archive.tag_gamers", gamersCnt));
                string baseSummary = HoloLoc.F("archive.summary", holomemCnt, supportCnt, cheerCnt);
                archiveSummaryLabel.text = tagNotes.Count > 0 ? (baseSummary + "   |   " + string.Join(" · ", tagNotes.ToArray())) : baseSummary;
            }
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
                string disp = catalog.TryGetValue(cid, out info) ? HoloLoc.CardDisplayName(info, cid) : cid;
                var lbl = theme.CreateText("Name", cell, disp, 11.5f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.PlaceTopLeft(lbl.rectTransform, 6f, 194f, 146f, 24f);

                string hoverCid = cid;
                var relay = bg.gameObject.AddComponent<HoloPointerRelay>();
                relay.onEnter = () => MarkCardHoverEnter(hoverCid);
                relay.onExit = () => MarkCardHoverExit();
                relay.onClick = pev =>
                {
                    if (pev == null || pev.button == PointerEventData.InputButton.Right || pev.button == PointerEventData.InputButton.Left)
                        OpenCardDetailModal("", hoverCid);
                };
            }
        }

        static string FormatCardSummaryForPreview(string raw)
        {
            return HoloLoc.FormatCardSummary(raw);
        }

        void ResolveActiveInspectorTarget(out string cardNumber, out Slot slotRef)
        {
            cardNumber = hoveredCardId;
            slotRef = hoveredSlot;

            // Always resolve live Slot from current state via hoveredSlotKey so Attached Cheer / HP are NEVER stale!
            if (!string.IsNullOrEmpty(hoveredSlotKey) && state != null)
            {
                bool own = hoveredSlotKey.StartsWith("own/");
                Side side = own ? state.human : state.bot;
                string zone = hoveredSlotKey.Substring(hoveredSlotKey.IndexOf('/') + 1);
                Slot live = side != null && side.slots != null ? side.slots.FirstOrDefault(s => s.zone == zone) : null;
                if (live != null && !string.IsNullOrEmpty(live.number))
                {
                    slotRef = live;
                    cardNumber = live.number;
                }
            }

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

            string compositeKey = HoloLoc.Code + "|" + cardId + "|" + (slot != null ? (slot.zone + ":" + slot.hp + ":" + slot.damage + ":" + (slot.attachments != null ? slot.attachments.Length : 0) + ":" + (slot.supportAttachments != null ? slot.supportAttachments.Length : 0)) : "noslot");
            if (!force && compositeKey == lastShownInspectorKey) return;
            bool cardChanged = !lastShownInspectorKey.StartsWith(HoloLoc.Code + "|" + cardId + "|");
            lastShownInspectorKey = compositeKey;

            inspectorCardFace.sprite = CardSprite(cardId);
            inspectorTitle.text = HoloLoc.CardDisplayName(info, cardId);

            string typeOrLevel = !string.IsNullOrEmpty(info.bloom_level)
                ? FormatBloomLevel(info.bloom_level)
                : HoloLoc.CardTypeName(info.card_type);
            string stats = typeOrLevel +
                (info.limited ? " · LIMITED" : "") +
                (info.is_buzz ? " · BUZZ" : "") +
                (info.hp > 0 ? (" · HP " + (slot != null && slot.hp > 0 ? (Mathf.Max(0, slot.hp - slot.damage) + "/" + slot.hp) : info.hp.ToString()))
                             : (info.life > 0 ? " · " + HoloLoc.F("inspector.life_fmt", info.life) : "")) +
                (string.Equals(info.card_type, "holomem", StringComparison.OrdinalIgnoreCase) ? (" · " + HoloLoc.F("inspector.bp_fmt", info.baton_pass_cost)) : "");
            inspectorMeta.text = info.card_id + " · " + stats;

            string[] cols = info.colors ?? new string[0];
            for (int i = 0; i < inspectorColorIcons.Count; i++)
            {
                bool show = i < cols.Length;
                inspectorColorIcons[i].gameObject.SetActive(show);
                if (show) inspectorColorIcons[i].sprite = ColourIconSprite(cols[i]);
            }

            List<AttachedCheer> slotCheers = null;
            if (slot != null && !attached.TryGetValue(slot, out slotCheers))
                slotCheers = AttachedCheer.Read(slot, catalog);
            float nextY = 258f;
            if (slot != null)
            {
                inspectorCheerRow.SetActive(true);
                HoloTheme.PlaceTopLeft(inspectorCheerRow.GetComponent<RectTransform>(), 12f, nextY, 224f, 21f);
                nextY += 24f;
                string cheerStr = (slotCheers == null || slotCheers.Count == 0)
                    ? HoloLoc.T("inspector.cheer_none")
                    : string.Join("  ·  ", slotCheers.Select(g => HoloLoc.ColorName(g.ColorName) + " ×" + g.Count).ToArray());
                inspectorCheerText.text = cheerStr;
            }
            else
            {
                inspectorCheerRow.SetActive(false);
            }

            if (slot != null && slot.supportAttachments != null && slot.supportAttachments.Length > 0)
            {
                inspectorSupportRow.SetActive(true);
                HoloTheme.PlaceTopLeft(inspectorSupportRow.GetComponent<RectTransform>(), 12f, nextY, 224f, 21f);
                nextY += 24f;
                var grouped = slot.supportAttachments
                    .GroupBy(a => a.number + "|" + a.subtype)
                    .Select(g =>
                    {
                        var first = g.First();
                        CardInfo aInfo;
                        string aName = catalog.TryGetValue(first.number, out aInfo) ? HoloLoc.CardDisplayName(aInfo, first.name) : first.name;
                        string st = HoloLoc.SupportSubtypeName(first.subtype);
                        return aName + (g.Count() > 1 ? (" ×" + g.Count()) : "") + " (" + st + ")";
                    }).ToArray();
                inspectorSupportText.text = string.Join(" · ", grouped);
            }
            else
            {
                inspectorSupportRow.SetActive(false);
            }

            var arts = info.arts ?? new ArtInfo[0];
            bool hasArts = arts.Length > 0;
            float fxBottom = hasArts ? 520f : 656f;
            if (inspectorEffectsBox != null)
            {
                float fxTop = nextY + 3f;
                float fxH = Mathf.Max(140f, fxBottom - fxTop);
                HoloTheme.PlaceTopLeft(inspectorEffectsBox, 12f, fxTop, 224f, fxH);
                if (inspectorSummaryViewport != null)
                    HoloTheme.PlaceTopLeft(inspectorSummaryViewport, 8f, 24f, 208f, Mathf.Max(110f, fxH - 30f));
            }

            string[] cardTags = HoloLoc.CardTags(info);
            string tagsPrefix = (cardTags != null && cardTags.Length > 0)
                ? ("<b><color=#0369A1>" + string.Join(" ", cardTags) + "</color></b>\n")
                : "";
            inspectorSummary.text = tagsPrefix + HoloLoc.FormatCardSummary(HoloLoc.CardSummary(info));
            if (cardChanged && inspectorSummaryScroll != null)
                inspectorSummaryScroll.verticalNormalizedPosition = 1f;

            // Rebuild crisp Art cost cards (46px each, zero bottom clipping!)
            foreach (var go in inspectorArtCards) Destroy(go);
            inspectorArtCards.Clear();

            var artsHeadTr = inspectorPanelRoot != null ? inspectorPanelRoot.Find("ArtsHead") : null;
            if (artsHeadTr != null) artsHeadTr.gameObject.SetActive(hasArts);
            if (inspectorArtsRoot != null) inspectorArtsRoot.gameObject.SetActive(hasArts);

            for (int i = 0; i < arts.Length && i < 2; i++)
            {
                var art = arts[i];
                LiveArtInfo liveArt = (slot != null && slot.liveArts != null)
                    ? Array.Find(slot.liveArts, la => la.artIndex == i)
                    : null;
                var cardBg = theme.CreateImage("ArtInfo_" + i, inspectorArtsRoot, theme.ButtonCapsule,
                    new Color(1f, 1f, 1f, 0.90f), true, false);
                cardBg.rectTransform.sizeDelta = new Vector2(0f, 46f);
                var cardRim = theme.CreateImage("Rim", cardBg.transform, theme.ButtonCapsuleRim,
                    new Color(0.50f, 0.76f, 0.95f, 0.62f), true, false);
                HoloTheme.Stretch(cardRim.rectTransform);

                string artLabel = HoloLoc.ArtName(art, i + 1);
                string artTitleRich = artLabel + " · <color=#0284C7>" + art.printed_damage + "</color>";
                if (liveArt != null && !string.IsNullOrEmpty(liveArt.damageBreakdown) &&
                    (liveArt.previewDamage != liveArt.baseDamage || liveArt.hasRandomBonus))
                {
                    string arr = liveArt.previewDamage > liveArt.baseDamage ? "↑" : (liveArt.previewDamage < liveArt.baseDamage ? "↓" : "");
                    string cHex = liveArt.previewDamage > liveArt.baseDamage ? "#059669" : (liveArt.previewDamage < liveArt.baseDamage ? "#DC2626" : "#0284C7");
                    artTitleRich = artLabel + " · <color=" + cHex + ">" + liveArt.previewDamage + (liveArt.hasRandomBonus ? "~" : "") + arr + "</color>";
                }
                var titleTxt = theme.CreateText("ArtTitle", cardBg.transform,
                    artTitleRich, 12.6f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                HoloTheme.PlaceTopLeft(titleTxt.rectTransform, 12f, 4f, 134f, 20f);

                var costs = art.cost ?? new CostInfo[0];
                int totalIcons = costs.Sum(c => c.amount);
                string costCol = (liveArt != null && liveArt.costDelta > 0) ? "#DC2626" : "#059669";
                string costArr = (liveArt != null && liveArt.costDelta > 0) ? " ↑" : ((liveArt != null && liveArt.costDelta < 0) ? " ↓" : "");
                string costText = (liveArt != null && liveArt.costModified && !string.IsNullOrEmpty(liveArt.effectiveCost))
                    ? ("<color=" + costCol + ">" + liveArt.effectiveCost + costArr + "</color>")
                    : (totalIcons == 0
                        ? HoloLoc.T("art.free")
                        : string.Join(" + ", costs.Select(c => c.amount + " " + HoloLoc.ColorName(c.color)).ToArray()));

                var costLbl = theme.CreateText("CostText", cardBg.transform, costText, 10.6f, HoloTheme.InkSecondary,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                HoloTheme.PlaceTopLeft(costLbl.rectTransform, 12f, 24f, 136f, 17f);

                if (totalIcons == 0)
                {
                    var freeIcon = theme.CreateImage("Free", cardBg.transform, TableSprite("costfree"), Color.white, false, false);
                    freeIcon.preserveAspect = true;
                    HoloTheme.PlaceTopLeft(freeIcon.rectTransform, 192f, 12f, 18f, 22f);
                }
                else
                {
                    float iconX = 214f - Mathf.Min(4, totalIcons) * 16f;
                    int drawn = 0;
                    foreach (var cost in costs)
                    {
                        Sprite sp = ColourIconSprite(cost.color);
                        for (int n = 0; n < cost.amount && drawn < 4; n++, drawn++)
                        {
                            var ic = theme.CreateImage("CostIcon_" + drawn, cardBg.transform, sp, Color.white, false, false);
                            ic.preserveAspect = true;
                            HoloTheme.PlaceTopLeft(ic.rectTransform, iconX, 13f, 15f, 19f);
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

            logCountBadge.text = HoloLoc.F("log.events", lines.Length);
            if (logTogglePillBtn != null)
            {
                string latest = lines.Length > 0 ? lines[lines.Length - 1] : HoloLoc.T("log.opening");
                latest = latest.TrimEnd('。', '.', ' ');
                logTogglePillBtn.SetText("<color=#22C55E>●</color> " + latest);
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
            rematchHeaderLabel.text = HoloLoc.F("rematch.header_fmt", seed, state.humanName, state.botName);
            rematchHumanDeckBtn.SetText(HoloLoc.F("rematch.your_deck", DeckDisplayName(curHuman)));
            rematchBotDeckBtn.SetText(HoloLoc.F("rematch.opp_deck", DeckDisplayName(curBot)));
            rematchSwitchSeatBtn.SetText(HoloLoc.F("rematch.swap_decks_seed", seed));

            for (int i = 0; i < rematchLangButtons.Count; i++)
            {
                HoloLanguage l = (HoloLanguage)i;
                bool active = HoloLoc.Current == l;
                rematchLangButtons[i].SetKind(active ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral);
                rematchLangButtons[i].SetText((active ? "✓ " : "") + HoloLoc.LanguageDisplayName(l));
            }

            for (int i = 0; i < BotOptions.Length && i < rematchBotButtons.Count; i++)
            {
                bool current = BotOptions[i].Key == botPolicy;
                string botName = HoloLoc.BotPolicyLabel(BotOptions[i].Key);
                rematchBotButtons[i].SetText(HoloLoc.F(current ? "rematch.bot_active" : "rematch.bot_play_vs", botName));
                rematchBotButtons[i].SetKind(current ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral);
            }
        }

        void RefreshDeckListModal()
        {
            bool wasOpen = deckModalBackdrop.activeSelf;
            bool show = deckModalOpen && state != null && state.decks != null && state.decks.Length > 0;
            deckModalBackdrop.SetActive(show);
            if (!show)
            {
                if (wasOpen) ClearStaleCardHover();
                return;
            }

            if (string.IsNullOrEmpty(activeViewedDeckSlug) ||
                Array.Find(state.decks, d => d.slug == activeViewedDeckSlug) == null)
            {
                activeViewedDeckSlug = !string.IsNullOrEmpty(state.humanDeck) ? state.humanDeck : state.decks[0].slug;
            }

            string curHuman = !string.IsNullOrEmpty(state.humanDeck) ? state.humanDeck : humanDeckSlug;
            string curBot = !string.IsNullOrEmpty(state.botDeck) ? state.botDeck : botDeckSlug;
            string modalKey = HoloLoc.Code + "|" + activeViewedDeckSlug + "|" + curHuman + "|" + curBot + "|" + state.decks.Length;
            if (modalKey == renderedDeckModalKey) return;
            renderedDeckModalKey = modalKey;

            for (int i = deckTabsRoot.childCount - 1; i >= 0; i--)
                Destroy(deckTabsRoot.GetChild(i).gameObject);

            foreach (var deck in state.decks)
            {
                string slug = deck.slug;
                bool active = slug == activeViewedDeckSlug;
                string badge = slug == curHuman ? HoloLoc.T("decks.badge_you") : (slug == curBot ? HoloLoc.T("decks.badge_opp") : "");
                var tabBtn = HoloButton.Create(theme, "DeckTab_" + slug, deckTabsRoot, deck.name + badge,
                    active ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral, 14f);
                tabBtn.label.enableAutoSizing = true;
                tabBtn.label.fontSizeMin = 9.8f;
                tabBtn.label.fontSizeMax = 14f;
                tabBtn.onClick = () =>
                {
                    activeViewedDeckSlug = slug;
                    renderedDeckModalKey = "";
                    uiDirty = true;
                };
            }

            DeckInfo selected = Array.Find(state.decks, d => d.slug == activeViewedDeckSlug) ?? state.decks[0];
            deckOshiPreview.sprite = CardSprite(selected.oshi);
            var oshiHover = deckOshiPreview.gameObject.GetComponent<HoloPointerRelay>() ?? deckOshiPreview.gameObject.AddComponent<HoloPointerRelay>();
            string oshiIdCopy = selected.oshi;
            oshiHover.onEnter = () => MarkCardHoverEnter(oshiIdCopy);
            oshiHover.onExit = () => MarkCardHoverExit();

            int mainTotal = selected.main != null ? selected.main.Sum(e => e.quantity) : 0;
            int cheerTotal = selected.cheer != null ? selected.cheer.Sum(e => e.quantity) : 0;
            int uniqueMain = selected.main != null ? selected.main.Length : 0;
            string cheerCols = (selected.cheerColors != null && selected.cheerColors.Length > 0)
                ? string.Join(" / ", selected.cheerColors.Select(HoloLoc.ColorName).ToArray())
                : HoloLoc.T("color.none");

            string roleBadge = selected.slug == curHuman ? HoloLoc.T("decks.role_you") :
                (selected.slug == curBot ? HoloLoc.T("decks.role_opp") : "");
            deckDetailTitle.text = (selected.fullName ?? selected.name) + roleBadge;
            deckDetailMeta.text = HoloLoc.F("decks.meta_fmt", selected.oshi, mainTotal, uniqueMain, cheerTotal, cheerCols);

            string capturedSlug = selected.slug;
            deckPlayAsHumanBtn.SetText(HoloLoc.T(capturedSlug == curHuman ? "decks.playing_this" : "decks.play_this"));
            deckPlayAsHumanBtn.onClick = () =>
            {
                humanDeckSlug = capturedSlug;
                deckModalOpen = false;
                Connect(seed);
            };
            deckSetAsBotBtn.SetText(HoloLoc.T(capturedSlug == curBot ? "decks.current_opp" : "decks.set_opp"));
            deckSetAsBotBtn.onClick = () =>
            {
                botDeckSlug = capturedSlug;
                deckModalOpen = false;
                Connect(seed);
            };

            for (int i = deckCardsScrollContent.childCount - 1; i >= 0; i--)
                Destroy(deckCardsScrollContent.GetChild(i).gameObject);

            AddDeckSection(HoloLoc.T("decks.sec_oshi"), new[] { new DeckEntry { card_id = selected.oshi, quantity = 1 } });
            var sortedMain = (selected.main ?? new DeckEntry[0])
                .OrderBy(e => DeckCardSortRank(e.card_id))
                .ThenBy(e => e.card_id, StringComparer.Ordinal)
                .ToArray();
            AddDeckSection(HoloLoc.F("decks.sec_main", mainTotal), sortedMain);
            AddDeckSection(HoloLoc.F("decks.sec_cheer", cheerTotal), selected.cheer ?? new DeckEntry[0]);

            Canvas.ForceUpdateCanvases();
            if (deckCardsScrollRect != null) deckCardsScrollRect.verticalNormalizedPosition = 1f;
        }

        int DeckCardSortRank(string cardId)
        {
            CardInfo info;
            if (!catalog.TryGetValue(cardId, out info)) return 99;
            string ct = (info.card_type ?? "").ToLowerInvariant();
            if (ct == "holomem")
            {
                string bl = (info.bloom_level ?? "").ToLowerInvariant();
                if (bl == "debut") return 0;
                if (bl == "1st" || bl == "first") return info.is_buzz ? 2 : 1;
                if (bl == "2nd" || bl == "second") return 3;
                return 4;
            }
            if (ct == "support") return info.limited ? 5 : 6;
            return 7;
        }

        string DeckCardSubLabel(string cardId, CardInfo info)
        {
            if (info == null) return cardId;
            string ct = (info.card_type ?? "").ToLowerInvariant();
            if (ct == "holomem")
            {
                string lvl = !string.IsNullOrEmpty(info.bloom_level) ? FormatBloomLevel(info.bloom_level) : HoloLoc.T("type.holomem");
                return lvl + (info.is_buzz ? " Buzz" : "") + " · HP " + info.hp;
            }
            if (ct == "support")
            {
                string sub = !string.IsNullOrEmpty(info.support_subtype) ? HoloLoc.SupportSubtypeName(info.support_subtype) : HoloLoc.T("type.support");
                return sub + (info.limited ? " · LIMITED" : "");
            }
            if (ct == "oshi") return HoloLoc.T("zone.oshi") + " · " + HoloLoc.F("inspector.life_fmt", info.life);
            return cardId;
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
                HoloTheme.PlaceTopLeft(face.rectTransform, 14f, 6f, 146f, 198f);

                // Crisp ×N copy-count pill at top-left so printed HP at top-right stays unobstructed
                var qtyPill = theme.CreateImage("QtyPill", cell, theme.Pill, HoloTheme.SkyPrimary, true, false);
                HoloTheme.PlaceTopLeft(qtyPill.rectTransform, 6f, 6f, 44f, 24f);
                var qtyTxt = theme.CreateText("Qty", qtyPill.transform, "×" + entry.quantity, 13f, Color.white,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                HoloTheme.Stretch(qtyTxt.rectTransform, 2f, 0f, 2f, 0f);

                CardInfo info;
                string dispName = catalog.TryGetValue(entry.card_id, out info) ? HoloLoc.CardDisplayName(info, entry.card_id) : entry.card_id;
                var nameTxt = theme.CreateText("Name", cell, dispName, 11.5f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.Center, false);
                nameTxt.enableAutoSizing = true;
                nameTxt.fontSizeMin = 9.5f;
                nameTxt.fontSizeMax = 11.5f;
                HoloTheme.PlaceTopLeft(nameTxt.rectTransform, 6f, 206f, 162f, 20f);

                var idTxt = theme.CreateText("Id", cell, DeckCardSubLabel(entry.card_id, info), 10.2f, HoloTheme.InkSecondary,
                    FontStyles.Normal, TextAlignmentOptions.Center, false);
                idTxt.enableAutoSizing = true;
                idTxt.fontSizeMin = 8.8f;
                idTxt.fontSizeMax = 10.2f;
                HoloTheme.PlaceTopLeft(idTxt.rectTransform, 6f, 226f, 162f, 18f);

                string hoverCard = entry.card_id;
                var relay = bg.gameObject.AddComponent<HoloPointerRelay>();
                relay.onEnter = () => MarkCardHoverEnter(hoverCard);
                relay.onExit = () => MarkCardHoverExit();
                relay.onClick = pev =>
                {
                    if (pev == null || pev.button == PointerEventData.InputButton.Right || pev.button == PointerEventData.InputButton.Left)
                        OpenCardDetailModal("", hoverCard);
                };
            }
        }
    }
}
