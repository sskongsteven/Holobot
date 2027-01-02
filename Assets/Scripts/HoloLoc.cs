using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.RegularExpressions;
using UnityEngine;

namespace Holobot
{
    public enum HoloLanguage
    {
        En = 0,
        Ja = 1,
        ZhTw = 2
    }

    /// <summary>
    /// Lightweight runtime localization system for Holobot Unity UI (English, Japanese, Traditional Chinese).
    /// Supports instant mid-match language switching and PlayerPrefs persistence.
    /// </summary>
    public static class HoloLoc
    {
        const string PrefKey = "Holobot.Language";

        static HoloLanguage current = HoloLanguage.En;
        static bool loaded;

        public static HoloLanguage Current
        {
            get
            {
                if (!loaded) Load();
                return current;
            }
        }

        public static string Code
        {
            get
            {
                switch (Current)
                {
                    case HoloLanguage.Ja: return "ja";
                    case HoloLanguage.ZhTw: return "zh_tw";
                    default: return "en";
                }
            }
        }

        public static void Load()
        {
            loaded = true;
            string saved = PlayerPrefs.GetString(PrefKey, "en");
            current = ParseCode(saved);
        }

        public static void SetLanguage(HoloLanguage lang)
        {
            loaded = true;
            current = lang;
            PlayerPrefs.SetString(PrefKey, Code);
            PlayerPrefs.Save();
        }

        public static HoloLanguage CycleNext()
        {
            HoloLanguage next = (HoloLanguage)(((int)Current + 1) % 3);
            SetLanguage(next);
            return next;
        }

        public static HoloLanguage ParseCode(string code)
        {
            if (string.Equals(code, "ja", StringComparison.OrdinalIgnoreCase) ||
                string.Equals(code, "jp", StringComparison.OrdinalIgnoreCase))
                return HoloLanguage.Ja;
            if (string.Equals(code, "zh_tw", StringComparison.OrdinalIgnoreCase) ||
                string.Equals(code, "zh-tw", StringComparison.OrdinalIgnoreCase) ||
                string.Equals(code, "tc", StringComparison.OrdinalIgnoreCase))
                return HoloLanguage.ZhTw;
            return HoloLanguage.En;
        }

        public static string LanguageDisplayName(HoloLanguage lang)
        {
            switch (lang)
            {
                case HoloLanguage.Ja: return "日本語";
                case HoloLanguage.ZhTw: return "繁體中文";
                default: return "English";
            }
        }

        public static string HeaderButtonLabel()
        {
            switch (Current)
            {
                case HoloLanguage.Ja: return "言語: 日本語";
                case HoloLanguage.ZhTw: return "語言: 繁中";
                default: return "Lang: EN";
            }
        }

        static Dictionary<string, string> ActiveTable()
        {
            switch (Current)
            {
                case HoloLanguage.Ja: return JaTable;
                case HoloLanguage.ZhTw: return ZhTwTable;
                default: return EnTable;
            }
        }

        public static string T(string key)
        {
            if (string.IsNullOrEmpty(key)) return "";
            string val;
            if (ActiveTable().TryGetValue(key, out val)) return val;
            if (EnTable.TryGetValue(key, out val)) return val;
            return key;
        }

        public static string F(string key, params object[] args)
        {
            string fmt = T(key);
            if (args == null || args.Length == 0) return fmt;
            try
            {
                return string.Format(CultureInfo.InvariantCulture, fmt, args);
            }
            catch
            {
                return fmt;
            }
        }

        // =========================================================================
        // Domain helpers: Phases, Zones, Colors, Card Metadata, Card Data
        // =========================================================================

        public static string PhaseLabel(int index)
        {
            switch (index)
            {
                case 0: return T("phase.reset");
                case 1: return T("phase.draw");
                case 2: return T("phase.cheer");
                case 3: return T("phase.main");
                case 4: return T("phase.performance");
                case 5: return T("phase.end");
                default: return "";
            }
        }

        public static string PhaseFromEngine(string rawPhase)
        {
            if (string.IsNullOrEmpty(rawPhase)) return "";
            string low = rawPhase.Trim().ToLowerInvariant();
            if (low.Contains("reset")) return T("phase.reset");
            if (low.Contains("draw")) return T("phase.draw");
            if (low.Contains("cheer")) return T("phase.cheer");
            if (low.Contains("main")) return T("phase.main");
            if (low.Contains("performance") || low.Contains("perf")) return T("phase.performance");
            if (low.Contains("end")) return T("phase.end");
            if (low.Contains("setup")) return T("phase.setup");
            return rawPhase;
        }

        public static string ZoneLabel(string rawZone)
        {
            if (string.IsNullOrEmpty(rawZone)) return "";
            if (rawZone.Equals("Center", StringComparison.OrdinalIgnoreCase)) return T("zone.center");
            if (rawZone.Equals("Collab", StringComparison.OrdinalIgnoreCase)) return T("zone.collab");
            if (rawZone.Equals("Oshi", StringComparison.OrdinalIgnoreCase)) return T("zone.oshi");
            if (rawZone.Equals("Back", StringComparison.OrdinalIgnoreCase)) return T("zone.back");
            if (rawZone.StartsWith("Back", StringComparison.OrdinalIgnoreCase))
            {
                string suffix = rawZone.Substring(4);
                return string.IsNullOrEmpty(suffix) ? T("zone.back") : (T("zone.back") + suffix);
            }
            if (rawZone.Equals("Hand", StringComparison.OrdinalIgnoreCase)) return T("zone.hand");
            if (rawZone.Equals("Deck", StringComparison.OrdinalIgnoreCase)) return T("pile.deck");
            if (rawZone.Equals("Power", StringComparison.OrdinalIgnoreCase)) return T("pile.power");
            if (rawZone.Equals("Archive", StringComparison.OrdinalIgnoreCase)) return T("pile.archive");
            if (rawZone.Equals("Cheer", StringComparison.OrdinalIgnoreCase)) return T("pile.cheer");
            if (rawZone.Equals("Life", StringComparison.OrdinalIgnoreCase)) return T("pile.life");
            return rawZone;
        }

        public static string ZoneSlotEmptyLabel(string rawZone)
        {
            if (string.IsNullOrEmpty(rawZone)) return "";
            if (rawZone.StartsWith("Back", StringComparison.OrdinalIgnoreCase)) return T("zone.back");
            return ZoneLabel(rawZone);
        }

        public static string PileTitle(string rawTitle)
        {
            if (string.IsNullOrEmpty(rawTitle)) return "";
            switch (rawTitle.Trim().ToLowerInvariant())
            {
                case "deck": return T("pile.deck");
                case "power": return T("pile.power");
                case "archive": return T("pile.archive");
                case "cheer": return T("pile.cheer");
                case "life": return T("pile.life");
                default: return rawTitle;
            }
        }

        public static string ColorName(string rawColor)
        {
            if (string.IsNullOrEmpty(rawColor)) return T("color.none");
            switch (rawColor.Trim().ToLowerInvariant())
            {
                case "white": return T("color.white");
                case "green": return T("color.green");
                case "red": return T("color.red");
                case "blue": return T("color.blue");
                case "purple": return T("color.purple");
                case "yellow": return T("color.yellow");
                case "colorless":
                case "any": return T("color.any");
                case "none": return T("color.none");
                default: return CultureInfo.InvariantCulture.TextInfo.ToTitleCase(rawColor);
            }
        }

        public static string CardTypeName(string rawType)
        {
            if (string.IsNullOrEmpty(rawType)) return "";
            switch (rawType.Trim().ToLowerInvariant())
            {
                case "holomem": return T("type.holomem");
                case "support": return T("type.support");
                case "oshi": return T("type.oshi");
                case "cheer": return T("type.cheer");
                default: return CultureInfo.InvariantCulture.TextInfo.ToTitleCase(rawType);
            }
        }

        public static string SupportSubtypeName(string rawSubtype)
        {
            if (string.IsNullOrEmpty(rawSubtype)) return T("type.support");
            switch (rawSubtype.Trim().ToLowerInvariant())
            {
                case "item": return T("subtype.item");
                case "event": return T("subtype.event");
                case "tool": return T("subtype.tool");
                case "mascot": return T("subtype.mascot");
                case "fan": return T("subtype.fan");
                case "staff": return T("subtype.staff");
                default: return CultureInfo.InvariantCulture.TextInfo.ToTitleCase(rawSubtype);
            }
        }

