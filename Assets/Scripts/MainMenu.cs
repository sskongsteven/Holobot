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
        enum MenuPage
        {
            Home,
            DeckSelect,
        }

        // Multi-page Menu state
        bool mainMenuOpen = true;
        MenuPage menuPage = MenuPage.Home;
        DeckInfo[] availableDecks = new DeckInfo[0];
        string renderedMainMenuKey = "";

        int sessionWins, sessionLosses;
        int lastRecordedGameOverSeed = -1;
        int lastRecordedGameOverTurn = -1;

        // Root & Sub-pages
        GameObject mainMenuRoot;
        GameObject homePageRoot;
        GameObject deckSelectPageRoot;

        // Page 1: Clean Home / Title Screen widgets
        RectTransform homeCardRt;
        TextMeshProUGUI homeSubtitleLabel;
        HoloButton homeStartBtn;
        HoloButton homeResumeBtn;
        HoloButton homeViewDecksBtn;
        readonly List<HoloButton> homeLangButtons = new List<HoloButton>();
        TextMeshProUGUI homeSessionLabel;

        // Page 2: Clean Deck Selection Page widgets
        HoloButton deckSelBackBtn;
        TextMeshProUGUI deckSelTitleLabel;
        TextMeshProUGUI deckSelSubLabel;
        HoloButton deckSelViewDecksBtn;

        TextMeshProUGUI deckSelHumanTag;
        TextMeshProUGUI deckSelHumanName;
        readonly List<Image> deckSelHumanColors = new List<Image>();
        HoloButton deckSelHumanInspectBtn;
        HoloButton deckSelHumanRandomBtn;
        RectTransform deckSelHumanGrid;

        TextMeshProUGUI deckSelBotTag;
        TextMeshProUGUI deckSelBotName;
        readonly List<Image> deckSelBotColors = new List<Image>();
        HoloButton deckSelBotInspectBtn;
        HoloButton deckSelBotRandomBtn;
        RectTransform deckSelBotGrid;

        TextMeshProUGUI deckSelMatchupLabel;
        HoloButton deckSelSwapBtn;
        HoloButton deckSelAiToggleBtn;
        HoloButton deckSelSpeedToggleBtn;
        HoloButton deckSelStartBtn;

        static int GenerateFreshSeed()
        {
            int s = Guid.NewGuid().GetHashCode() & 0x7FFFFFFF;
            return s == 0 ? 1 : s;
        }

        DeckInfo[] GetKnownDecks()
        {
            if (availableDecks != null && availableDecks.Length > 0) return availableDecks;
            if (state != null && state.decks != null && state.decks.Length > 0) return state.decks;
            return new DeckInfo[0];
        }

        void OpenMainMenu()
        {
            OpenMainMenu(false);
        }

        void OpenMainMenu(bool jumpToDeckSelect)
        {
            CloseContextMenu();
            CloseCardDetailModal();
            CancelTargetMode();
            DisarmEndPhase();
            StopHandDrag();
            confirmReset = false;
            deckModalOpen = false;
            archive = "";
            logDrawerOpen = false;
            if (logDrawerPanel != null) logDrawerPanel.gameObject.SetActive(false);
            mainMenuOpen = true;
            menuPage = jumpToDeckSelect ? MenuPage.DeckSelect : MenuPage.Home;
            renderedMainMenuKey = "";
            ClearStaleCardHover();
            uiDirty = true;
        }

        void StartMatchFromMenu()
        {
            int nextSeed = GenerateFreshSeed();
            mainMenuOpen = false;
            deckModalOpen = false;
            confirmReset = false;
            Connect(nextSeed);
        }

        void RecordSessionResultIfNeeded(TableState next)
        {
            if (next == null || !next.gameOver) return;
            if (lastRecordedGameOverSeed == next.seed && lastRecordedGameOverTurn == next.turn) return;
            lastRecordedGameOverSeed = next.seed;
            lastRecordedGameOverTurn = next.turn;

            string res = next.result ?? "";
            if (!string.IsNullOrEmpty(next.humanName) && res.StartsWith(next.humanName, StringComparison.Ordinal))
                sessionWins++;
            else
                sessionLosses++;
            renderedMainMenuKey = "";
        }

        void BuildMainMenu()
        {
            var rootRt = HoloTheme.CreateRect("MainMenuPages", tableFrame);
            HoloTheme.Stretch(rootRt);
            mainMenuRoot = rootRt.gameObject;

            BuildHomePage(rootRt);
            BuildDeckSelectPage(rootRt);
        }

        // =========================================================================
        // PAGE 1: CLEAN HOME / TITLE SCREEN (Spacious, Zero Clutter)
        // =========================================================================
        void BuildHomePage(RectTransform parent)
        {
            var pageRt = HoloTheme.CreateRect("HomePage", parent);
            HoloTheme.Stretch(pageRt);
            homePageRoot = pageRt.gameObject;

            // Centered sculpted frosted card with generous breathing room
            homeCardRt = theme.CreateFrostedPanel("HomeCard", pageRt, HoloTheme.GlassModalTint, true, true);
            homeCardRt.anchorMin = new Vector2(0.5f, 0.5f);
            homeCardRt.anchorMax = new Vector2(0.5f, 0.5f);
            homeCardRt.pivot = new Vector2(0.5f, 0.5f);
            homeCardRt.sizeDelta = new Vector2(540f, 520f);

            var topBar = theme.CreateImage("TopAccent", homeCardRt, null,
                new Color(HoloTheme.SkyPrimary.r, HoloTheme.SkyPrimary.g, HoloTheme.SkyPrimary.b, 0.85f), false, false);
            HoloTheme.PlaceTopLeft(topBar.rectTransform, 44f, 12f, 452f, 3.5f);

            // Clean Logo + Title + Subtitle
            var logo = theme.CreateImage("Logo", homeCardRt, theme.LogoMark, Color.white, false, false);
            HoloTheme.PlaceTopLeft(logo.rectTransform, 146f, 44f, 48f, 48f);

            var title = theme.CreateText("BrandTitle", homeCardRt, "Holobot", 44f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            HoloTheme.PlaceTopLeft(title.rectTransform, 206f, 36f, 240f, 62f);

            homeSubtitleLabel = theme.CreateText("Subtitle", homeCardRt, HoloLoc.T("menu.subtitle"), 14f, HoloTheme.SkyDeep,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            homeSubtitleLabel.enableAutoSizing = true;
            homeSubtitleLabel.fontSizeMin = 11f;
            homeSubtitleLabel.fontSizeMax = 14f;
            HoloTheme.PlaceTopLeft(homeSubtitleLabel.rectTransform, 36f, 102f, 468f, 26f);

            // Clean Vertical Action Stack
            homeStartBtn = HoloButton.Create(theme, "HomeStartBtn", homeCardRt, HoloLoc.T("menu.start_match"), HoloButtonKind.PrimarySky, 19f);
            homeStartBtn.label.enableAutoSizing = true;
            homeStartBtn.label.fontSizeMin = 14f;
            homeStartBtn.label.fontSizeMax = 19f;
            homeStartBtn.onClick = () =>
            {
                menuPage = MenuPage.DeckSelect;
                renderedMainMenuKey = "";
                uiDirty = true;
            };

            homeResumeBtn = HoloButton.Create(theme, "HomeResumeBtn", homeCardRt, HoloLoc.T("menu.resume_match"), HoloButtonKind.SelectedSky, 16f);
            homeResumeBtn.label.enableAutoSizing = true;
            homeResumeBtn.label.fontSizeMin = 12.5f;
            homeResumeBtn.label.fontSizeMax = 16f;
            homeResumeBtn.onClick = () =>
            {
                mainMenuOpen = false;
                uiDirty = true;
            };

            homeViewDecksBtn = HoloButton.Create(theme, "HomeViewDecksBtn", homeCardRt, HoloLoc.F("menu.view_all_decks", 6), HoloButtonKind.Neutral, 16.5f);
            homeViewDecksBtn.label.enableAutoSizing = true;
            homeViewDecksBtn.label.fontSizeMin = 13f;
            homeViewDecksBtn.label.fontSizeMax = 16.5f;
            homeViewDecksBtn.onClick = () =>
            {
                activeViewedDeckSlug = humanDeckSlug;
                deckModalOpen = true;
                renderedDeckModalKey = "";
                uiDirty = true;
            };

            // Subtle Language Segmented Row at bottom of card
            var langDivider = theme.CreateImage("LangDivider", homeCardRt, null, new Color(0.55f, 0.78f, 0.94f, 0.45f), false, false);
            langDivider.name = "HomeLangDivider";
            HoloTheme.PlaceTopLeft(langDivider.rectTransform, 64f, 408f, 412f, 1.2f);

            homeLangButtons.Clear();
            for (int i = 0; i < 3; i++)
            {
                HoloLanguage lOpt = (HoloLanguage)i;
                var lBtn = HoloButton.Create(theme, "HomeLang_" + lOpt, homeCardRt,
                    HoloLoc.LanguageDisplayName(lOpt),
                    HoloLoc.Current == lOpt ? HoloButtonKind.PrimarySky : HoloButtonKind.Subtle, 13f);
                lBtn.label.enableAutoSizing = true;
                lBtn.label.fontSizeMin = 10.5f;
                lBtn.label.fontSizeMax = 13f;
                lBtn.onClick = () => SetLanguage(lOpt);
                homeLangButtons.Add(lBtn);
            }

            homeSessionLabel = theme.CreateText("HomeSession", homeCardRt, "", 12f, HoloTheme.InkSecondary,
                FontStyles.Bold, TextAlignmentOptions.Center, false);
            homeSessionLabel.gameObject.SetActive(false);
        }

        // =========================================================================
        // PAGE 2: CLEAN DECK SELECTION PAGE (Visual, Uncluttered, 2-Column Picker)
        // =========================================================================
        void BuildDeckSelectPage(RectTransform parent)
        {
            var pageRt = HoloTheme.CreateRect("DeckSelectPage", parent);
            HoloTheme.Stretch(pageRt);
            deckSelectPageRoot = pageRt.gameObject;

            // Top Header Capsule (Back button + Clear Title + View All Decks)
            var topHeader = theme.CreateFrostedPanel("DeckSelHeader", pageRt, HoloTheme.GlassHeaderTint);
            HoloTheme.PlaceTopLeft(topHeader, 56f, 20f, 1488f, 56f);

            deckSelBackBtn = HoloButton.Create(theme, "DeckSelBackBtn", topHeader, HoloLoc.T("menu.back"), HoloButtonKind.Neutral, 14f);
            deckSelBackBtn.label.enableAutoSizing = true;
            deckSelBackBtn.label.fontSizeMin = 11f;
            deckSelBackBtn.label.fontSizeMax = 14f;
            HoloTheme.PlaceTopLeft(deckSelBackBtn.GetComponent<RectTransform>(), 12f, 10f, 118f, 36f);
            deckSelBackBtn.onClick = () =>
            {
                menuPage = MenuPage.Home;
                renderedMainMenuKey = "";
                uiDirty = true;
            };

            deckSelTitleLabel = theme.CreateText("DeckSelTitle", topHeader, HoloLoc.T("menu.choose_decks_title"), 20.5f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            deckSelTitleLabel.enableAutoSizing = true;
            deckSelTitleLabel.fontSizeMin = 14f;
            deckSelTitleLabel.fontSizeMax = 20.5f;
            HoloTheme.PlaceTopLeft(deckSelTitleLabel.rectTransform, 152f, 1f, 340f, 34f);

            deckSelSubLabel = theme.CreateText("DeckSelSub", topHeader, HoloLoc.T("menu.choose_decks_sub"), 12.2f, HoloTheme.InkSecondary,
                FontStyles.Normal, TextAlignmentOptions.MidlineLeft, false);
            deckSelSubLabel.enableAutoSizing = true;
            deckSelSubLabel.fontSizeMin = 10f;
            deckSelSubLabel.fontSizeMax = 12.2f;
            HoloTheme.PlaceTopLeft(deckSelSubLabel.rectTransform, 152f, 34f, 880f, 20f);

            deckSelViewDecksBtn = HoloButton.Create(theme, "DeckSelViewBtn", topHeader, HoloLoc.F("menu.view_all_decks", 6), HoloButtonKind.SelectedSky, 13.2f);
            deckSelViewDecksBtn.label.enableAutoSizing = true;
            deckSelViewDecksBtn.label.fontSizeMin = 10.5f;
            deckSelViewDecksBtn.label.fontSizeMax = 13.2f;
            HoloTheme.PlaceTopLeft(deckSelViewDecksBtn.GetComponent<RectTransform>(), 1272f, 10f, 202f, 36f);
            deckSelViewDecksBtn.onClick = () =>
            {
                activeViewedDeckSlug = humanDeckSlug;
                deckModalOpen = true;
                renderedDeckModalKey = "";
                uiDirty = true;
            };

            // Two Spacious Deck Picker Columns (Left = Your Deck, Right = Opponent Deck)
            BuildDeckSelectColumn(pageRt, true, 56f);
            BuildDeckSelectColumn(pageRt, false, 818f);

            // Clean Bottom Launch Bar
            var launchBar = theme.CreateFrostedPanel("DeckSelLaunchBar", pageRt, HoloTheme.GlassModalTint, true, true);
            HoloTheme.PlaceTopLeft(launchBar, 56f, 780f, 1488f, 84f);

            deckSelMatchupLabel = theme.CreateText("MatchupSummary", launchBar, "FUWAMOCO  vs  IRyS", 19f, HoloTheme.InkPrimary,
                FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            deckSelMatchupLabel.enableAutoSizing = true;
            deckSelMatchupLabel.fontSizeMin = 13f;
            deckSelMatchupLabel.fontSizeMax = 19f;
            HoloTheme.PlaceTopLeft(deckSelMatchupLabel.rectTransform, 26f, 22f, 520f, 40f);

            deckSelSwapBtn = HoloButton.Create(theme, "DeckSelSwapBtn", launchBar, HoloLoc.T("menu.swap_matchup"), HoloButtonKind.Neutral, 13.5f);
            deckSelSwapBtn.label.enableAutoSizing = true;
            deckSelSwapBtn.label.fontSizeMin = 10.5f;
            deckSelSwapBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(deckSelSwapBtn.GetComponent<RectTransform>(), 568f, 21f, 152f, 42f);
            deckSelSwapBtn.onClick = () =>
            {
                string tmp = humanDeckSlug;
                humanDeckSlug = botDeckSlug;
                botDeckSlug = tmp;
                renderedMainMenuKey = "";
                uiDirty = true;
            };

            deckSelAiToggleBtn = HoloButton.Create(theme, "DeckSelAiBtn", launchBar, "AI: PPO-v2", HoloButtonKind.Neutral, 13.5f);
            deckSelAiToggleBtn.label.enableAutoSizing = true;
            deckSelAiToggleBtn.label.fontSizeMin = 10.5f;
            deckSelAiToggleBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(deckSelAiToggleBtn.GetComponent<RectTransform>(), 736f, 21f, 174f, 42f);
            deckSelAiToggleBtn.onClick = () =>
            {
                botPolicy = botPolicy == "ppo_v2" ? "heuristic" : "ppo_v2";
                renderedMainMenuKey = "";
                uiDirty = true;
            };

            deckSelSpeedToggleBtn = HoloButton.Create(theme, "DeckSelSpeedBtn", launchBar, HoloLoc.T("header.speed_1x"), HoloButtonKind.Neutral, 13.5f);
            deckSelSpeedToggleBtn.label.enableAutoSizing = true;
            deckSelSpeedToggleBtn.label.fontSizeMin = 10.5f;
            deckSelSpeedToggleBtn.label.fontSizeMax = 13.5f;
            HoloTheme.PlaceTopLeft(deckSelSpeedToggleBtn.GetComponent<RectTransform>(), 926f, 21f, 148f, 42f);
            deckSelSpeedToggleBtn.onClick = () =>
            {
                botSpeedMode = (botSpeedMode + 1) % 3;
                renderedMainMenuKey = "";
                uiDirty = true;
            };

            deckSelStartBtn = HoloButton.Create(theme, "DeckSelStartBtn", launchBar, HoloLoc.T("menu.launch_match"), HoloButtonKind.PrimarySky, 19f);
            deckSelStartBtn.label.enableAutoSizing = true;
            deckSelStartBtn.label.fontSizeMin = 14f;
            deckSelStartBtn.label.fontSizeMax = 19f;
            HoloTheme.PlaceTopLeft(deckSelStartBtn.GetComponent<RectTransform>(), 1192f, 15f, 274f, 54f);
            deckSelStartBtn.onClick = StartMatchFromMenu;

            deckSelectPageRoot.SetActive(false);
        }

        void BuildDeckSelectColumn(RectTransform parent, bool isHuman, float xPos)
        {
            var colCard = theme.CreateFrostedPanel(isHuman ? "YourDeckCol" : "OppDeckCol", parent, HoloTheme.GlassModalTint, true, true);
            HoloTheme.PlaceTopLeft(colCard, xPos, 92f, 726f, 672f);

            Color accent = isHuman ? HoloTheme.SkyPrimary : HoloTheme.Hex("#E11D48");
            Color tagBg = isHuman ? HoloTheme.SkyBadgeFill : HoloTheme.Hex("#FFE4E6");
            Color tagInk = isHuman ? HoloTheme.SkyDeep : HoloTheme.Hex("#BE123C");

            var accentBar = theme.CreateImage("Accent", colCard, null, new Color(accent.r, accent.g, accent.b, 0.85f), false, false);
            HoloTheme.PlaceTopLeft(accentBar.rectTransform, 22f, 10f, 682f, 3f);

            // Clean Header Row: Role Tag + Selected Deck Name + Cheer Icons + Random / Inspect
            var rolePill = theme.CreateImage("RolePill", colCard, theme.ButtonCapsule, tagBg, true, false);
            HoloTheme.PlaceTopLeft(rolePill.rectTransform, 22f, 22f, 142f, 30f);
            var roleLbl = theme.CreateText("RoleLbl", rolePill.transform,
                HoloLoc.T(isHuman ? "menu.your_deck_tag" : "menu.opp_deck_tag"),
                11.5f, tagInk, FontStyles.Bold, TextAlignmentOptions.Center, false);
            roleLbl.enableAutoSizing = true;
            roleLbl.fontSizeMin = 9.5f;
            roleLbl.fontSizeMax = 11.5f;
            HoloTheme.Stretch(roleLbl.rectTransform, 6f, 0f, 6f, 0f);

            var nameLbl = theme.CreateText("SelectedName", colCard, isHuman ? "FUWAMOCO" : "IRyS",
                21f, HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.MidlineLeft, false);
            nameLbl.enableAutoSizing = true;
            nameLbl.fontSizeMin = 14f;
            nameLbl.fontSizeMax = 21f;
            HoloTheme.PlaceTopLeft(nameLbl.rectTransform, 178f, 20f, 250f, 34f);

            var colorIcons = isHuman ? deckSelHumanColors : deckSelBotColors;
            colorIcons.Clear();
            for (int i = 0; i < 2; i++)
            {
                var ic = theme.CreateImage("Col_" + i, colCard, null, Color.white, false, false);
                ic.preserveAspect = true;
                HoloTheme.PlaceTopLeft(ic.rectTransform, 434f + i * 26f, 25f, 20f, 25f);
                ic.gameObject.SetActive(false);
                colorIcons.Add(ic);
            }

            var randBtn = HoloButton.Create(theme, isHuman ? "HumanRandBtn" : "BotRandBtn", colCard, HoloLoc.T("menu.random"), HoloButtonKind.Subtle, 12.2f);
            randBtn.label.enableAutoSizing = true;
            randBtn.label.fontSizeMin = 9.8f;
            randBtn.label.fontSizeMax = 12.2f;
            HoloTheme.PlaceTopLeft(randBtn.GetComponent<RectTransform>(), 502f, 22f, 96f, 30f);
            randBtn.onClick = () => PickRandomDeckForSide(isHuman);

            var inspectBtn = HoloButton.Create(theme, isHuman ? "HumanInspectBtn" : "BotInspectBtn", colCard, HoloLoc.T("menu.inspect_deck"), HoloButtonKind.Neutral, 12.2f);
            inspectBtn.label.enableAutoSizing = true;
            inspectBtn.label.fontSizeMin = 9.8f;
            inspectBtn.label.fontSizeMax = 12.2f;
            HoloTheme.PlaceTopLeft(inspectBtn.GetComponent<RectTransform>(), 606f, 22f, 98f, 30f);
            inspectBtn.onClick = () =>
            {
                activeViewedDeckSlug = isHuman ? humanDeckSlug : botDeckSlug;
                deckModalOpen = true;
                renderedDeckModalKey = "";
                uiDirty = true;
            };

            // Spacious 3x2 Oshi Deck Grid (each tile 218 x 276 with crisp large Oshi art)
            var gridRt = HoloTheme.CreateRect(isHuman ? "HumanDeckGrid" : "BotDeckGrid", colCard);
            HoloTheme.PlaceTopLeft(gridRt, 22f, 68f, 682f, 582f);
            var grid = gridRt.gameObject.AddComponent<GridLayoutGroup>();
            grid.cellSize = new Vector2(218f, 278f);
            grid.spacing = new Vector2(14f, 16f);
            grid.constraint = GridLayoutGroup.Constraint.FixedColumnCount;
            grid.constraintCount = 3;
            grid.childAlignment = TextAnchor.UpperLeft;

            if (isHuman)
            {
                deckSelHumanTag = roleLbl;
                deckSelHumanName = nameLbl;
                deckSelHumanRandomBtn = randBtn;
                deckSelHumanInspectBtn = inspectBtn;
                deckSelHumanGrid = gridRt;
            }
            else
            {
                deckSelBotTag = roleLbl;
                deckSelBotName = nameLbl;
                deckSelBotRandomBtn = randBtn;
                deckSelBotInspectBtn = inspectBtn;
                deckSelBotGrid = gridRt;
            }
        }

        void PickRandomDeckForSide(bool isHuman)
        {
            var decks = GetKnownDecks();
            if (decks.Length == 0) return;
            string current = isHuman ? humanDeckSlug : botDeckSlug;
            var candidates = decks.Where(d => d.slug != current).ToArray();
            if (candidates.Length == 0) candidates = decks;
            var picked = candidates[UnityEngine.Random.Range(0, candidates.Length)];
            if (isHuman) humanDeckSlug = picked.slug;
            else botDeckSlug = picked.slug;
            renderedMainMenuKey = "";
            uiDirty = true;
        }

        void RefreshMainMenu()
        {
            if (mainMenuRoot == null) return;
            bool showMenuPages = mainMenuOpen && !deckModalOpen;
            mainMenuRoot.SetActive(showMenuPages);
            if (!showMenuPages) return;

            bool showHome = menuPage == MenuPage.Home;
            if (homePageRoot != null) homePageRoot.SetActive(showHome);
            if (deckSelectPageRoot != null) deckSelectPageRoot.SetActive(!showHome);

            var decks = GetKnownDecks();
            if (decks.Length > 0)
            {
                if (!decks.Any(d => d.slug == humanDeckSlug)) humanDeckSlug = decks[0].slug;
                if (!decks.Any(d => d.slug == botDeckSlug)) botDeckSlug = decks.Length > 1 ? decks[1].slug : decks[0].slug;
            }

            bool hasActiveMatch = state != null && state.human != null && !string.IsNullOrEmpty(state.human.oshi) && !state.gameOver;
            string key = HoloLoc.Code + "|" + menuPage + "|" + humanDeckSlug + "|" + botDeckSlug + "|" +
                         botPolicy + "|" + botSpeedMode + "|" + hasActiveMatch + "|" +
                         sessionWins + ":" + sessionLosses + "|" + decks.Length;
            if (key == renderedMainMenuKey) return;
            renderedMainMenuKey = key;

            if (showHome)
                RefreshHomePage(decks, hasActiveMatch);
            else
                RefreshDeckSelectPage(decks);
        }

        void RefreshHomePage(DeckInfo[] decks, bool hasActiveMatch)
        {
            if (homeSubtitleLabel != null) homeSubtitleLabel.text = HoloLoc.T("menu.subtitle");
            if (homeStartBtn != null) homeStartBtn.SetText(HoloLoc.T("menu.start_match"));
            if (homeResumeBtn != null) homeResumeBtn.SetText(HoloLoc.T("menu.resume_match"));
            if (homeViewDecksBtn != null) homeViewDecksBtn.SetText(HoloLoc.F("menu.view_all_decks", decks.Length > 0 ? decks.Length : 6));

            bool hasRecord = (sessionWins + sessionLosses) > 0;
            float cardH = 408f + (hasActiveMatch ? 62f : 0f) + (hasRecord ? 28f : 0f);
            if (homeCardRt != null) homeCardRt.sizeDelta = new Vector2(540f, cardH);

            float y = 154f;
            if (homeStartBtn != null)
            {
                HoloTheme.PlaceTopLeft(homeStartBtn.GetComponent<RectTransform>(), 64f, y, 412f, 58f);
                y += 72f;
            }
            if (homeResumeBtn != null)
            {
                homeResumeBtn.gameObject.SetActive(hasActiveMatch);
                if (hasActiveMatch)
                {
                    HoloTheme.PlaceTopLeft(homeResumeBtn.GetComponent<RectTransform>(), 64f, y, 412f, 48f);
                    y += 62f;
                }
            }
            if (homeViewDecksBtn != null)
            {
                HoloTheme.PlaceTopLeft(homeViewDecksBtn.GetComponent<RectTransform>(), 64f, y, 412f, 52f);
                y += 72f;
            }

            var dividerTr = homeCardRt != null ? homeCardRt.Find("HomeLangDivider") : null;
            if (dividerTr != null) HoloTheme.PlaceTopLeft(dividerTr.GetComponent<RectTransform>(), 64f, y, 412f, 1.2f);
            y += 18f;

            for (int i = 0; i < homeLangButtons.Count; i++)
            {
                HoloLanguage lOpt = (HoloLanguage)i;
                homeLangButtons[i].SetText(HoloLoc.LanguageDisplayName(lOpt));
                homeLangButtons[i].SetKind(HoloLoc.Current == lOpt ? HoloButtonKind.PrimarySky : HoloButtonKind.Subtle);
                HoloTheme.PlaceTopLeft(homeLangButtons[i].GetComponent<RectTransform>(), 64f + i * 140f, y, 132f, 38f);
            }
            y += 52f;

            if (homeSessionLabel != null)
            {
                homeSessionLabel.gameObject.SetActive(hasRecord);
                if (hasRecord)
                {
                    homeSessionLabel.text = HoloLoc.F("menu.session_record", sessionWins, sessionLosses);
                    HoloTheme.PlaceTopLeft(homeSessionLabel.rectTransform, 64f, y, 412f, 22f);
                }
            }
        }

        void RefreshDeckSelectPage(DeckInfo[] decks)
        {
            if (deckSelBackBtn != null) deckSelBackBtn.SetText(HoloLoc.T("menu.back"));
            if (deckSelTitleLabel != null) deckSelTitleLabel.text = HoloLoc.T("menu.choose_decks_title");
            if (deckSelSubLabel != null) deckSelSubLabel.text = HoloLoc.T("menu.choose_decks_sub");
            if (deckSelViewDecksBtn != null) deckSelViewDecksBtn.SetText(HoloLoc.F("menu.view_all_decks", decks.Length > 0 ? decks.Length : 6));

            if (deckSelHumanTag != null) deckSelHumanTag.text = HoloLoc.T("menu.your_deck_tag");
            if (deckSelBotTag != null) deckSelBotTag.text = HoloLoc.T("menu.opp_deck_tag");
            if (deckSelHumanRandomBtn != null) deckSelHumanRandomBtn.SetText(HoloLoc.T("menu.random"));
            if (deckSelBotRandomBtn != null) deckSelBotRandomBtn.SetText(HoloLoc.T("menu.random"));
            if (deckSelHumanInspectBtn != null) deckSelHumanInspectBtn.SetText(HoloLoc.T("menu.inspect_deck"));
            if (deckSelBotInspectBtn != null) deckSelBotInspectBtn.SetText(HoloLoc.T("menu.inspect_deck"));

            var hDeck = Array.Find(decks, d => d.slug == humanDeckSlug);
            var bDeck = Array.Find(decks, d => d.slug == botDeckSlug);
            string hName = hDeck != null ? hDeck.name : humanDeckSlug;
            string bName = bDeck != null ? bDeck.name : botDeckSlug;

            BindDeckSelectHeader(true, hDeck, hName);
            BindDeckSelectHeader(false, bDeck, bName);

            RebuildDeckSelectGrid(deckSelHumanGrid, decks, true);
            RebuildDeckSelectGrid(deckSelBotGrid, decks, false);

            if (deckSelMatchupLabel != null)
                deckSelMatchupLabel.text = "<color=#0369A1>" + hName + "</color>   <size=15><color=#64748B>VS</color></size>   <color=#BE123C>" + bName + "</color>";
            if (deckSelSwapBtn != null) deckSelSwapBtn.SetText(HoloLoc.T("menu.swap_matchup"));
            if (deckSelAiToggleBtn != null)
            {
                string aiShort = botPolicy == "ppo_v2" ? HoloLoc.T("menu.ai_short_ppo") : HoloLoc.T("menu.ai_short_heur");
                deckSelAiToggleBtn.SetText(HoloLoc.F("menu.ai_pill_fmt", aiShort));
                deckSelAiToggleBtn.SetKind(botPolicy == "ppo_v2" ? HoloButtonKind.SelectedSky : HoloButtonKind.Neutral);
            }
            if (deckSelSpeedToggleBtn != null)
            {
                deckSelSpeedToggleBtn.SetText(botSpeedMode == 0 ? HoloLoc.T("header.speed_1x") : (botSpeedMode == 1 ? HoloLoc.T("header.speed_2x") : HoloLoc.T("header.speed_skip")));
                deckSelSpeedToggleBtn.SetKind(botSpeedMode == 0 ? HoloButtonKind.Neutral : HoloButtonKind.SelectedSky);
            }
            if (deckSelStartBtn != null)
            {
                deckSelStartBtn.SetText(HoloLoc.T("menu.launch_match"));
                deckSelStartBtn.interactable = decks.Length > 0 && !busy;
            }
        }

        void BindDeckSelectHeader(bool isHuman, DeckInfo deck, string displayName)
        {
            var nameLbl = isHuman ? deckSelHumanName : deckSelBotName;
            var colorIcons = isHuman ? deckSelHumanColors : deckSelBotColors;
            if (nameLbl != null) nameLbl.text = displayName;

            string[] cols = (deck != null && deck.cheerColors != null) ? deck.cheerColors : new string[0];
            for (int i = 0; i < colorIcons.Count; i++)
            {
                bool show = i < cols.Length;
                colorIcons[i].gameObject.SetActive(show);
                if (show) colorIcons[i].sprite = ColourIconSprite(cols[i]);
            }
        }

        void RebuildDeckSelectGrid(RectTransform gridRt, DeckInfo[] decks, bool isHuman)
        {
            if (gridRt == null) return;
            for (int i = gridRt.childCount - 1; i >= 0; i--)
                Destroy(gridRt.GetChild(i).gameObject);

            string activeSlug = isHuman ? humanDeckSlug : botDeckSlug;
            Color selFill = isHuman ? new Color(0.86f, 0.96f, 1f, 0.98f) : new Color(1f, 0.92f, 0.94f, 0.98f);
            Color selRim = isHuman ? HoloTheme.SkyPrimary : HoloTheme.Hex("#E11D48");
            Color selText = isHuman ? HoloTheme.SkyDeep : HoloTheme.Hex("#BE123C");

            foreach (var deck in decks)
            {
                string slug = deck.slug;
                string oshiId = deck.oshi;
                bool selected = slug == activeSlug;

                var tile = theme.CreateImage("Tile_" + slug, gridRt, theme.RoundedBox,
                    selected ? selFill : new Color(1f, 1f, 1f, 0.86f), true, true);
                var rim = theme.CreateImage("Rim", tile.transform, theme.RoundedOutline,
                    selected ? selRim : new Color(0.62f, 0.80f, 0.93f, 0.55f), true, false);
                HoloTheme.Stretch(rim.rectTransform);

                // Clean, large Oshi artwork
                var artShadow = theme.CreateImage("ArtShadow", tile.transform, theme.PanelShadow,
                    new Color(0.02f, 0.14f, 0.28f, selected ? 0.28f : 0.18f), true, false);
                HoloTheme.PlaceTopLeft(artShadow.rectTransform, 34f, 10f, 150f, 206f);

                var art = theme.CreateImage("OshiArt", tile.transform, CardSprite(oshiId), Color.white, false, false);
                art.preserveAspect = true;
                HoloTheme.PlaceTopLeft(art.rectTransform, 39f, 13f, 140f, 196f);

                // Deck Name
                var nameTxt = theme.CreateText("Name", tile.transform, deck.name, 16f,
                    selected ? selText : HoloTheme.InkPrimary, FontStyles.Bold, TextAlignmentOptions.Center, false);
                nameTxt.enableAutoSizing = true;
                nameTxt.fontSizeMin = 11.5f;
                nameTxt.fontSizeMax = 16f;
                HoloTheme.PlaceTopLeft(nameTxt.rectTransform, 10f, 215f, 198f, 26f);

                // Cheer Color Medals centered below deck name
                string[] cols = deck.cheerColors ?? new string[0];
                float totalW = cols.Length * 22f - (cols.Length > 0 ? 4f : 0f);
                float startX = (218f - totalW) * 0.5f;
                for (int c = 0; c < cols.Length && c < 2; c++)
                {
                    var ic = theme.CreateImage("C_" + c, tile.transform, ColourIconSprite(cols[c]), Color.white, false, false);
                    ic.preserveAspect = true;
                    HoloTheme.PlaceTopLeft(ic.rectTransform, startX + c * 22f, 244f, 18f, 22f);
                }

                // Selected Checkmark Pill (top-right corner)
                if (selected)
                {
                    var checkBg = theme.CreateImage("SelMark", tile.transform, theme.RoundMedallion, selRim, false, false);
                    HoloTheme.PlaceTopLeft(checkBg.rectTransform, 184f, 10f, 24f, 24f);
                    var checkTxt = theme.CreateText("Chk", checkBg.transform, "✓", 13.5f, Color.white,
                        FontStyles.Bold, TextAlignmentOptions.Center, false);
                    HoloTheme.Stretch(checkTxt.rectTransform);
                }

                // Left-click selects deck; Right-click inspects Oshi full details!
                var relay = tile.gameObject.AddComponent<HoloPointerRelay>();
                relay.onClick = pev =>
                {
                    if (pev != null && pev.button == PointerEventData.InputButton.Right)
                    {
                        if (!string.IsNullOrEmpty(oshiId)) OpenCardDetailModal("", oshiId);
                        return;
                    }
                    if (isHuman) humanDeckSlug = slug;
                    else botDeckSlug = slug;
                    renderedMainMenuKey = "";
                    uiDirty = true;
                };
            }
        }

        void ApplyLanguageToMainMenuLabels()
        {
            renderedMainMenuKey = "";
        }
    }
}
