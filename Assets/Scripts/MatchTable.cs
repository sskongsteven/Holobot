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
        RectTransform matchTableLayer;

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

        GameObject logDrawerBackdrop;
        RectTransform logContentRoot;
        ScrollRect logScrollRect;
        TextMeshProUGUI logCountBadge;
        HoloButton logCloseBtn;
        int renderedLogVersion = -1;
        int renderedLogLength = -1;

        // Live AI Expected Win Rate Card (docked cleanly at x=16, y=772 above Live Log Pill)
        RectTransform aiWinRatePanel;
        TextMeshProUGUI aiWinRateTitleLabel;
        TextMeshProUGUI aiWinRateValueLabel;
        RectTransform aiWinRateFillBar;
        Image aiWinRateFillImg;
        float lastShownAiWinRate = -999f;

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
        HoloButton rematchMainMenuBtn;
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
            if (theme.HoloCursorTexture != null)
                Cursor.SetCursor(theme.HoloCursorTexture, theme.HoloCursorHotspot, CursorMode.Auto);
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
            if (pipe != null)
            {
                if (state != null)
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
                else if (!busy)
                {
                    Send("{\"cmd\":\"decks\",\"lang\":\"" + HoloLoc.Code + "\"}");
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
            if (rematchMainMenuBtn != null) rematchMainMenuBtn.SetText(HoloLoc.T("menu.back_to_menu"));
            if (rematchLangHeaderLabel != null) rematchLangHeaderLabel.text = HoloLoc.T("rematch.lang_header");
            if (aiWinRateTitleLabel != null) aiWinRateTitleLabel.text = HoloLoc.T("hud.ai_win_rate");
            lastShownAiWinRate = -999f;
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

            ApplyLanguageToMainMenuLabels();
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
                OpenDeckCatalogPipe();
            }
            catch (Exception e)
            {
                Fail(e.Message);
            }
        }

        void OpenDeckCatalogPipe()
        {
            mainMenuOpen = true;
            fault = "";
            uiDirty = true;
            try
            {
                if (pipe == null)
                {
                    pipe = new MatchPipe();
                    pipe.Open(
                        Directory.GetParent(Application.dataPath).FullName,
                        Path.Combine(CardsFolder, "cards.json"),
                        Application.platform == RuntimePlatform.WindowsEditor || Application.platform == RuntimePlatform.WindowsPlayer);
                }
                Send("{\"cmd\":\"decks\",\"lang\":\"" + HoloLoc.Code + "\"}");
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
            if (fullBackgroundArt != null)
                fullBackgroundArt.sprite = theme.HoloCanvasBackground != null ? theme.HoloCanvasBackground : TableSprite("BackGround");
            if (headerCheerIconA != null) headerCheerIconA.sprite = TableSprite("White");
            if (headerCheerIconB != null) headerCheerIconB.sprite = TableSprite("Green");
            for (int i = 0; i < opponentHandBacks.Count; i++)
                opponentHandBacks[i].sprite = TableSprite("BackB");
        }

        void Connect(int nextSeed)
        {
            mainMenuOpen = false;
            pendingBoard = null;
            lastShownAiWinRate = -999f;
            CloseArtPicker();
            CloseContextMenu();
            CloseCardDetailModal();
            CancelTargetMode();
            DisarmEndPhase();
            StopHandDrag();
            state = null;
            hoveredCardId = "";
            hoveredSlotKey = "";
            hoveredSlot = null;
            cardHoverActive = false;
            lastCardHoverTime = -10f;
            logDrawerOpen = false;
            if (logDrawerBackdrop != null) logDrawerBackdrop.SetActive(false);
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
                if (pipe == null)
                {
                    pipe = new MatchPipe();
                    pipe.Open(
                        Directory.GetParent(Application.dataPath).FullName,
                        Path.Combine(CardsFolder, "cards.json"),
                        Application.platform == RuntimePlatform.WindowsEditor || Application.platform == RuntimePlatform.WindowsPlayer);
                }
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
            Cursor.SetCursor(null, Vector2.zero, CursorMode.Auto);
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
                    if (logDrawerBackdrop != null) logDrawerBackdrop.SetActive(false);
                }
                else if (deckModalOpen)
                {
                    deckModalOpen = false;
                    ClearStaleCardHover();
                    uiDirty = true;
                }
                else if (mainMenuOpen)
                {
                    if (menuPage == MenuPage.DeckSelect)
                    {
                        menuPage = MenuPage.Home;
                        renderedMainMenuKey = "";
                        uiDirty = true;
                    }
                    else if (state != null && !state.gameOver)
                    {
                        mainMenuOpen = false;
                        uiDirty = true;
                    }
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
                        if (!string.IsNullOrEmpty(next.error))
                            throw new InvalidDataException(next.error);
                        bool hasMatchState = next.human != null && !string.IsNullOrEmpty(next.human.oshi);
                        if (!hasMatchState)
                        {
                            if (next.decks != null && next.decks.Length > 0)
                            {
                                availableDecks = next.decks;
                                busy = false;
                                renderedMainMenuKey = "";
                                renderedDeckModalKey = "";
                                uiDirty = true;
                            }
                            else
                            {
                                throw new InvalidDataException(HoloLoc.T("status.incomplete"));
                            }
                        }
                        else
                        {
                            if (next.decks != null && next.decks.Length > 0)
                                availableDecks = next.decks;
                            RecordSessionResultIfNeeded(next);
                            ReceiveBoard(next);
                        }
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
                else if (!busy && !mainMenuOpen && state != null && state.botPending && !confirmReset && !deckModalOpen && !CardDetailOpen && Time.realtimeSinceStartup >= nextBotTime)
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
            else if (state != null || deckModalOpen)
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

            // Group all in-match HUD & Playmat elements into matchTableLayer so Home / Deck Select pages are 100% separate!
            matchTableLayer = HoloTheme.CreateRect("MatchTableLayer", tableFrame);
            HoloTheme.Stretch(matchTableLayer);
            var toMove = new List<Transform>();
            for (int i = 0; i < tableFrame.childCount; i++)
            {
                var ch = tableFrame.GetChild(i);
                if (ch != matchTableLayer && ch != inspectorPanelRoot)
                    toMove.Add(ch);
            }
            for (int i = 0; i < toMove.Count; i++)
                toMove[i].SetParent(matchTableLayer, false);
            matchTableLayer.SetAsFirstSibling();

            BuildMainMenu();
            BuildDeckListModal();
            // Keep Floating Hover Preview above Main Menu & Deck List Viewer so hovering cards inside View All Decks works cleanly!
            if (inspectorPanelRoot != null) inspectorPanelRoot.SetAsLastSibling();
            BuildCardDetailModal();
            BuildStatusBanner();
        }

        void UpdateFloatingHoverInspector()
        {
            if (inspectorCanvasGroup == null || inspectorPanelRoot == null) return;
            bool allowHoverContext = (!mainMenuOpen && state != null) || deckModalOpen;
            bool shouldShow = allowHoverContext && !confirmReset && !CardDetailOpen &&
                (inspectorPinned || cardHoverActive || (Time.realtimeSinceStartup - lastCardHoverTime) < 0.45f);
            float targetAlpha = shouldShow ? 1f : 0f;
            float targetX = shouldShow ? 10f : 0f;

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
            // Unified Hololive Frosted Pill Top Bar (exact 38px height, matched capsule curvature & sky rim for both clickable buttons & HUD bars!)
            var brandCapsule = theme.CreateFrostedPill("FloatingBrandPill", tableFrame, HoloTheme.GlassHeaderTint, true);
            HoloTheme.PlaceTopLeft(brandCapsule, 16f, 13f, 166f, 38f);
            var brandBtn = brandCapsule.gameObject.AddComponent<Button>();
            brandBtn.transition = Selectable.Transition.None;
            brandBtn.onClick.AddListener(() => OpenMainMenu());

            var logo = theme.CreateImage("LogoMark", brandCapsule, theme.LogoMark, Color.white, false, false);
            HoloTheme.PlaceTopLeft(logo.rectTransform, 14f, 7f, 24f, 24f);

            var brand = theme.CreateText("Brand", brandCapsule, "Holobot", 20f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(brand.rectTransform, 44f, 1f, 114f, 36f);

            // Live Language Switcher Pill docked cleanly between Brand Pill (ends 182) and Phase Stepper (starts 340)
            headerLangBtn = HoloButton.Create(theme, "LanguageButton", tableFrame, HoloLoc.HeaderButtonLabel(), HoloButtonKind.Neutral, 12f);
            HoloTheme.PlaceTopLeft(headerLangBtn.GetComponent<RectTransform>(), 190f, 13f, 114f, 38f);
            headerLangBtn.label.enableAutoSizing = true;
            headerLangBtn.label.fontSizeMin = 9.5f;
            headerLangBtn.label.fontSizeMax = 12f;
            headerLangBtn.onClick = () =>
            {
                SetLanguage(HoloLoc.CycleNext());
            };

            // Centered Floating 6-Step Phase Stepper Capsule (unified frosted pill matching button geometry!)
            var stepperBg = theme.CreateFrostedPill("FloatingPhaseStepper", tableFrame, HoloTheme.GlassHeaderTint, false);
            HoloTheme.PlaceTopLeft(stepperBg, 340f, 13f, 540f, 38f);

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

            // Top-Right Floating Turn & Deck-Cheer Capsule (unified frosted pill!)
            headerTurnCapsule = theme.CreateFrostedPill("FloatingTurnCapsule", tableFrame, HoloTheme.GlassHeaderTint, false);
            HoloTheme.PlaceTopLeft(headerTurnCapsule, 976f, 13f, 308f, 38f);

            var turnBadge = theme.CreateImage("TurnBadge", headerTurnCapsule, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(turnBadge.rectTransform, 6f, 4f, 184f, 30f);
            headerTurnLabel = theme.CreateText("TurnText", turnBadge.transform, HoloLoc.T("header.opening_table"), 12.5f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            headerTurnLabel.enableAutoSizing = true;
            headerTurnLabel.fontSizeMin = 10.5f;
            headerTurnLabel.fontSizeMax = 12.5f;
            HoloTheme.Stretch(headerTurnLabel.rectTransform, 8f, 0f, 8f, 0f);

            headerCheerIconA = theme.CreateImage("CheerIconA", headerTurnCapsule, null, Color.white, false, false);
            headerCheerIconA.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerIconA.rectTransform, 198f, 7f, 18f, 24f);

            headerCheerTxtA = theme.CreateText("CheerTxtA", headerTurnCapsule, HoloLoc.ColorName("white"), 11.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(headerCheerTxtA.rectTransform, 220f, 4f, 54f, 30f);

            headerCheerIconB = theme.CreateImage("CheerIconB", headerTurnCapsule, null, Color.white, false, false);
            headerCheerIconB.preserveAspect = true;
            HoloTheme.PlaceTopLeft(headerCheerIconB.rectTransform, 276f, 7f, 18f, 24f);

            headerCheerTxtB = theme.CreateText("CheerTxtB", headerTurnCapsule, HoloLoc.ColorName("green"), 11.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(headerCheerTxtB.rectTransform, 298f, 4f, 54f, 30f);

            headerSeedLabel = null;

            headerSpeedBtn = HoloButton.Create(theme, "SpeedButton", tableFrame, HoloLoc.T("header.speed_1x"), HoloButtonKind.Neutral, 12.2f);
            HoloTheme.PlaceTopLeft(headerSpeedBtn.GetComponent<RectTransform>(), 1284f, 13f, 96f, 38f);
            headerSpeedBtn.label.enableAutoSizing = true;
            headerSpeedBtn.label.fontSizeMin = 9.5f;
            headerSpeedBtn.label.fontSizeMax = 12.2f;
            headerSpeedBtn.onClick = () =>
            {
                botSpeedMode = (botSpeedMode + 1) % 3;
                uiDirty = true;
            };

            headerDecksBtn = HoloButton.Create(theme, "DecksButton", tableFrame, HoloLoc.T("header.decks"), HoloButtonKind.Neutral, 13f);
            HoloTheme.PlaceTopLeft(headerDecksBtn.GetComponent<RectTransform>(), 1388f, 13f, 84f, 38f);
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
            HoloTheme.PlaceTopLeft(headerRematchBtn.GetComponent<RectTransform>(), 1480f, 13f, 104f, 38f);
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

            // Point 5: Sleek integrated Hololive Card Preview Top Header Bar (unified hairline + prism mark + aligned Pin chip!)
            var previewHdrBg = theme.CreateImage("PreviewHeaderBand", inspectorPanelRoot, theme.RoundedBox,
                new Color(0.86f, 0.95f, 1.00f, 0.56f), true, false);
            HoloTheme.PlaceTopLeft(previewHdrBg.rectTransform, 6f, 6f, 236f, 30f);

            var previewDiv = theme.CreateImage("PreviewHeaderDiv", inspectorPanelRoot, null,
                new Color(0.42f, 0.74f, 0.95f, 0.42f), false, false);
            HoloTheme.PlaceTopLeft(previewDiv.rectTransform, 10f, 37f, 228f, 1f);

            var previewPrism = theme.CreateImage("PreviewPrism", previewHdrBg.transform, theme.LogoMark, Color.white, false, false);
            HoloTheme.PlaceTopLeft(previewPrism.rectTransform, 8f, 8f, 14f, 14f);

            inspectorTagLabel = theme.CreateText("Tag", previewHdrBg.transform, HoloLoc.T("inspector.preview"), 11f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            inspectorTagLabel.enableAutoSizing = true;
            inspectorTagLabel.fontSizeMin = 9f;
            inspectorTagLabel.fontSizeMax = 11f;
            HoloTheme.PlaceTopLeft(inspectorTagLabel.rectTransform, 26f, 3f, 88f, 24f);

            for (int i = 0; i < 3; i++)
            {
                var colIcon = theme.CreateImage("ColorIcon_" + i, previewHdrBg.transform, null, Color.white, false, false);
                colIcon.preserveAspect = true;
                HoloTheme.PlaceTopLeft(colIcon.rectTransform, 150f - i * 18f, 4f, 16f, 21f);
                colIcon.gameObject.SetActive(false);
                inspectorColorIcons.Add(colIcon);
            }

            inspectorPinBtn = HoloButton.Create(theme, "PinPreviewBtn", previewHdrBg.transform, HoloLoc.T("inspector.pin"), HoloButtonKind.Neutral, 10.5f);
            HoloTheme.PlaceTopLeft(inspectorPinBtn.GetComponent<RectTransform>(), 172f, 4f, 58f, 22f);
            if (inspectorPinBtn.shadow != null) inspectorPinBtn.shadow.gameObject.SetActive(false);
            HoloTheme.Stretch(inspectorPinBtn.label.rectTransform, 4f, 0f, 4f, 0f);
            inspectorPinBtn.onClick = () =>
            {
                inspectorPinned = !inspectorPinned;
                inspectorPinBtn.SetKind(inspectorPinned ? HoloButtonKind.PrimarySky : HoloButtonKind.Neutral);
                inspectorPinBtn.SetText(HoloLoc.T(inspectorPinned ? "inspector.pinned" : "inspector.pin"));
            };

            // Crisp Centered Card Art (122 x 166 cleanly seated below the integrated top bar!)
            var artFrame = theme.CreateImage("ArtShadow", inspectorPanelRoot, theme.PanelShadow,
                new Color(0.03f, 0.18f, 0.34f, 0.22f), true, false);
            HoloTheme.PlaceTopLeft(artFrame.rectTransform, 57f, 42f, 134f, 174f);

            inspectorCardFace = theme.CreateImage("CardImage", inspectorPanelRoot, null, Color.white, false, true);
            inspectorCardFace.preserveAspect = true;
            HoloTheme.PlaceTopLeft(inspectorCardFace.rectTransform, 63f, 45f, 122f, 166f);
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
            HoloTheme.PlaceTopLeft(inspectorTitle.rectTransform, 12f, 212f, 224f, 26f);

            inspectorMeta = theme.CreateText("CardMeta", inspectorPanelRoot, "", 11.2f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            inspectorMeta.enableAutoSizing = true;
            inspectorMeta.fontSizeMin = 8.8f;
            inspectorMeta.fontSizeMax = 11.2f;
            HoloTheme.PlaceTopLeft(inspectorMeta.rectTransform, 12f, 239f, 224f, 18f);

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

            // 2) Point 11: Spacious Shadowverse: Worlds Beyond Style Visual Battle Log Overlay (620 x 810, cleanly right of Left Preview!)
            var logBackdropImg = theme.CreateImage("LogDrawerBackdrop", tableFrame, null,
                new Color(0.03f, 0.14f, 0.28f, 0.28f), false, true);
            HoloTheme.Stretch(logBackdropImg.rectTransform);
            logDrawerBackdrop = logBackdropImg.gameObject;
            var logDismissBtn = logBackdropImg.gameObject.AddComponent<Button>();
            logDismissBtn.transition = Selectable.Transition.None;
            logDismissBtn.onClick.AddListener(() =>
            {
                logDrawerOpen = false;
                logDrawerBackdrop.SetActive(false);
            });

            logDrawerPanel = theme.CreateFrostedPanel("FloatingLogDrawer", logDrawerBackdrop.transform, HoloTheme.GlassModalTint, true, true);
            HoloTheme.PlaceTopLeft(logDrawerPanel, 272f, 66f, 620f, 810f);

            var logAccent = theme.CreateImage("LogAccentTop", logDrawerPanel, theme.Pill, HoloTheme.SkyPrimary, true, false);
            HoloTheme.PlaceTopLeft(logAccent.rectTransform, 20f, 10f, 72f, 4f);

            logHeaderLabel = theme.CreateText("LogTitle", logDrawerPanel, HoloLoc.T("log.title"), 19.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(logHeaderLabel.rectTransform, 20f, 18f, 250f, 30f);

            var livePill = theme.CreateImage("LivePill", logDrawerPanel, theme.ButtonCapsule, HoloTheme.SkyBadgeFill, true, false);
            HoloTheme.PlaceTopLeft(livePill.rectTransform, 280f, 21f, 104f, 24f);
            logCountBadge = theme.CreateText("Count", livePill.transform, HoloLoc.T("log.live"), 11f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(logCountBadge.rectTransform, 6f, 0f, 6f, 0f);

            logCloseBtn = HoloButton.Create(theme, "CloseLogBtn", logDrawerPanel, HoloLoc.T("detail.close_esc"), HoloButtonKind.PrimarySky, 12f);
            HoloTheme.PlaceTopLeft(logCloseBtn.GetComponent<RectTransform>(), 488f, 17f, 114f, 32f);
            logCloseBtn.onClick = () =>
            {
                logDrawerOpen = false;
                logDrawerBackdrop.SetActive(false);
            };

            var logDivider = theme.CreateImage("LogHeaderDiv", logDrawerPanel, null, new Color(0.45f, 0.76f, 0.96f, 0.45f), false, false);
            HoloTheme.PlaceTopLeft(logDivider.rectTransform, 18f, 56f, 584f, 1f);

            var logViewport = HoloTheme.CreateRect("LogViewport", logDrawerPanel);
            HoloTheme.PlaceTopLeft(logViewport, 16f, 64f, 588f, 732f);
            var logMask = logViewport.gameObject.AddComponent<RectMask2D>();
            logMask.softness = new Vector2Int(0, 12);
            var vpImg = logViewport.gameObject.AddComponent<Image>();
            vpImg.color = Color.clear;
            vpImg.raycastTarget = true;

            logContentRoot = HoloTheme.CreateRect("LogContent", logViewport);
            logContentRoot.anchorMin = new Vector2(0f, 1f);
            logContentRoot.anchorMax = new Vector2(1f, 1f);
            logContentRoot.pivot = new Vector2(0.5f, 1f);
            logContentRoot.sizeDelta = Vector2.zero;

            var logVlg = logContentRoot.gameObject.AddComponent<VerticalLayoutGroup>();
            logVlg.spacing = 8f;
            logVlg.padding = new RectOffset(4, 8, 4, 16);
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
            logScrollRect.scrollSensitivity = 48f;
            logScrollRect.movementType = ScrollRect.MovementType.Clamped;
            logDrawerBackdrop.SetActive(false);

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
                logDrawerBackdrop.SetActive(logDrawerOpen);
                if (logDrawerOpen)
                {
                    renderedLogVersion = -1;
                    RefreshMatchLog();
                }
            };

            // 3) Sleek Live AI Expected Win Rate Card (docked cleanly at x=16, y=772..836 above Live Log Pill!)
            aiWinRatePanel = theme.CreateFrostedPanel("FloatingAiWinRate", tableFrame, HoloTheme.GlassHeaderTint, true, false);
            HoloTheme.PlaceTopLeft(aiWinRatePanel, 16f, 772f, 234f, 64f);

            aiWinRateTitleLabel = theme.CreateText("AiWrTitle", aiWinRatePanel, HoloLoc.T("hud.ai_win_rate"), 10.5f,
                HoloTheme.InkSecondary, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            aiWinRateTitleLabel.enableAutoSizing = true;
            aiWinRateTitleLabel.fontSizeMin = 8.8f;
            aiWinRateTitleLabel.fontSizeMax = 10.5f;
            HoloTheme.PlaceTopLeft(aiWinRateTitleLabel.rectTransform, 14f, 10f, 126f, 20f);

            aiWinRateValueLabel = theme.CreateText("AiWrVal", aiWinRatePanel, "--%", 16f,
                HoloTheme.SkyDeep, FontStyles.Bold, TextAlignmentOptions.MidlineRight, false);
            aiWinRateValueLabel.enableAutoSizing = true;
            aiWinRateValueLabel.fontSizeMin = 11f;
            aiWinRateValueLabel.fontSizeMax = 16f;
            HoloTheme.PlaceTopLeft(aiWinRateValueLabel.rectTransform, 134f, 7f, 86f, 26f);

            var trackBg = theme.CreateImage("AiWrTrack", aiWinRatePanel, theme.ButtonCapsule,
                new Color(0.82f, 0.90f, 0.96f, 0.92f), true, false);
            HoloTheme.PlaceTopLeft(trackBg.rectTransform, 14f, 40f, 206f, 12f);

            aiWinRateFillImg = theme.CreateImage("AiWrFill", trackBg.transform, theme.ButtonCapsule,
                HoloTheme.SkyPrimary, true, false);
            aiWinRateFillBar = aiWinRateFillImg.rectTransform;
            HoloTheme.PlaceTopLeft(aiWinRateFillBar, 0f, 0f, 103f, 12f);

            var midTick = theme.CreateImage("MidTick", trackBg.transform, null,
                new Color(1f, 1f, 1f, 0.85f), false, false);
            HoloTheme.PlaceTopLeft(midTick.rectTransform, 102.5f, 0f, 1.5f, 12f);
        }

        void BuildPlaymatWell()
        {
            // Widescreen Cerulean Playmat Well filling reclaimed Right Sidebar & Bottom Hand Tray space (1322 x 826)!
            playmatWell = HoloTheme.CreateRect("PlaymatWell", tableFrame);
            HoloTheme.PlaceTopLeft(playmatWell, 266f, 62f, 1322f, 826f);

            var wellShadow = theme.CreateImage("WellShadow", playmatWell, theme.PanelShadow,
                new Color(0.02f, 0.16f, 0.32f, 0.24f), true, false);
            HoloTheme.Stretch(wellShadow.rectTransform, -10f, -12f, -10f, -8f);

            // Silky smooth Hololive Stage playmat well surface (non-sliced high-res gradient + centered prism watermark!)
            var wellSurface = theme.CreateImage("WellSurface", playmatWell, theme.PlaymatWell,
                HoloTheme.PlaymatWellTint, false, true);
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
            HoloTheme.PlaceTopLeft(opponentHandLabel.rectTransform, 876f, 6f, 276f, 24f);

            playerSeatWatermark = theme.CreateText("PlayerWatermark", playmatWell, HoloLoc.T("playmat.you"), 15f,
                HoloTheme.InkSubtleOnDark, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(playerSeatWatermark.rectTransform, 168f, 758f, 180f, 24f);

            // Midline Phase Divider + Frosted Status Capsule + Round Textured End Phase Medallion (dead-center at y=388!)
            var divLine = theme.CreateImage("MidlineDivider", playmatWell, null, HoloTheme.PlaymatDivider, false, false);
            HoloTheme.PlaceTopLeft(divLine.rectTransform, 24f, 388f, 1274f, 1.5f);

            var midPill = theme.CreateImage("MidStatusPill", playmatWell, theme.ButtonCapsule,
                new Color(0.96f, 0.99f, 1f, 0.94f), true, false);
            HoloTheme.PlaceTopLeft(midPill.rectTransform, 471f, 372f, 380f, 32f);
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

            // Point 4: Sleek Midline Forced-Effect Action Banner (42px frosted capsule centered cleanly on y=388!)
            effectBannerRoot = HoloTheme.CreateRect("EffectActionBanner", playmatWell);
            HoloTheme.PlaceTopLeft(effectBannerRoot, 341f, 367f, 640f, 42f);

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
            HoloTheme.PlaceTopLeft(effectBannerCardArt.rectTransform, 10f, 4f, 24f, 34f);

            var tagBg = theme.CreateImage("ActionTagPill", effectBannerRoot, theme.ButtonCapsule,
                HoloTheme.ButtonWarmFill, true, false);
            HoloTheme.PlaceTopLeft(tagBg.rectTransform, 40f, 11f, 114f, 20f);
            effectBannerTag = theme.CreateText("Tag", tagBg.transform, HoloLoc.T("midline.action_required"), 9.5f, Color.white,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            HoloTheme.Stretch(effectBannerTag.rectTransform, 4f, 0f, 4f, 0f);

            effectBannerLabel = theme.CreateText("BannerText", effectBannerRoot, "", 12.6f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, true);
            effectBannerLabel.enableAutoSizing = true;
            effectBannerLabel.fontSizeMin = 10f;
            effectBannerLabel.fontSizeMax = 12.8f;
            effectBannerLabel.overflowMode = TextOverflowModes.Overflow;
            HoloTheme.PlaceTopLeft(effectBannerLabel.rectTransform, 162f, 3f, 468f, 36f);
            effectBannerRoot.gameObject.SetActive(false);

            // Point 3: Temporary Revealed Cheer Card Showcase (cleanly docked right of full-size Life column!)
            revealedCheerShowcase = theme.CreateFrostedPanel("RevealedCheerShowcase", playmatWell,
                HoloTheme.GlassModalTint, true, false);
            HoloTheme.PlaceTopLeft(revealedCheerShowcase, 166f, 320f, 114f, 158f);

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

            // Enlarged Symmetrical Stage Slots (112x156; 64px midline corridor at y=388 -> zero overlap with banners or Hand!)
            const float cardW = 112f, cardH = 156f;
            CreateSideStageSlots(false, 274f, 98f, cardW, cardH);
            CreateSideStageSlots(true, 502f, 672f, cardW, cardH);

            // Point 2: True full-size (112x156) resource piles + rested horizontal Holo Power (156x112) docked right beside Oshi!
            RegisterPile("opponent/Deck", "Deck", false, 86f, 92f, false, false);
            RegisterPile("opponent/Archive", "Archive", false, 86f, 294f, false, false);
            RegisterPile("opponent/Power", "Power", false, 306f, 274f, false, true);
            RegisterPile("opponent/Cheer", "Cheer", false, 1236f, 92f, false, false);
            RegisterPile("opponent/Life", "Life", false, 1236f, 294f, true, false);

            RegisterPile("own/Life", "Life", true, 86f, 502f, true, false);
            RegisterPile("own/Cheer", "Cheer", true, 86f, 702f, false, false);
            RegisterPile("own/Power", "Power", true, 1016f, 502f, false, true);
            RegisterPile("own/Archive", "Archive", true, 1236f, 502f, false, false);
            RegisterPile("own/Deck", "Deck", true, 1236f, 702f, false, false);

            // Round Textured End Phase Medallion orb (circular shadow!) docked cleanly on midline y=388
            endPhaseButton = HoloButton.CreateRound(theme, "MidlineEndPhaseOrb", playmatWell, HoloLoc.T("midline.end_main"),
                HoloButtonKind.WarmAction, 13.5f);
            HoloTheme.PlaceTopLeft(endPhaseButton.GetComponent<RectTransform>(), 1094f, 349f, 78f, 78f);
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

        void RegisterPile(string key, string title, bool own, float cx, float cy, bool isLifeZone, bool isHorizontal = false)
        {
            var view = HoloPileView.Create(theme, playmatWell, key, title, own, cx, cy, isLifeZone, isHorizontal);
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

            // Subtle floating glass count pill tucked cleanly right of own/Cheer (below player watermark, zero overlap!)
            var badgeBg = theme.CreateImage("HandCountBadge", tableFrame, theme.ButtonCapsule,
                new Color(0.06f, 0.22f, 0.38f, 0.86f), true, false);
            HoloTheme.PlaceTopLeft(badgeBg.rectTransform, 434f, 850f, 108f, 28f);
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
            archiveModalTitle.enableAutoSizing = true;
            archiveModalTitle.fontSizeMin = 14f;
            archiveModalTitle.fontSizeMax = 20f;
            HoloTheme.PlaceTopLeft(archiveModalTitle.rectTransform, 22f, 16f, 560f, 34f);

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
            dialog.sizeDelta = new Vector2(540f, 456f);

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

            rematchMainMenuBtn = HoloButton.Create(theme, "RematchMainMenuBtn", dialog, HoloLoc.T("menu.back_to_menu"), HoloButtonKind.WarmAction, 14f);
            rematchMainMenuBtn.label.enableAutoSizing = true;
            rematchMainMenuBtn.label.fontSizeMin = 10.5f;
            rematchMainMenuBtn.label.fontSizeMax = 14f;
            HoloTheme.PlaceTopLeft(rematchMainMenuBtn.GetComponent<RectTransform>(), 22f, 404f, 498f, 36f);
            rematchMainMenuBtn.onClick = OpenMainMenu;

            rematchModalBackdrop.SetActive(false);
        }

        string NextDeckSlug(string currentSlug)
        {
            var decks = GetKnownDecks();
            if (decks.Length == 0) return currentSlug;
            int idx = Array.FindIndex(decks, d => d.slug == currentSlug);
            return decks[(idx + 1 + decks.Length) % decks.Length].slug;
        }

        string DeckDisplayName(string slug)
        {
            var decks = GetKnownDecks();
            var found = Array.Find(decks, d => d.slug == slug);
            if (found != null && !string.IsNullOrEmpty(found.name)) return found.name;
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
            dismissBtn.onClick.AddListener(() => { deckModalOpen = false; ClearStaleCardHover(); uiDirty = true; });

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
            deckPlayAsHumanBtn.label.enableAutoSizing = true;
            deckPlayAsHumanBtn.label.fontSizeMin = 10f;
            deckPlayAsHumanBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(deckPlayAsHumanBtn.GetComponent<RectTransform>(), 724f, 19f, 196f, 38f);

            deckSetAsBotBtn = HoloButton.Create(theme, "SetBotDeckBtn", banner.transform, "Set as opponent", HoloButtonKind.Neutral, 13.5f);
            deckSetAsBotBtn.label.enableAutoSizing = true;
            deckSetAsBotBtn.label.fontSizeMin = 10f;
            deckSetAsBotBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(deckSetAsBotBtn.GetComponent<RectTransform>(), 930f, 19f, 196f, 38f);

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
            reconnectButton.onClick = () =>
            {
                if (mainMenuOpen) OpenDeckCatalogPipe();
                else Connect(seed);
            };
        }

        void RefreshAllUI()
        {
            RefreshHeader();

            if (!string.IsNullOrEmpty(fault))
            {
                statusBannerModal.SetActive(true);
                statusBannerText.text = HoloLoc.T("status.cannot_open") + "\n<size=14><color=#486989>" + fault + "</color></size>";
                reconnectButton.gameObject.SetActive(true);
                if (mainMenuRoot != null) mainMenuRoot.SetActive(false);
                rematchModalBackdrop.SetActive(false);
                deckModalBackdrop.SetActive(false);
                searchModalBackdrop.SetActive(false);
                if (cardDetailModalBackdrop != null) cardDetailModalBackdrop.SetActive(false);
                return;
            }

            if (mainMenuOpen)
            {
                if (matchTableLayer != null) matchTableLayer.gameObject.SetActive(false);
                bool loadingDecks = GetKnownDecks().Length == 0 && busy;
                statusBannerModal.SetActive(loadingDecks);
                if (loadingDecks)
                {
                    statusBannerText.text = HoloLoc.T("menu.loading_decks");
                    reconnectButton.gameObject.SetActive(false);
                }
                rematchModalBackdrop.SetActive(false);
                searchModalBackdrop.SetActive(false);
                if (archiveModalBackdrop != null) archiveModalBackdrop.SetActive(false);
                if (cheerTransferBackdrop != null) cheerTransferBackdrop.SetActive(false);
                RefreshMainMenu();
                RefreshDeckListModal();
                RefreshCardDetailModal();
                RefreshInspectorIfChanged(true);
                return;
            }

            if (mainMenuRoot != null) mainMenuRoot.SetActive(false);
            if (matchTableLayer != null) matchTableLayer.gameObject.SetActive(true);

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
            RefreshAiWinRateHud();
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

        void RefreshAiWinRateHud()
        {
            if (aiWinRatePanel == null || state == null) return;
            float wr = state.aiWinRate;
            if (Mathf.Approximately(wr, lastShownAiWinRate)) return;
            lastShownAiWinRate = wr;

            if (aiWinRateTitleLabel != null)
                aiWinRateTitleLabel.text = HoloLoc.T("hud.ai_win_rate");

            if (wr < 0f)
            {
                if (aiWinRateValueLabel != null)
                {
                    aiWinRateValueLabel.text = "--%";
                    aiWinRateValueLabel.color = HoloTheme.InkMuted;
                }
                if (aiWinRateFillBar != null) HoloTheme.PlaceTopLeft(aiWinRateFillBar, 0f, 0f, 103f, 12f);
                if (aiWinRateFillImg != null) aiWinRateFillImg.color = new Color(0.62f, 0.78f, 0.90f, 0.85f);
                return;
            }

            float clamped = Mathf.Clamp(wr, 0f, 100f);
            int pct = Mathf.RoundToInt(clamped);
            Color meterCol = clamped >= 60f ? HoloTheme.Hex("#E11D48")
                : (clamped <= 40f ? HoloTheme.Hex("#059669") : HoloTheme.SkyPrimary);
            if (aiWinRateValueLabel != null)
            {
                aiWinRateValueLabel.text = HoloLoc.F("hud.ai_win_fmt", pct);
                aiWinRateValueLabel.color = clamped >= 60f ? HoloTheme.Hex("#BE123C")
                    : (clamped <= 40f ? HoloTheme.Hex("#047857") : HoloTheme.SkyDeep);
            }
            if (aiWinRateFillBar != null)
            {
                float fillW = clamped <= 0.5f ? 0f : Mathf.Clamp(206f * (clamped / 100f), 10f, 206f);
                HoloTheme.PlaceTopLeft(aiWinRateFillBar, 0f, 0f, fillW, 12f);
            }
            if (aiWinRateFillImg != null) aiWinRateFillImg.color = meterCol;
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
                    HoloTheme.PlaceTopLeft(headerTurnCapsule, 1276f - w, 13f, w, 38f);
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
                if (maxHp <= 0 && slot != null && !hidden && !string.IsNullOrEmpty(slot.number))
                {
                    CardInfo hpFallback;
                    if (catalog.TryGetValue(slot.number, out hpFallback) && hpFallback.hp > 0)
                        maxHp = hpFallback.hp;
                }
                int remHp = slot != null ? Mathf.Max(0, maxHp - slot.damage) : 0;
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

            // Keep normal-play hand tucked cleanly at y=832 so un-hovered Hand cards NEVER cover own/Back HP bars!
            if (handDockRoot != null)
            {
                float dockY = (state.turn == 0 && !state.gameOver) ? 802f : 832f;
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
                var costs = art.cost ?? new CostInfo[0];
                int totalIcons = costs.Sum(c => c.amount);
                float artIconStartX = totalIcons == 0 ? 192f : (214f - Mathf.Min(4, totalIcons) * 16f);
                float artTitleW = Mathf.Clamp(artIconStartX - 18f, 126f, 174f);
                var titleTxt = theme.CreateText("ArtTitle", cardBg.transform,
                    artTitleRich, 12.6f, HoloTheme.InkPrimary,
                    FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                titleTxt.enableAutoSizing = true;
                titleTxt.fontSizeMin = 9.2f;
                titleTxt.fontSizeMax = 12.6f;
                HoloTheme.PlaceTopLeft(titleTxt.rectTransform, 12f, 4f, artTitleW, 20f);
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

        static Color LogBadgeColor(string kind, string side)
        {
            switch (kind)
            {
                case "attack":
                case "effect_damage":
                case "member_down":
                    return HoloTheme.Hex("#E11D48");
                case "member_bloomed":
                    return HoloTheme.Hex("#0284C7");
                case "oshi_skill_used":
                    return HoloTheme.Hex("#7C3AED");
                case "support_attached":
                case "effect_started":
                    return HoloTheme.Hex("#D97706");
                case "hp_healed":
                    return HoloTheme.Hex("#059669");
                case "cheer_attached":
                case "effect_cheer":
                case "life_attached":
                    return HoloTheme.Hex("#0EA5E9");
                default:
                    return side == "opponent" ? HoloTheme.Hex("#BE123C") : HoloTheme.SkyDeep;
            }
        }

        void RefreshMatchLog()
        {
            var lines = state.log ?? new string[0];
            var entries = state.logEntries;
            int totalCount = (entries != null && entries.Length > 0) ? entries.Length : lines.Length;
            if (renderedLogVersion == state.version && renderedLogLength == totalCount) return;
            renderedLogVersion = state.version;
            renderedLogLength = totalCount;

            if (logCloseBtn != null) logCloseBtn.SetText(HoloLoc.T("detail.close_esc"));
            logCountBadge.text = HoloLoc.F("log.events", totalCount);
            if (logTogglePillBtn != null)
            {
                string latest = (entries != null && entries.Length > 0)
                    ? entries[entries.Length - 1].detail
                    : (lines.Length > 0 ? lines[lines.Length - 1] : HoloLoc.T("log.opening"));
                latest = (latest ?? "").TrimEnd('。', '.', ' ');
                logTogglePillBtn.SetText("<color=#22C55E>●</color> " + latest);
            }

            for (int i = logContentRoot.childCount - 1; i >= 0; i--)
            {
                var ch = logContentRoot.GetChild(i);
                ch.SetParent(null, false);
                Destroy(ch.gameObject);
            }

            if (entries != null && entries.Length > 0)
            {
                int lastTurn = -999;
                string lastTurnOwner = "";

                for (int i = 0; i < entries.Length; i++)
                {
                    var e = entries[i];
                    bool isOwn = e.side == "own";
                    bool isOpp = e.side == "opponent";

                    // Shadowverse: Worlds Beyond style Turn Section Divider Header!
                    if (e.turn != lastTurn || (e.turn > 0 && e.turnOwner != lastTurnOwner))
                    {
                        lastTurn = e.turn;
                        lastTurnOwner = e.turnOwner ?? "";
                        bool ownTurn = lastTurnOwner == "own";
                        Color hdrFill = e.turn == 0
                            ? new Color(0.84f, 0.92f, 0.98f, 0.92f)
                            : (ownTurn ? new Color(0.055f, 0.647f, 0.914f, 0.22f) : new Color(0.94f, 0.34f, 0.45f, 0.18f));
                        Color hdrTxtCol = e.turn == 0
                            ? HoloTheme.InkSecondary
                            : (ownTurn ? HoloTheme.SkyDeep : HoloTheme.Hex("#BE123C"));

                        var hdr = theme.CreateImage("TurnHdr_" + i, logContentRoot, theme.ButtonCapsule, hdrFill, true, false);
                        var hdrLe = hdr.gameObject.AddComponent<LayoutElement>();
                        hdrLe.minHeight = 26f;
                        hdrLe.preferredHeight = 26f;

                        string turnLbl = e.turn == 0
                            ? HoloLoc.T("header.opening_setup")
                            : HoloLoc.F("header.turn_active", e.turn, ownTurn ? state.humanName : state.botName);
                        var hdrTxt = theme.CreateText("Txt", hdr.transform, turnLbl, 12f, hdrTxtCol,
                            FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
                        HoloTheme.Stretch(hdrTxt.rectTransform, 14f, 0f, 14f, 0f);
                    }

                    // Frosted visual Event Card with Card Thumbnail + Action Badge + Optional Combat Target!
                    Color cardFill = isOwn
                        ? new Color(0.96f, 0.992f, 1f, 0.94f)
                        : (isOpp ? new Color(1f, 0.965f, 0.975f, 0.94f) : new Color(0.97f, 0.985f, 1f, 0.90f));
                    Color cardRimCol = isOwn
                        ? new Color(0.45f, 0.78f, 0.96f, 0.55f)
                        : (isOpp ? new Color(0.94f, 0.56f, 0.66f, 0.52f) : new Color(0.65f, 0.80f, 0.92f, 0.45f));

                    var card = theme.CreateImage("LogEntry_" + i, logContentRoot, theme.RoundedBox, cardFill, true, true);
                    var rim = theme.CreateImage("Rim", card.transform, theme.RoundedOutline, cardRimCol, true, false);
                    HoloTheme.Stretch(rim.rectTransform);
                    rim.gameObject.AddComponent<LayoutElement>().ignoreLayout = true;

                    var hlg = card.gameObject.AddComponent<HorizontalLayoutGroup>();
                    hlg.spacing = 10f;
                    hlg.padding = new RectOffset(8, 10, 7, 7);
                    hlg.childAlignment = TextAnchor.MiddleLeft;
                    hlg.childControlWidth = true;
                    hlg.childControlHeight = true;
                    hlg.childForceExpandWidth = false;
                    hlg.childForceExpandHeight = false;

                    // Left actor color strip
                    var strip = theme.CreateImage("Strip", card.transform, theme.Pill, LogBadgeColor(e.kind, e.side), true, false);
                    var stripLe = strip.gameObject.AddComponent<LayoutElement>();
                    stripLe.minWidth = 4f;
                    stripLe.preferredWidth = 4f;
                    stripLe.minHeight = 44f;
                    stripLe.flexibleHeight = 1f;

                    // Primary card art thumbnail (clickable to open Card Detail Modal!)
                    Sprite primarySp = !string.IsNullOrEmpty(e.cardNumber) ? CardSprite(e.cardNumber) : null;
                    if (primarySp != null)
                    {
                        var thumbRt = HoloTheme.CreateRect("Thumb", card.transform);
                        var thumbLe = thumbRt.gameObject.AddComponent<LayoutElement>();
                        thumbLe.minWidth = 38f;
                        thumbLe.preferredWidth = 38f;
                        thumbLe.minHeight = 53f;
                        thumbLe.preferredHeight = 53f;
                        var thumbImg = theme.CreateImage("Art", thumbRt, primarySp, Color.white, false, false);
                        thumbImg.preserveAspect = true;
                        HoloTheme.Stretch(thumbImg.rectTransform);

                        string cidCopy = e.cardNumber;
                        var relay = card.gameObject.AddComponent<HoloPointerRelay>();
                        relay.onEnter = () => MarkCardHoverEnter(cidCopy);
                        relay.onExit = () => MarkCardHoverExit();
                        relay.onClick = pev =>
                        {
                            if (pev == null || pev.button == PointerEventData.InputButton.Left || pev.button == PointerEventData.InputButton.Right)
                                OpenCardDetailModal("", cidCopy);
                        };
                    }

                    // Middle structured text column (Badge + Title + Detail)
                    var col = HoloTheme.CreateRect("Body", card.transform);
                    var colLe = col.gameObject.AddComponent<LayoutElement>();
                    colLe.flexibleWidth = 1f;
                    var colVlg = col.gameObject.AddComponent<VerticalLayoutGroup>();
                    colVlg.spacing = 3f;
                    colVlg.childControlWidth = true;
                    colVlg.childControlHeight = true;
                    colVlg.childForceExpandWidth = true;
                    colVlg.childForceExpandHeight = false;

                    string badgeHex = ColorUtility.ToHtmlStringRGB(LogBadgeColor(e.kind, e.side));
                    string topRich = "<b><color=#" + badgeHex + ">[" + e.badge + "]</color></b>  " +
                        "<b>" + (string.IsNullOrEmpty(e.title) ? (isOwn ? state.humanName : state.botName) : e.title) + "</b>" +
                        (e.damage > 0 && (e.kind == "attack" || e.kind == "effect_damage")
                            ? ("  <b><color=#E11D48>−" + e.damage + " HP</color></b>")
                            : (e.damage > 0 && e.kind == "hp_healed" ? ("  <b><color=#059669>+" + e.damage + " HP</color></b>") : ""));
                    var topTxt = theme.CreateText("Top", col, topRich, 12.5f, HoloTheme.InkPrimary,
                        FontStyles.Normal, TextAlignmentOptions.MidlineLeft, true);

                    var detTxt = theme.CreateText("Detail", col, e.detail, 11.8f, HoloTheme.InkSecondary,
                        FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
                    detTxt.lineSpacing = 3f;

                    // Optional target thumbnail on Attacks (Attacker -> Defender!)
                    Sprite targetSp = !string.IsNullOrEmpty(e.targetCardNumber) ? CardSprite(e.targetCardNumber) : null;
                    if (targetSp != null)
                    {
                        var arrTxt = theme.CreateText("Arrow", card.transform, "→", 15f, HoloTheme.Hex("#E11D48"),
                            FontStyles.Bold, TextAlignmentOptions.Center, false);
                        var arrLe = arrTxt.gameObject.AddComponent<LayoutElement>();
                        arrLe.minWidth = 18f;
                        arrLe.preferredWidth = 18f;

                        var tRt = HoloTheme.CreateRect("TargetThumb", card.transform);
                        var tLe = tRt.gameObject.AddComponent<LayoutElement>();
                        tLe.minWidth = 38f;
                        tLe.preferredWidth = 38f;
                        tLe.minHeight = 53f;
                        tLe.preferredHeight = 53f;
                        var tImg = theme.CreateImage("Art", tRt, targetSp, Color.white, false, true);
                        tImg.preserveAspect = true;
                        HoloTheme.Stretch(tImg.rectTransform);
                        string tgtCid = e.targetCardNumber;
                        var tRelay = tImg.gameObject.AddComponent<HoloPointerRelay>();
                        tRelay.onEnter = () => MarkCardHoverEnter(tgtCid);
                        tRelay.onExit = () => MarkCardHoverExit();
                        tRelay.onClick = pev =>
                        {
                            if (pev == null || pev.button == PointerEventData.InputButton.Left || pev.button == PointerEventData.InputButton.Right)
                                OpenCardDetailModal("", tgtCid);
                        };
                    }
                }
            }
            else
            {
                for (int i = 0; i < lines.Length; i++)
                {
                    var txt = theme.CreateText("Line_" + i, logContentRoot, lines[i], 12.2f,
                        HoloTheme.InkPrimary, FontStyles.Normal, TextAlignmentOptions.TopLeft, true);
                }
            }

            Canvas.ForceUpdateCanvases();
            LayoutRebuilder.ForceRebuildLayoutImmediate(logContentRoot);
            if (logScrollRect != null) logScrollRect.verticalNormalizedPosition = 0f;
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
            var decks = GetKnownDecks();
            bool show = deckModalOpen && decks.Length > 0;
            deckModalBackdrop.SetActive(show);
            if (!show)
            {
                if (wasOpen) ClearStaleCardHover();
                return;
            }
            var deckBgImg = deckModalBackdrop.GetComponent<Image>();
            if (deckBgImg != null)
                deckBgImg.color = mainMenuOpen ? new Color(0f, 0f, 0f, 0.01f) : new Color(0.04f, 0.16f, 0.30f, 0.42f);

            if (string.IsNullOrEmpty(activeViewedDeckSlug) ||
                Array.Find(decks, d => d.slug == activeViewedDeckSlug) == null)
            {
                activeViewedDeckSlug = (!mainMenuOpen && state != null && !string.IsNullOrEmpty(state.humanDeck))
                    ? state.humanDeck : (!string.IsNullOrEmpty(humanDeckSlug) ? humanDeckSlug : decks[0].slug);
            }

            string curHuman = (!mainMenuOpen && state != null && !string.IsNullOrEmpty(state.humanDeck)) ? state.humanDeck : humanDeckSlug;
            string curBot = (!mainMenuOpen && state != null && !string.IsNullOrEmpty(state.botDeck)) ? state.botDeck : botDeckSlug;
            string modalKey = HoloLoc.Code + "|" + mainMenuOpen + "|" + activeViewedDeckSlug + "|" + curHuman + "|" + curBot + "|" + decks.Length;
            if (modalKey == renderedDeckModalKey) return;
            renderedDeckModalKey = modalKey;

            for (int i = deckTabsRoot.childCount - 1; i >= 0; i--)
                Destroy(deckTabsRoot.GetChild(i).gameObject);

            foreach (var deck in decks)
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

            DeckInfo selected = Array.Find(decks, d => d.slug == activeViewedDeckSlug) ?? decks[0];
            deckOshiPreview.sprite = CardSprite(selected.oshi);
            var oshiHover = deckOshiPreview.gameObject.GetComponent<HoloPointerRelay>() ?? deckOshiPreview.gameObject.AddComponent<HoloPointerRelay>();
            string oshiIdCopy = selected.oshi;
            oshiHover.onEnter = () => MarkCardHoverEnter(oshiIdCopy);
            oshiHover.onExit = () => MarkCardHoverExit();
            oshiHover.onClick = pev =>
            {
                if (pev == null || pev.button == PointerEventData.InputButton.Left || pev.button == PointerEventData.InputButton.Right)
                    OpenCardDetailModal("", oshiIdCopy);
            };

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

            if (deckModalCloseBtn != null)
                deckModalCloseBtn.SetText(HoloLoc.T(mainMenuOpen ? "menu.back" : "detail.close_esc"));

            string capturedSlug = selected.slug;
            if (mainMenuOpen)
            {
                deckPlayAsHumanBtn.SetText(HoloLoc.T(capturedSlug == curHuman ? "decks.selected_your_deck" : "decks.select_your_deck"));
                deckPlayAsHumanBtn.onClick = () =>
                {
                    humanDeckSlug = capturedSlug;
                    deckModalOpen = false;
                    menuPage = MenuPage.DeckSelect;
                    renderedMainMenuKey = "";
                    ClearStaleCardHover();
                    uiDirty = true;
                };
                deckSetAsBotBtn.SetText(HoloLoc.T(capturedSlug == curBot ? "decks.selected_opp_deck" : "decks.select_opp_deck"));
                deckSetAsBotBtn.onClick = () =>
                {
                    botDeckSlug = capturedSlug;
                    deckModalOpen = false;
                    menuPage = MenuPage.DeckSelect;
                    renderedMainMenuKey = "";
                    ClearStaleCardHover();
                    uiDirty = true;
                };
            }
            else
            {
                deckPlayAsHumanBtn.SetText(HoloLoc.T(capturedSlug == curHuman ? "decks.playing_this" : "decks.play_this"));
                deckPlayAsHumanBtn.onClick = () =>
                {
                    humanDeckSlug = capturedSlug;
                    deckModalOpen = false;
                    Connect(GenerateFreshSeed());
                };
                deckSetAsBotBtn.SetText(HoloLoc.T(capturedSlug == curBot ? "decks.current_opp" : "decks.set_opp"));
                deckSetAsBotBtn.onClick = () =>
                {
                    botDeckSlug = capturedSlug;
                    deckModalOpen = false;
                    Connect(GenerateFreshSeed());
                };
            }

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