        public static string BotPolicyLabel(string policyKey)
        {
            switch (policyKey)
            {
                case "ppo_v2": return T("bot.ppo_v2");
                case "heuristic": return T("bot.heuristic");
                default: return policyKey ?? "";
            }
        }

        public static string CardDisplayName(CardInfo info, string fallback = "")
        {
            if (info == null) return fallback;
            switch (Current)
            {
                case HoloLanguage.Ja:
                    if (!string.IsNullOrEmpty(info.name_ja)) return info.name_ja;
                    break;
                case HoloLanguage.ZhTw:
                    if (!string.IsNullOrEmpty(info.display_name_zh_tw)) return info.display_name_zh_tw;
                    break;
            }
            if (!string.IsNullOrEmpty(info.display_name_en)) return info.display_name_en;
            if (!string.IsNullOrEmpty(info.name_ja)) return info.name_ja;
            return !string.IsNullOrEmpty(info.card_id) ? info.card_id : fallback;
        }

        public static string CardSummary(CardInfo info)
        {
            if (info == null) return "";
            switch (Current)
            {
                case HoloLanguage.Ja:
                    if (!string.IsNullOrEmpty(info.summary_ja)) return info.summary_ja;
                    break;
                case HoloLanguage.ZhTw:
                    if (!string.IsNullOrEmpty(info.summary_zh_tw)) return info.summary_zh_tw;
                    break;
            }
            return info.summary_en ?? "";
        }

        public static string[] CardTags(CardInfo info)
        {
            if (info == null) return new string[0];
            switch (Current)
            {
                case HoloLanguage.Ja:
                    if (info.tags_ja != null && info.tags_ja.Length > 0) return info.tags_ja;
                    break;
                case HoloLanguage.ZhTw:
                    if (info.tags_zh_tw != null && info.tags_zh_tw.Length > 0) return info.tags_zh_tw;
                    break;
            }
            return info.tags ?? new string[0];
        }

        public static string ArtName(ArtInfo art, int oneBasedIndex)
        {
            if (Current == HoloLanguage.Ja && art != null && !string.IsNullOrEmpty(art.name_ja))
                return art.name_ja;
            return F("art.numbered", oneBasedIndex);
        }

        public static float EstimateTextWidth(string text, float fontSize)
        {
            if (string.IsNullOrEmpty(text)) return 0f;
            float units = 0f;
            for (int i = 0; i < text.Length; i++)
            {
                char ch = text[i];
                units += (ch >= '\u2E80') ? 1.05f : 0.60f;
            }
            return units * fontSize;
        }

        public static string FormatCardSummary(string raw)
        {
            if (string.IsNullOrEmpty(raw)) return T("card.no_extra_text");
            string s = raw.Trim();

            // Highlight structured ability prefixes across EN, JA, and ZH-TW
            string[] prefixes = {
                // English
                "SP Oshi Skill", "Oshi Stage Skill", "Oshi Skill", "Stage Skill",
                "On Bloom", "On Collab", "On Debut",
                "Collab Effect", "Bloom Effect", "Debut Effect",
                "Gift", "Bloom", "Collab", "Extra", "LIMITED", "Cost", "Tool", "Mascot", "Fan",
                "Art 2", "Art 1", "Art",
                // Japanese
                "SP推しスキル", "推しステージスキル", "推しスキル", "ステージスキル",
                "ブルームエフェクト", "コラボエフェクト", "デビューエフェクト",
                "ギフト", "エクストラ", "コスト", "ツール", "マスコット", "ファン",
                "アーツ2", "アーツ1", "アーツ",
                // Traditional Chinese
                "SP推技能", "推舞台技能", "推技能", "舞台技能",
                "綻放效果", "聯動效果", "出道效果",
                "天賦", "額外", "代價", "裝備", "吉祥物", "粉絲",
                "藝能2", "藝能1", "藝能"
            };

            foreach (string kw in prefixes)
            {
                string color = (kw.StartsWith("SP", StringComparison.Ordinal)) ? "#7C3AED"
                    : (kw == "LIMITED" ? "#D97706" : "#0284C7");
                string esc = Regex.Escape(kw);
                s = Regex.Replace(
                    s,
                    @"([.。]\s*|\n)(" + esc + @"(?:\s*[(\[（【][^)\]）】]*[)\]）】])?[:：.。])",
                    "$1\n<b><color=" + color + ">$2</color></b>");
                s = Regex.Replace(
                    s,
                    @"^(" + esc + @"(?:\s*[(\[（【][^)\]）】]*[)\]）】])?[:：.。])",
                    "<b><color=" + color + ">$1</color></b>");
            }
            return s.Replace("\n\n", "\n");
        }

        // =========================================================================
        // English Table
        // =========================================================================
        static readonly Dictionary<string, string> EnTable = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            // Phases
            { "phase.reset", "Reset" },
            { "phase.draw", "Draw" },
            { "phase.cheer", "Cheer" },
            { "phase.main", "Main" },
            { "phase.performance", "Performance" },
            { "phase.end", "End" },
            { "phase.setup", "Setup" },

            // Zones & Piles
            { "zone.center", "Center" },
            { "zone.collab", "Collab" },
            { "zone.oshi", "Oshi" },
            { "zone.back", "Back" },
            { "zone.hand", "Hand" },
            { "pile.deck", "Deck" },
            { "pile.power", "Power" },
            { "pile.archive", "Archive" },
            { "pile.cheer", "Cheer" },
            { "pile.life", "Life" },

            // Colors
            { "color.white", "White" },
            { "color.green", "Green" },
            { "color.red", "Red" },
            { "color.blue", "Blue" },
            { "color.purple", "Purple" },
            { "color.yellow", "Yellow" },
            { "color.any", "Any" },
            { "color.none", "None" },

            // Card types & subtypes
            { "type.holomem", "Holomem" },
            { "type.support", "Support" },
            { "type.oshi", "Oshi" },
            { "type.cheer", "Cheer" },
            { "subtype.item", "Item" },
            { "subtype.event", "Event" },
            { "subtype.tool", "Tool" },
            { "subtype.mascot", "Mascot" },
            { "subtype.fan", "Fan" },
            { "subtype.staff", "Staff" },

            // Header
            { "header.opening_table", "Opening table" },
            { "header.opening_setup", "Opening setup" },
            { "header.setup_first", "Setup · You Go 1st" },
            { "header.setup_second", "Setup · You Go 2nd" },
            { "header.turn_active", "Turn {0} · {1}" },
            { "header.seed", "Seed {0}" },
            { "header.speed_1x", "Bot: 1×" },
            { "header.speed_2x", "Bot: 2×" },
            { "header.speed_skip", "Bot: Skip" },
            { "header.decks", "Decks" },
            { "header.rematch", "Rematch" },
            { "header.close", "Close" },

            // Stage badges & slots
            { "slot.drop_here", "Drop here" },
            { "badge.rested", "↻ RESTED" },
            { "badge.oshi_used", "OSHI ✓" },
            { "badge.sp_used", "SP USED" },
            { "badge.atk_fmt", "{0} ATK" },
            { "badge.no_unrest", "NO UNREST" },
            { "badge.armed", "ARMED" },
            { "badge.dmg_ko", "−{0}{1} · KO!" },
            { "badge.dmg_weak", "−{0}{1} (+{2})" },
            { "badge.dmg_hp", "−{0}{1} HP" },

            // Playmat & Hand
            { "playmat.opp_hand", "{0}  ·  Hand {1}" },
            { "playmat.opp_hand_default", "Opponent · Hand 0" },
            { "playmat.you", "You" },
            { "playmat.opponent", "Opponent" },
            { "hand.badge", "Hand · {0}" },
            { "hand.inspect_badge", "Inspect · {0}" },

            // Midline status & effect banner
            { "midline.action_required", "ACTION REQUIRED" },
            { "midline.you_go_1st", "YOU GO 1ST" },
            { "midline.you_go_2nd", "YOU GO 2ND" },
            { "midline.revealed", "REVEALED" },
            { "midline.click_recipient", "{0} · Click a recipient" },
            { "midline.bot_playing", "{0} is playing…" },
            { "midline.target_hint", "{0} · Click a glowing target" },
            { "midline.end_main", "End\nMain" },
            { "midline.end_perf", "End\nPerf" },
            { "midline.confirm_end", "Confirm\nEnd?" },
            { "midline.rematch_options", "Rematch Options" },
            { "midline.cancel_esc", "Cancel (Esc)" },

            // Global action button shortcuts
            { "global.finish_setup", "Finish Setup" },
            { "global.keep_hand", "Keep Hand" },
            { "global.mulligan", "Mulligan" },
            { "global.confirm", "Confirm" },
            { "global.cancel", "Cancel" },
            { "global.archive_3_hp", "Archive 3 HP" },
            { "global.archive_2nd_hp", "Archive 2nd HP" },
            { "global.archive_1_hp", "Archive 1 HP" },
            { "global.mill_top_2", "Mill Top 2" },
            { "global.mill_top_1", "Mill Top 1" },
            { "global.return_hatotaurus", "Return Hatotaurus" },

            // Context menu actions
            { "ctx.actions", "Actions" },
            { "ctx.no_actions", "No actions available" },
            { "ctx.baton_pass", "Baton Pass" },
            { "ctx.swap_to_center", "Swap to Center" },
            { "ctx.bloom", "Bloom" },
            { "ctx.collab", "Collab" },
            { "ctx.deploy", "Deploy" },
            { "ctx.set_center", "Set Center" },
            { "ctx.set_back", "Set Back" },
            { "ctx.to_center", "To Center" },
            { "ctx.play", "Play" },
            { "ctx.play_archive_cheer", "Play (Archive Cheer)" },
            { "ctx.attach", "Attach" },
            { "ctx.oshi_skill", "Oshi Skill" },
            { "ctx.sp_skill", "SP Skill" },
            { "ctx.stage_skill", "Stage Skill" },
            { "ctx.move_cheer", "Move Cheer" },
            { "ctx.return_item", "Return {0}" },
            { "ctx.attach_item", "Attach {0}" },
            { "ctx.to_back", "To Back" },
            { "ctx.deal_20", "Deal 20 Dmg" },
            { "ctx.swap_center", "Swap Center" },
            { "ctx.select_target", "Select Target" },
            { "ctx.attach_cheer", "Attach Cheer" },
            { "ctx.select", "Select" },
            { "ctx.archive_1_cheer", "Archive 1 Cheer" },
            { "ctx.no_fan_archive", "0 Fan in Archive (no effect)" },
            { "ctx.archive_cheer_zone", "Archive {0} · {1}" },
            { "ctx.cancel", "Cancel" },
            { "art.numbered", "Art {0}" },
            { "art.free", "Free" },

            // Inspector & Card Detail Modal
            { "inspector.preview", "PREVIEW" },
            { "inspector.pin", "Pin" },
            { "inspector.pinned", "Pinned" },
            { "inspector.card_preview", "Card Preview" },
            { "inspector.skills_effects", "SKILLS & EFFECTS" },
            { "inspector.arts", "ARTS" },
            { "inspector.cheer_none", "Attached Cheer: None" },
            { "inspector.life_fmt", "Life {0}" },
            { "inspector.bp_fmt", "BP {0}" },
            { "card.no_extra_text", "No extra card text." },
            { "detail.back_to_host", "← Back to {0}" },
            { "detail.host_default", "Host" },
            { "detail.close_esc", "Close (Esc)" },
            { "detail.equipped_attachment", "EQUIPPED ATTACHMENT" },
            { "detail.card_details", "CARD DETAILS" },
            { "detail.buzz_meta", " · BUZZ (Life -2)" },
            { "detail.baton_meta", " · Baton {0}" },
            { "detail.cheer_prefix", "Cheer: " },
            { "detail.also_blue", " (also Blue)" },
            { "detail.arts_buff", "{0} Arts buff" },
            { "detail.wont_unrest", "Won't unrest next Reset" },
            { "detail.chicken_armed", "Chicken Venue armed" },
            { "detail.equipped_prefix", "Equipped: " },
            { "detail.attachments_none", "Attachments: None" },
            { "detail.no_tools_mascots_fans", "No Tools / Mascots / Fans" },
            { "detail.tags_label", "Tags:" },
            { "detail.baton_pass_label", "Baton Pass:" },
            { "detail.baton_pass_cheer", "{0} Cheer" },
            { "detail.buzz_trait", "<b><color=#BE123C>Buzz Holomem</color></b> (Life -2 on Down)" },
            { "detail.attached_section", "ATTACHED TOOLS / MASCOTS / FANS  ({0})" },
            { "detail.click_inspect", "Click to inspect full card ▸" },
            { "detail.base_dmg", "(base {0})" },
            { "detail.live_cost", "Live Cost: {0}" },
            { "detail.printed_cost", "(printed: {0})" },
            { "detail.live_vs_opp", "Live vs opp: {0}" },

            // Match Log Drawer
            { "log.title", "Match log" },
            { "log.live", "Live" },
            { "log.events", "{0} events" },
            { "log.opening", "Opening match" },
            { "log.pill_opening", "● Log · Opening match ▸" },

            // Playback event descriptions
            { "ev.attack", "{0} · Art {1} ({2} → {3})" },
            { "ev.effect_damage", "{0} deals {1} special dmg → {2}" },
            { "ev.heal", "{0} heals +{1} HP ({2})" },
            { "ev.die_roll", "{0} rolled a {1}" },
            { "ev.die_roll_mod", "{0} rolled a {1} → {2}" },
            { "ev.mill", "{0} archived {1} from Deck" },
            { "ev.top_card", "top card" },
            { "ev.cheer", "{0} attaches {1} → {2}" },
            { "ev.draw_one", "{0} draws a card" },
            { "ev.draw_many", "{0} draws {1} cards" },
            { "ev.holopower_one", "{0} places a card → Holo Power" },
            { "ev.holopower_many", "{0} places {1} cards → Holo Power" },
            { "ev.reveal", "{0} reveals {1}" },
            { "ev.reveal_hand", "{0} reveals {1} → Hand" },
            { "ev.a_card", "a card" },
            { "ev.deploy", "{0} plays {1} → {2}" },
            { "ev.bloom", "{0} Blooms {1} ({2})" },
            { "ev.support", "{0} plays {1}" },
            { "ev.move", "{0} moves {1} → {2}" },
            { "ev.swap", "{0} swaps {1} ↔ {2}" },
            { "ev.down", "{0} is Downed!" },
            { "ev.forced_mulligan", "No Debut! {0} Forced Mulligan (×{1})" },

            // AI Win Rate HUD
            { "hud.ai_win_rate", "AI WIN RATE" },
            { "hud.ai_win_pending", "Waiting for AI…" },
            { "hud.ai_win_fmt", "{0}%" },
            { "ev.die_pill", "Die: {0}" },
            { "ev.die_pill_mod", "Die: {0} → {1}" },

            // Archive Modal
            { "archive.title", "{0} Archive · {1} cards" },
            { "archive.summary", "Holomem: {0}  ·  Supports: {1}  ·  Cheer: {2}" },
            { "archive.tag_sake", "#Lamy's Sake Sup: {0}" },
            { "archive.tag_culture", "#Culture Sup: {0}" },
            { "archive.tag_gamers", "#Gamers: {0}" },

            // Search / Draft Picker Modal
            { "search.title_default", "Choose a card" },
            { "search.bottom_default", "Choose the bottom cards in order, nearest the top first." },
            { "search.replace_power_default", "Choose a card to put into Holo Power." },
            { "search.hint", "Hover to preview  ·  Right-click any card to inspect" },
            { "search.top_order", "Top · {0}" },
            { "search.bottom_order", "Bottom · {0}" },
            { "search.selected", "✓ Selected" },
            { "search.restart", "Restart" },
            { "search.next_order", "Next: Order rest" },

            // Cheer Transfer Modal
            { "transfer.title_default", "Transfer Cheer" },
            { "transfer.subtitle_default", "1. Pick a destination Holomem   ·   2. Choose how many Cheers to move" },
            { "transfer.dest_header", "DESTINATION HOLOMEM" },
            { "transfer.src_header", "CHEER TO TRANSFER" },
            { "transfer.selected_cap", "Selected: {0} / {1} Cheer" },
            { "transfer.selected_uncapped", "Selected: {0} Cheer" },
            { "transfer.move_all", "Move All" },
            { "transfer.reset", "Reset" },
            { "transfer.skip", "Skip (Move 0)" },
            { "transfer.confirm", "Confirm Transfer ({0})" },
            { "transfer.cheer_count", "{0} Cheer" },
            { "transfer.cheer_arrow", "{0} → {1} Cheer" },
            { "transfer.avail", "{0} Cheer  ·  {1} available" },
            { "transfer.max", "Max" },
            { "transfer.none_eligible", "No eligible Cheer on other Holomems to transfer to this recipient." },

            // Rematch / Match Setup Modal
            { "rematch.title", "Rematch Options" },
            { "rematch.header_fmt", "Match Setup · Seed {0} · {1} vs {2}" },
            { "rematch.keep_playing", "Keep playing" },
            { "rematch.seed42", "Demo · Seed 42" },
            { "rematch.fresh_shuffle", "Fresh shuffle" },
            { "rematch.your_deck", "Your Deck: {0} ▸" },
            { "rematch.opp_deck", "Opponent: {0} ▸" },
            { "rematch.swap_decks", "Swap decks" },
            { "rematch.swap_decks_seed", "Swap decks · Replay seed {0}" },
            { "rematch.view_decks", "View Deck Lists" },
            { "rematch.lang_header", "Display Language" },
            { "rematch.bot_header", "Choose AI Opponent Policy" },
            { "rematch.bot_active", "✓ Active: {0}" },
            { "rematch.bot_play_vs", "Play vs {0}" },
            { "bot.ppo_v2", "HolobotNet-v2 Transformer (Strongest)" },
            { "bot.heuristic", "Generic Heuristic bot (All decks)" },

            // Deck List Modal
            { "decks.title", "Current Deck Lists" },
            { "decks.hint", "Hover any card to inspect its art & summary on the left." },
            { "decks.badge_you", " (You)" },
            { "decks.badge_opp", " (Opp)" },
            { "decks.role_you", "  ·  Currently Your Deck" },
            { "decks.role_opp", "  ·  Currently Opponent" },
            { "decks.meta_fmt", "1 Oshi ({0})  ·  {1} Main ({2} unique)  ·  {3} Cheer ({4})" },
            { "decks.play_this", "Play this deck" },
            { "decks.playing_this", "✓ Playing this deck" },
            { "decks.set_opp", "Set as opponent" },
            { "decks.current_opp", "✓ Current opponent" },
            { "decks.sec_oshi", "Oshi (1)" },
            { "decks.sec_main", "Main Deck ({0})" },
            { "decks.sec_cheer", "Cheer Deck ({0})" },

            // Status & Faults
            { "status.opening", "Opening your match…" },
            { "status.cannot_open", "Cannot open the table" },
            { "status.reconnect", "Reconnect" },
            { "status.timeout", "The simulator did not respond within 30 seconds." },
            { "status.process_closed", "The match process closed. Restart the match to reconnect." },
            { "status.incomplete", "Incomplete match response." },

            // Main Menu
            { "menu.subtitle", "hololive OFFICIAL CARD GAME · AI Table" },
            { "menu.your_deck_tag", "YOUR DECK" },
            { "menu.opp_deck_tag", "OPPONENT DECK" },
            { "menu.inspect_deck", "Inspect" },
            { "menu.random", "Random" },
            { "menu.swap_matchup", "⇄ Swap Decks" },
            { "menu.random_matchup", "Random Matchup" },
            { "menu.ai_section", "AI OPPONENT" },
            { "menu.bot_ppo_v2_desc", "Entity-Transformer neural network trained via league self-play" },
            { "menu.bot_heuristic_desc", "Fast rule-based heuristic AI for quick casual testing" },
            { "menu.seed_section", "SHUFFLE MODE" },
            { "menu.seed_random", "Fresh Random Seed" },
            { "menu.seed_demo42", "Demo Seed 42" },
            { "menu.session_record", "Session Record  ·  {0}W  {1}L" },
            { "menu.start_match", "▶  Start New Game" },
            { "menu.resume_match", "Resume Current Match" },
            { "menu.view_all_decks", "View All Decks ({0})" },
            { "menu.loading_decks", "Loading deck lists…" },
            { "menu.click_oshi_hint", "Click Oshi card to inspect full skills" },
            { "menu.back_to_menu", "Main Menu" },
            { "menu.play_again_fresh", "New Game (Fresh Seed)" },
            { "menu.choose_decks_title", "Choose Decks" },
            { "menu.choose_decks_sub", "Pick your deck and your opponent's deck, then start a fresh game." },
            { "menu.back", "← Back" },
            { "menu.launch_match", "▶  Start Match" },
            { "menu.ai_short_ppo", "PPO-v2" },
            { "menu.ai_short_heur", "Heuristic" },
            { "menu.ai_pill_fmt", "AI: {0}" },
            { "decks.select_your_deck", "Select as Your Deck" },
            { "decks.selected_your_deck", "✓ Selected (Your Deck)" },
            { "decks.select_opp_deck", "Select as Opponent" },
            { "decks.selected_opp_deck", "✓ Selected (Opponent)" },
        };

        // =========================================================================
        // Japanese Table (日本語 - Official hololive OCG terminology)
        // =========================================================================
        static readonly Dictionary<string, string> JaTable = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            // Phases
            { "phase.reset", "リセット" },
            { "phase.draw", "ドロー" },
            { "phase.cheer", "エール" },
            { "phase.main", "メイン" },
            { "phase.performance", "パフォーマンス" },
            { "phase.end", "エンド" },
            { "phase.setup", "準備" },

            // Zones & Piles
            { "zone.center", "センター" },
            { "zone.collab", "コラボ" },
            { "zone.oshi", "推し" },
            { "zone.back", "バック" },
            { "zone.hand", "手札" },
            { "pile.deck", "デッキ" },
            { "pile.power", "パワー" },
            { "pile.archive", "アーカイブ" },
            { "pile.cheer", "エール" },
            { "pile.life", "ライフ" },

            // Colors
            { "color.white", "白" },
            { "color.green", "緑" },
            { "color.red", "赤" },
            { "color.blue", "青" },
            { "color.purple", "紫" },
            { "color.yellow", "黄" },
            { "color.any", "無色" },
            { "color.none", "なし" },

            // Card types & subtypes
            { "type.holomem", "ホロメン" },
            { "type.support", "サポート" },
            { "type.oshi", "推しホロメン" },
            { "type.cheer", "エール" },
            { "subtype.item", "アイテム" },
            { "subtype.event", "イベント" },
            { "subtype.tool", "ツール" },
            { "subtype.mascot", "マスコット" },
            { "subtype.fan", "ファン" },
            { "subtype.staff", "スタッフ" },

            // Header
            { "header.opening_table", "対戦を準備中" },
            { "header.opening_setup", "対戦準備" },
            { "header.setup_first", "準備 · あなたが先攻" },
            { "header.setup_second", "準備 · あなたが後攻" },
            { "header.turn_active", "ターン {0} · {1}" },
            { "header.seed", "シード {0}" },
            { "header.speed_1x", "速度: 1×" },
            { "header.speed_2x", "速度: 2×" },
            { "header.speed_skip", "速度: スキップ" },
            { "header.decks", "デッキ" },
            { "header.rematch", "再戦" },
            { "header.close", "閉じる" },

            // Stage badges & slots
            { "slot.drop_here", "ここに置く" },
            { "badge.rested", "↻ お休み" },
            { "badge.oshi_used", "推し済 ✓" },
            { "badge.sp_used", "SP済" },
            { "badge.atk_fmt", "{0} アーツ" },
            { "badge.no_unrest", "起きない" },
            { "badge.armed", "発動待機" },
            { "badge.dmg_ko", "−{0}{1} · ダウン!" },
            { "badge.dmg_weak", "−{0}{1} (+{2})" },
            { "badge.dmg_hp", "−{0}{1} HP" },

            // Playmat & Hand
            { "playmat.opp_hand", "{0}  ·  手札 {1}" },
            { "playmat.opp_hand_default", "相手 · 手札 0" },
            { "playmat.you", "あなた" },
            { "playmat.opponent", "相手" },
            { "hand.badge", "手札 · {0}" },
            { "hand.inspect_badge", "確認中 · {0}" },

            // Midline status & effect banner
            { "midline.action_required", "行動を選択" },
            { "midline.you_go_1st", "あなたが先攻" },
            { "midline.you_go_2nd", "あなたが後攻" },
            { "midline.revealed", "公開カード" },
            { "midline.click_recipient", "{0} · 付けるホロメンを選択" },
            { "midline.bot_playing", "{0} が思考中…" },
            { "midline.target_hint", "{0} · 光っている対象をクリック" },
            { "midline.end_main", "メイン\n終了" },
            { "midline.end_perf", "ターン\n終了" },
            { "midline.confirm_end", "本当に\n終了？" },
            { "midline.rematch_options", "再戦オプション" },
            { "midline.cancel_esc", "キャンセル (Esc)" },

            // Global action button shortcuts
            { "global.finish_setup", "配置を完了" },
            { "global.keep_hand", "キープ" },
            { "global.mulligan", "マリガン" },
            { "global.confirm", "確定" },
            { "global.cancel", "キャンセル" },
            { "global.archive_3_hp", "パワー3枚アーカイブ" },
            { "global.archive_2nd_hp", "パワーもう1枚" },
            { "global.archive_1_hp", "パワー1枚アーカイブ" },
            { "global.mill_top_2", "山札上2枚落とす" },
            { "global.mill_top_1", "山札上1枚落とす" },
            { "global.return_hatotaurus", "ハトタウロスを戻す" },

            // Context menu actions
            { "ctx.actions", "アクション" },
            { "ctx.no_actions", "実行できるアクションがありません" },
            { "ctx.baton_pass", "バトンタッチ" },
            { "ctx.swap_to_center", "センターと交代" },
            { "ctx.bloom", "ブルーム" },
            { "ctx.collab", "コラボ" },
            { "ctx.deploy", "場に出す" },
            { "ctx.set_center", "センターに置く" },
            { "ctx.set_back", "バックに置く" },
            { "ctx.to_center", "センターへ" },
            { "ctx.play", "使う" },
            { "ctx.play_archive_cheer", "使う (エール破棄)" },
            { "ctx.attach", "付ける" },
            { "ctx.oshi_skill", "推しスキル" },
            { "ctx.sp_skill", "SP推しスキル" },
            { "ctx.stage_skill", "ステージスキル" },
            { "ctx.move_cheer", "エール移動" },
            { "ctx.return_item", "{0}を戻す" },
            { "ctx.attach_item", "{0}を付ける" },
            { "ctx.to_back", "バックへ" },
            { "ctx.deal_20", "20ダメージ" },
            { "ctx.swap_center", "センター交代" },
            { "ctx.select_target", "対象を選択" },
            { "ctx.attach_cheer", "エールを付ける" },
            { "ctx.select", "選択" },
            { "ctx.archive_1_cheer", "エールを1枚アーカイブ" },
            { "ctx.no_fan_archive", "アーカイブにファンなし (効果なし)" },
            { "ctx.archive_cheer_zone", "{0}を破棄 · {1}" },
            { "ctx.cancel", "キャンセル" },
            { "art.numbered", "アーツ {0}" },
            { "art.free", "コストなし" },

            // Inspector & Card Detail Modal
            { "inspector.preview", "プレビュー" },
            { "inspector.pin", "固定" },
            { "inspector.pinned", "固定中" },
            { "inspector.card_preview", "カードプレビュー" },
            { "inspector.skills_effects", "スキル・効果" },
            { "inspector.arts", "アーツ" },
            { "inspector.cheer_none", "付いているエール: なし" },
            { "inspector.life_fmt", "ライフ {0}" },
            { "inspector.bp_fmt", "バトン {0}" },
            { "card.no_extra_text", "追加のテキストはありません。" },
            { "detail.back_to_host", "← {0} に戻る" },
            { "detail.host_default", "元のカード" },
            { "detail.close_esc", "閉じる (Esc)" },
            { "detail.equipped_attachment", "装備中のサポート" },
            { "detail.card_details", "カード詳細" },
            { "detail.buzz_meta", " · Buzz (ライフ -2)" },
            { "detail.baton_meta", " · バトン {0}" },
            { "detail.cheer_prefix", "エール: " },
            { "detail.also_blue", " (青としても扱う)" },
            { "detail.arts_buff", "アーツ {0}" },
            { "detail.wont_unrest", "次のリセットで起きない" },
            { "detail.chicken_armed", "チキン温め会場 待機中" },
            { "detail.equipped_prefix", "装備中: " },
            { "detail.attachments_none", "装備カード: なし" },
            { "detail.no_tools_mascots_fans", "ツール / マスコット / ファンなし" },
            { "detail.tags_label", "タグ:" },
            { "detail.baton_pass_label", "バトンタッチ:" },
            { "detail.baton_pass_cheer", "エール {0}" },
            { "detail.buzz_trait", "<b><color=#BE123C>Buzzホロメン</color></b> (ダウン時ライフ -2)" },
            { "detail.attached_section", "装備中のツール / マスコット / ファン  ({0})" },
            { "detail.click_inspect", "クリックしてカード詳細を見る ▸" },
            { "detail.base_dmg", "(素点 {0})" },
            { "detail.live_cost", "現在のコスト: {0}" },
            { "detail.printed_cost", "(元のコスト: {0})" },
            { "detail.live_vs_opp", "相手への予測: {0}" },

            // Match Log Drawer
            { "log.title", "対戦ログ" },
            { "log.live", "ライブ" },
            { "log.events", "{0} 件" },
            { "log.opening", "対戦開始" },
            { "log.pill_opening", "● ログ · 対戦開始 ▸" },

            // Playback event descriptions
            { "ev.attack", "{0} · アーツ{1} ({2} → {3})" },
            { "ev.effect_damage", "{0} が {2} に特殊ダメージ {1}" },
            { "ev.heal", "{0} が {2} のHPを +{1} 回復" },
            { "ev.die_roll", "{0} のサイコロ: {1}" },
            { "ev.die_roll_mod", "{0} のサイコロ: {1} → {2}" },
            { "ev.mill", "{0} がデッキから {1} をアーカイブ" },
            { "ev.top_card", "一番上のカード" },
            { "ev.cheer", "{0} が {1} を {2} に付けた" },
            { "ev.draw_one", "{0} がカードを1枚引いた" },
            { "ev.draw_many", "{0} がカードを{1}枚引いた" },
            { "ev.holopower_one", "{0} がホロパワーに1枚置いた" },
            { "ev.holopower_many", "{0} がホロパワーに{1}枚置いた" },
            { "ev.reveal", "{0} が {1} を公開" },
            { "ev.reveal_hand", "{0} が {1} を公開 → 手札" },
            { "ev.a_card", "カード" },
            { "ev.deploy", "{0} が {1} を {2} に出した" },
            { "ev.bloom", "{0} が {2} を {1} にブルーム" },
            { "ev.support", "{0} が {1} を使用" },
            { "ev.move", "{0} が {1} → {2} に移動" },
            { "ev.swap", "{0} が {1} ↔ {2} を交代" },
            { "ev.down", "{0} がダウン！" },
            { "ev.forced_mulligan", "Debutなし！{0} 強制マリガン ({1}回目)" },

            // AI Win Rate HUD
            { "hud.ai_win_rate", "AI 予想勝率" },
            { "hud.ai_win_pending", "AI 思考待ち…" },
            { "hud.ai_win_fmt", "{0}%" },
            { "ev.die_pill", "出目: {0}" },
            { "ev.die_pill_mod", "出目: {0} → {1}" },

            // Archive Modal
            { "archive.title", "{0} のアーカイブ · {1} 枚" },
            { "archive.summary", "ホロメン: {0}  ·  サポート: {1}  ·  エール: {2}" },
            { "archive.tag_sake", "#ラミィのお酒サポート: {0}" },
            { "archive.tag_culture", "#文化サポート: {0}" },
            { "archive.tag_gamers", "#ゲーマーズ: {0}" },

            // Search / Draft Picker Modal
            { "search.title_default", "カードを選択" },
            { "search.bottom_default", "デッキの下に戻す順番を選んでください（上から順）。" },
            { "search.replace_power_default", "ホロパワーに置くカードを選んでください。" },
            { "search.hint", "ホバーでプレビュー  ·  右クリックで詳細表示" },
            { "search.top_order", "山札上 · {0}" },
            { "search.bottom_order", "山札下 · {0}" },
            { "search.selected", "✓ 選択済み" },
            { "search.restart", "やり直す" },
            { "search.next_order", "次へ: 残りの順番" },

            // Cheer Transfer Modal
            { "transfer.title_default", "エール付け替え" },
            { "transfer.subtitle_default", "1. 移動先のホロメンを選択   ·   2. 移動するエール枚数を選択" },
            { "transfer.dest_header", "移動先ホロメン" },
            { "transfer.src_header", "移動するエール" },
            { "transfer.selected_cap", "選択中: {0} / {1} 枚" },
            { "transfer.selected_uncapped", "選択中: {0} 枚" },
            { "transfer.move_all", "すべて移動" },
            { "transfer.reset", "リセット" },
            { "transfer.skip", "スキップ (0枚)" },
            { "transfer.confirm", "付け替え確定 ({0})" },
            { "transfer.cheer_count", "エール {0}" },
            { "transfer.cheer_arrow", "{0} → {1} 枚" },
            { "transfer.avail", "{0}エール  ·  残り {1} 枚" },
            { "transfer.max", "最大" },
            { "transfer.none_eligible", "このホロメンへ移動できるエールが他にありません。" },

            // Rematch / Match Setup Modal
            { "rematch.title", "対戦・設定オプション" },
            { "rematch.header_fmt", "対戦設定 · シード {0} · {1} vs {2}" },
            { "rematch.keep_playing", "対戦に戻る" },
            { "rematch.seed42", "デモ · シード 42" },
            { "rematch.fresh_shuffle", "新規シャッフル" },
            { "rematch.your_deck", "自分デッキ: {0} ▸" },
            { "rematch.opp_deck", "相手デッキ: {0} ▸" },
            { "rematch.swap_decks", "デッキを入れ替え" },
            { "rematch.swap_decks_seed", "デッキ交代 · シード {0} 再戦" },
            { "rematch.view_decks", "デッキリストを見る" },
            { "rematch.lang_header", "表示言語 / Language" },
            { "rematch.bot_header", "AI 対戦相手を選択" },
            { "rematch.bot_active", "✓ 選択中: {0}" },
            { "rematch.bot_play_vs", "対戦する: {0}" },
            { "bot.ppo_v2", "HolobotNet-v2 Transformer (最強)" },
            { "bot.heuristic", "汎用ヒューリスティック AI (全デッキ)" },

            // Deck List Modal
            { "decks.title", "デッキリスト一覧" },
            { "decks.hint", "カードにカーソルを合わせると左側に詳細プレビューが表示されます。" },
            { "decks.badge_you", " (自分)" },
            { "decks.badge_opp", " (相手)" },
            { "decks.role_you", "  ·  現在使用中のデッキ" },
            { "decks.role_opp", "  ·  現在の相手デッキ" },
            { "decks.meta_fmt", "推し 1 ({0})  ·  メイン {1}枚 ({2}種)  ·  エール {3}枚 ({4})" },
            { "decks.play_this", "このデッキで遊ぶ" },
            { "decks.playing_this", "✓ 使用中のデッキ" },
            { "decks.set_opp", "相手デッキに設定" },
            { "decks.current_opp", "✓ 現在の相手デッキ" },
            { "decks.sec_oshi", "推しホロメン (1)" },
            { "decks.sec_main", "メインデッキ ({0})" },
            { "decks.sec_cheer", "エールデッキ ({0})" },

            // Status & Faults
            { "status.opening", "対戦テーブルを準備しています…" },
            { "status.cannot_open", "テーブルを開けませんでした" },
            { "status.reconnect", "再接続" },
            { "status.timeout", "シミュレーターから30秒以内に応答がありませんでした。" },
            { "status.process_closed", "対戦プロセスが終了しました。再接続してください。" },
            { "status.incomplete", "対戦データの応答が不完全です。" },

            // Main Menu
            { "menu.subtitle", "hololive OFFICIAL CARD GAME · AI対戦テーブル" },
            { "menu.your_deck_tag", "自分デッキ" },
            { "menu.opp_deck_tag", "相手デッキ" },
            { "menu.inspect_deck", "内容を見る" },
            { "menu.random", "ランダム" },
            { "menu.swap_matchup", "⇄ デッキ入替" },
            { "menu.random_matchup", "ランダム対戦" },
            { "menu.ai_section", "AI 対戦相手" },
            { "menu.bot_ppo_v2_desc", "自己対戦リーグで学習した Transformer ニューラルAI" },
            { "menu.bot_heuristic_desc", "軽快に遊べるルールベース汎用AI" },
            { "menu.seed_section", "シャッフル設定" },
            { "menu.seed_random", "毎回ランダムシード" },
            { "menu.seed_demo42", "デモ用シード 42" },
            { "menu.session_record", "今回の戦績  ·  {0}勝  {1}敗" },
            { "menu.start_match", "▶  新しい対戦を始める" },
            { "menu.resume_match", "進行中の対戦に戻る" },
            { "menu.view_all_decks", "全デッキリストを見る ({0})" },
            { "menu.loading_decks", "デッキデータを読み込み中…" },
            { "menu.click_oshi_hint", "推しカードをクリックで詳細表示" },
            { "menu.back_to_menu", "メインメニュー" },
            { "menu.play_again_fresh", "新規シャッフルで再戦" },
            { "menu.choose_decks_title", "デッキ選択" },
            { "menu.choose_decks_sub", "自分と相手のデッキを選んで、新しい対戦を始めましょう。" },
            { "menu.back", "← 戻る" },
            { "menu.launch_match", "▶  対戦開始" },
            { "menu.ai_short_ppo", "PPO-v2" },
            { "menu.ai_short_heur", "汎用AI" },
            { "menu.ai_pill_fmt", "AI: {0}" },
            { "decks.select_your_deck", "自分デッキに選ぶ" },
            { "decks.selected_your_deck", "✓ 選択中 (自分デッキ)" },
            { "decks.select_opp_deck", "相手デッキに選ぶ" },
            { "decks.selected_opp_deck", "✓ 選択中 (相手デッキ)" },
        };

        // =========================================================================
        // Traditional Chinese Table (繁體中文 - Taiwan/HK hololive OCG terminology)
        // =========================================================================
        static readonly Dictionary<string, string> ZhTwTable = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            // Phases
            { "phase.reset", "重置" },
            { "phase.draw", "抽牌" },
            { "phase.cheer", "應援" },
            { "phase.main", "主要" },
            { "phase.performance", "演出" },
            { "phase.end", "結束" },
            { "phase.setup", "準備" },

            // Zones & Piles
            { "zone.center", "中央" },
            { "zone.collab", "聯動" },
            { "zone.oshi", "推" },
            { "zone.back", "後台" },
            { "zone.hand", "手牌" },
            { "pile.deck", "牌組" },
            { "pile.power", "力量" },
            { "pile.archive", "棄牌區" },
            { "pile.cheer", "應援" },
            { "pile.life", "生命" },

            // Colors
            { "color.white", "白" },
            { "color.green", "綠" },
            { "color.red", "紅" },
            { "color.blue", "藍" },
            { "color.purple", "紫" },
            { "color.yellow", "黃" },
            { "color.any", "無色" },
            { "color.none", "無" },

            // Card types & subtypes
            { "type.holomem", "Holomem" },
            { "type.support", "支援卡" },
            { "type.oshi", "推Holomem" },
            { "type.cheer", "應援卡" },
            { "subtype.item", "道具" },
            { "subtype.event", "事件" },
            { "subtype.tool", "裝備" },
            { "subtype.mascot", "吉祥物" },
            { "subtype.fan", "粉絲" },
            { "subtype.staff", "工作人員" },

            // Header
            { "header.opening_table", "載入對戰桌中" },
            { "header.opening_setup", "開場準備" },
            { "header.setup_first", "準備 · 你先攻" },
            { "header.setup_second", "準備 · 你後攻" },
            { "header.turn_active", "第 {0} 回合 · {1}" },
            { "header.seed", "種子碼 {0}" },
            { "header.speed_1x", "速度: 1×" },
            { "header.speed_2x", "速度: 2×" },
            { "header.speed_skip", "速度: 跳過" },
            { "header.decks", "牌組" },
            { "header.rematch", "重賽" },
            { "header.close", "關閉" },

            // Stage badges & slots
            { "slot.drop_here", "放至這裡" },
            { "badge.rested", "↻ 休息" },
            { "badge.oshi_used", "推技已用" },
            { "badge.sp_used", "SP已用" },
            { "badge.atk_fmt", "{0} 藝能" },
            { "badge.no_unrest", "無法重置" },
            { "badge.armed", "待命中" },
            { "badge.dmg_ko", "−{0}{1} · 擊倒!" },
            { "badge.dmg_weak", "−{0}{1} (+{2})" },
            { "badge.dmg_hp", "−{0}{1} HP" },

            // Playmat & Hand
            { "playmat.opp_hand", "{0}  ·  手牌 {1}" },
            { "playmat.opp_hand_default", "對手 · 手牌 0" },
            { "playmat.you", "你" },
            { "playmat.opponent", "對手" },
            { "hand.badge", "手牌 · {0}" },
            { "hand.inspect_badge", "檢視 · {0}" },

            // Midline status & effect banner
            { "midline.action_required", "需要操作" },
            { "midline.you_go_1st", "你先攻" },
            { "midline.you_go_2nd", "你後攻" },
            { "midline.revealed", "翻開應援" },
            { "midline.click_recipient", "{0} · 點選要附加的成員" },
            { "midline.bot_playing", "{0} 思考中…" },
            { "midline.target_hint", "{0} · 請點選發光的目標" },
            { "midline.end_main", "結束\n主要" },
            { "midline.end_perf", "結束\n回合" },
            { "midline.confirm_end", "確認\n結束？" },
            { "midline.rematch_options", "重賽選項" },
            { "midline.cancel_esc", "取消 (Esc)" },

            // Global action button shortcuts
            { "global.finish_setup", "完成配置" },
            { "global.keep_hand", "保留手牌" },
            { "global.mulligan", "重抽手牌" },
            { "global.confirm", "確認" },
            { "global.cancel", "取消" },
            { "global.archive_3_hp", "棄置3張力量" },
            { "global.archive_2nd_hp", "再棄1張力量" },
            { "global.archive_1_hp", "棄置1張力量" },
            { "global.mill_top_2", "棄牌組頂2張" },
            { "global.mill_top_1", "棄牌組頂1張" },
            { "global.return_hatotaurus", "放回鳩頭牛" },

            // Context menu actions
            { "ctx.actions", "行動" },
            { "ctx.no_actions", "目前沒有可用行動" },
            { "ctx.baton_pass", "交棒" },
            { "ctx.swap_to_center", "交換至中央" },
            { "ctx.bloom", "綻放" },
            { "ctx.collab", "聯動" },
            { "ctx.deploy", "登場" },
            { "ctx.set_center", "設為中央" },
            { "ctx.set_back", "放至後台" },
            { "ctx.to_center", "移至中央" },
            { "ctx.play", "使用" },
            { "ctx.play_archive_cheer", "使用 (棄置應援)" },
            { "ctx.attach", "裝備" },
            { "ctx.oshi_skill", "推技能" },
            { "ctx.sp_skill", "SP推技能" },
            { "ctx.stage_skill", "舞台技能" },
            { "ctx.move_cheer", "移動應援" },
            { "ctx.return_item", "放回 {0}" },
            { "ctx.attach_item", "附加 {0}" },
            { "ctx.to_back", "退回後台" },
            { "ctx.deal_20", "造成20傷害" },
            { "ctx.swap_center", "交換中央" },
            { "ctx.select_target", "選擇目標" },
            { "ctx.attach_cheer", "附加應援" },
            { "ctx.select", "選擇" },
            { "ctx.archive_1_cheer", "棄置 1 張應援" },
            { "ctx.no_fan_archive", "棄牌區沒有粉絲 (無效果)" },
            { "ctx.archive_cheer_zone", "棄置 {0} · {1}" },
            { "ctx.cancel", "取消" },
            { "art.numbered", "藝能 {0}" },
            { "art.free", "無費用" },

            // Inspector & Card Detail Modal
            { "inspector.preview", "卡牌預覽" },
            { "inspector.pin", "釘選" },
            { "inspector.pinned", "已釘選" },
            { "inspector.card_preview", "卡牌預覽" },
            { "inspector.skills_effects", "技能與效果" },
            { "inspector.arts", "藝能" },
            { "inspector.cheer_none", "附加應援: 無" },
            { "inspector.life_fmt", "生命 {0}" },
            { "inspector.bp_fmt", "交棒 {0}" },
            { "card.no_extra_text", "無額外效果文字。" },
            { "detail.back_to_host", "← 返回 {0}" },
            { "detail.host_default", "主卡" },
            { "detail.close_esc", "關閉 (Esc)" },
            { "detail.equipped_attachment", "已裝備支援卡" },
            { "detail.card_details", "卡牌詳細資訊" },
            { "detail.buzz_meta", " · Buzz (生命 -2)" },
            { "detail.baton_meta", " · 交棒 {0}" },
            { "detail.cheer_prefix", "應援: " },
            { "detail.also_blue", " (亦視為藍)" },
            { "detail.arts_buff", "藝能 {0}" },
            { "detail.wont_unrest", "下回合重置不會醒來" },
            { "detail.chicken_armed", "炸雞保溫會場 待命中" },
            { "detail.equipped_prefix", "已裝備: " },
            { "detail.attachments_none", "裝備與狀態: 無" },
            { "detail.no_tools_mascots_fans", "無裝備 / 吉祥物 / 粉絲" },
            { "detail.tags_label", "標籤:" },
            { "detail.baton_pass_label", "交棒費用:" },
            { "detail.baton_pass_cheer", "{0} 應援" },
            { "detail.buzz_trait", "<b><color=#BE123C>Buzz 成員</color></b> (倒下時生命 -2)" },
            { "detail.attached_section", "已裝備的裝備 / 吉祥物 / 粉絲  ({0})" },
            { "detail.click_inspect", "點擊檢視完整卡牌 ▸" },
            { "detail.base_dmg", "(基礎 {0})" },
            { "detail.live_cost", "目前費用: {0}" },
            { "detail.printed_cost", "(原印: {0})" },
            { "detail.live_vs_opp", "對敵預估: {0}" },

            // Match Log Drawer
            { "log.title", "對戰紀錄" },
            { "log.live", "即時" },
            { "log.events", "{0} 筆" },
            { "log.opening", "對戰開始" },
            { "log.pill_opening", "● 紀錄 · 對戰開始 ▸" },

            // Playback event descriptions
            { "ev.attack", "{0} · 藝能{1} ({2} → {3})" },
            { "ev.effect_damage", "{0} 對 {2} 造成 {1} 特殊傷害" },
            { "ev.heal", "{0} 為 {2} 回復 +{1} HP" },
            { "ev.die_roll", "{0} 擲出 {1}" },
            { "ev.die_roll_mod", "{0} 擲出 {1} → {2}" },
            { "ev.mill", "{0} 從牌組棄置了 {1}" },
            { "ev.top_card", "牌組頂端卡" },
            { "ev.cheer", "{0} 將 {1} 附加至 {2}" },
            { "ev.draw_one", "{0} 抽了 1 張牌" },
            { "ev.draw_many", "{0} 抽了 {1} 張牌" },
            { "ev.holopower_one", "{0} 放置 1 張牌 → 力量區" },
            { "ev.holopower_many", "{0} 放置 {1} 張牌 → 力量區" },
            { "ev.reveal", "{0} 公開了 {1}" },
            { "ev.reveal_hand", "{0} 公開 {1} → 手牌" },
            { "ev.a_card", "1 張牌" },
            { "ev.deploy", "{0} 將 {1} 登場至 {2}" },
            { "ev.bloom", "{0} 將 {2} 綻放為 {1}" },
            { "ev.support", "{0} 使用了 {1}" },
            { "ev.move", "{0} 移動 {1} → {2}" },
            { "ev.swap", "{0} 交換 {1} ↔ {2}" },
            { "ev.down", "{0} 被擊倒了！" },
            { "ev.forced_mulligan", "手牌無 Debut！{0} 強制重抽 (第{1}次)" },

            // AI Win Rate HUD
            { "hud.ai_win_rate", "AI 預期勝率" },
            { "hud.ai_win_pending", "等待 AI 評估…" },
            { "hud.ai_win_fmt", "{0}%" },
            { "ev.die_pill", "骰子: {0}" },
            { "ev.die_pill_mod", "骰子: {0} → {1}" },

            // Archive Modal
            { "archive.title", "{0} 的棄牌區 · {1} 張" },
            { "archive.summary", "成員: {0}  ·  支援卡: {1}  ·  應援: {2}" },
            { "archive.tag_sake", "#菈米的酒支援卡: {0}" },
            { "archive.tag_culture", "#文化支援卡: {0}" },
            { "archive.tag_gamers", "#Gamers: {0}" },

            // Search / Draft Picker Modal
            { "search.title_default", "選擇卡牌" },
            { "search.bottom_default", "請依序選擇放回牌組底部的卡牌（最先選的在較上方）。" },
            { "search.replace_power_default", "請選擇一張牌放入力量區。" },
            { "search.hint", "游標懸停預覽  ·  右鍵點擊檢視詳細資訊" },
            { "search.top_order", "牌組頂 · {0}" },
            { "search.bottom_order", "牌組底 · {0}" },
            { "search.selected", "✓ 已選擇" },
            { "search.restart", "重新選擇" },
            { "search.next_order", "下一步: 排列餘牌" },

            // Cheer Transfer Modal
            { "transfer.title_default", "轉移應援" },
            { "transfer.subtitle_default", "1. 選擇目標成員   ·   2. 選擇要移動的應援數量" },
            { "transfer.dest_header", "目標成員" },
            { "transfer.src_header", "要轉移的應援" },
            { "transfer.selected_cap", "已選: {0} / {1} 張應援" },
            { "transfer.selected_uncapped", "已選: {0} 張應援" },
            { "transfer.move_all", "全部移動" },
            { "transfer.reset", "重設" },
            { "transfer.skip", "跳過 (移動 0)" },
            { "transfer.confirm", "確認轉移 ({0})" },
            { "transfer.cheer_count", "{0} 應援" },
            { "transfer.cheer_arrow", "{0} → {1} 應援" },
            { "transfer.avail", "{0}應援  ·  可用 {1} 張" },
            { "transfer.max", "最大" },
            { "transfer.none_eligible", "其他成員上沒有可轉移至此目標的應援。" },

            // Rematch / Match Setup Modal
            { "rematch.title", "對戰與語言設定" },
            { "rematch.header_fmt", "對戰設定 · 種子碼 {0} · {1} vs {2}" },
            { "rematch.keep_playing", "繼續對戰" },
            { "rematch.seed42", "示範 · 種子碼 42" },
            { "rematch.fresh_shuffle", "重新隨機洗牌" },
            { "rematch.your_deck", "你的牌組: {0} ▸" },
            { "rematch.opp_deck", "對手牌組: {0} ▸" },
            { "rematch.swap_decks", "互換牌組" },
            { "rematch.swap_decks_seed", "互換牌組 · 重賽種子碼 {0}" },
            { "rematch.view_decks", "檢視牌組列表" },
            { "rematch.lang_header", "顯示語言 / Language" },
            { "rematch.bot_header", "選擇 AI 對手策略" },
            { "rematch.bot_active", "✓ 目前啟用: {0}" },
            { "rematch.bot_play_vs", "對戰: {0}" },
            { "bot.ppo_v2", "HolobotNet-v2 Transformer (最強)" },
            { "bot.heuristic", "通用啟發式 AI (全牌組)" },

            // Deck List Modal
            { "decks.title", "目前牌組列表" },
            { "decks.hint", "將游標移至任一張卡牌上，即可於左側檢視卡牌效果。" },
            { "decks.badge_you", " (你)" },
            { "decks.badge_opp", " (對手)" },
            { "decks.role_you", "  ·  目前使用中" },
            { "decks.role_opp", "  ·  目前對手牌組" },
            { "decks.meta_fmt", "1 推 ({0})  ·  {1} 主牌組 ({2} 種)  ·  {3} 應援 ({4})" },
            { "decks.play_this", "使用此牌組" },
            { "decks.playing_this", "✓ 目前使用中" },
            { "decks.set_opp", "設為對手牌組" },
            { "decks.current_opp", "✓ 目前對手牌組" },
            { "decks.sec_oshi", "推 Holomem (1)" },
            { "decks.sec_main", "主牌組 ({0})" },
            { "decks.sec_cheer", "應援牌組 ({0})" },

            // Status & Faults
            { "status.opening", "正在開啟對戰桌…" },
            { "status.cannot_open", "無法開啟對戰桌" },
            { "status.reconnect", "重新連線" },
            { "status.timeout", "模擬器超過 30 秒未回應。" },
            { "status.process_closed", "對戰程序已關閉，請重新連線以繼續。" },
            { "status.incomplete", "收到的對戰資料不完整。" },

            // Main Menu
            { "menu.subtitle", "hololive OFFICIAL CARD GAME · AI 對戰桌" },
            { "menu.your_deck_tag", "你的牌組" },
            { "menu.opp_deck_tag", "對手牌組" },
            { "menu.inspect_deck", "檢視牌表" },
            { "menu.random", "隨機" },
            { "menu.swap_matchup", "⇄ 互換牌組" },
            { "menu.random_matchup", "隨機對戰" },
            { "menu.ai_section", "AI 對手策略" },
            { "menu.bot_ppo_v2_desc", "透過聯盟自我對弈訓練的 Transformer 神經網路 AI" },
            { "menu.bot_heuristic_desc", "反應快速的規則型通用 AI，適合輕鬆測試" },
            { "menu.seed_section", "洗牌模式" },
            { "menu.seed_random", "每次全新隨機種子" },
            { "menu.seed_demo42", "示範種子碼 42" },
            { "menu.session_record", "本次戰績  ·  {0}勝  {1}敗" },
            { "menu.start_match", "▶  開始新對戰" },
            { "menu.resume_match", "返回目前對戰" },
            { "menu.view_all_decks", "檢視全部牌組 ({0})" },
            { "menu.loading_decks", "正在載入牌組資料…" },
            { "menu.click_oshi_hint", "點擊推卡檢視完整技能" },
            { "menu.back_to_menu", "回主選單" },
            { "menu.play_again_fresh", "重新洗牌再戰" },
            { "menu.choose_decks_title", "選擇牌組" },
            { "menu.choose_decks_sub", "選擇你的牌組與對手牌組，開始全新隨機種子對戰。" },
            { "menu.back", "← 返回" },
            { "menu.launch_match", "▶  開始對戰" },
            { "menu.ai_short_ppo", "PPO-v2" },
            { "menu.ai_short_heur", "規則AI" },
            { "menu.ai_pill_fmt", "AI: {0}" },
            { "decks.select_your_deck", "選為你的牌組" },
            { "decks.selected_your_deck", "✓ 已選 (你的牌組)" },
            { "decks.select_opp_deck", "選為對手牌組" },
            { "decks.selected_opp_deck", "✓ 已選 (對手牌組)" },
        };
    }
}
