"""Unit tests for Holobot Japanese (ja) & Traditional Chinese (zh_tw) desktop bridge localization."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from desktop_bridge import Match, event_line, serialize_deck_summaries
from engine.i18n import (
    SPECIFIC_BANNERS_JA,
    SPECIFIC_BANNERS_ZH_TW,
    format_cheer_transfer_attack_subtitle,
    format_cheer_transfer_hololis_subtitle,
    format_cheer_transfer_title,
    format_cost_code,
    format_damage_breakdown,
    format_draft_strings,
    format_end_reason,
    load_card_names_by_lang,
)

CARDS_JSON = Path(__file__).resolve().parents[2] / "Assets/StreamingAssets/Cards/cards.json"


class I18nTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names_by_lang = load_card_names_by_lang(CARDS_JSON)

    def test_cards_json_names_loaded_for_all_languages(self):
        self.assertEqual(len(self.names_by_lang["en"]), 121)
        self.assertEqual(len(self.names_by_lang["ja"]), 121)
        self.assertEqual(len(self.names_by_lang["zh_tw"]), 121)
        self.assertEqual(self.names_by_lang["ja"]["hSD01-001"], "ときのそら")
        self.assertEqual(self.names_by_lang["zh_tw"]["hSD01-001"], "時乃空")
        self.assertEqual(self.names_by_lang["ja"]["hBP08-039"], "モココ・アビスガード")
        self.assertEqual(self.names_by_lang["zh_tw"]["hBP08-039"], "莫可可·阿比斯加德")

    def test_live_set_lang_preserves_version_and_switches_all_fields(self):
        m = Match(
            42,
            self.names_by_lang["en"],
            paced=False,
            human="A",
            policy="heuristic",
            human_deck="lamy",
            bot_deck="mio",
            lang="en",
            names_by_lang=self.names_by_lang,
        )
        en_snap = m.snapshot()
        v0 = en_snap["version"]
        self.assertEqual(en_snap["humanName"], "Lamy")
        self.assertEqual(en_snap["botName"], "Mio")

        ja_snap = m.set_lang("ja")
        self.assertEqual(ja_snap["version"], v0)
        self.assertEqual(ja_snap["boardEvents"], [])
        self.assertEqual(ja_snap["humanName"], "雪花ラミィ")
        self.assertEqual(ja_snap["botName"], "大神ミオ")
        self.assertTrue(any("キープ" in o["label"] or "先攻" in o["label"] for o in ja_snap["options"]))
        self.assertTrue(ja_snap["effectBannerText"])
        self.assertTrue(any("雪花ラミィ" in d["name"] for d in ja_snap["decks"]))
        self.assertTrue(any("先攻" in ln or "キープ" in ln or "マリガン" in ln for ln in ja_snap["log"]))

        zh_snap = m.set_lang("zh_tw")
        self.assertEqual(zh_snap["version"], v0)
        self.assertEqual(zh_snap["boardEvents"], [])
        self.assertEqual(zh_snap["humanName"], "雪花菈米")
        self.assertEqual(zh_snap["botName"], "大神澪")
        self.assertTrue(any("保留" in o["label"] or "先攻" in o["label"] for o in zh_snap["options"]))
        self.assertTrue(zh_snap["effectBannerText"])
        self.assertTrue(any("雪花菈米" in d["name"] for d in zh_snap["decks"]))
        self.assertTrue(any("先攻" in ln or "保留" in ln or "重抽" in ln for ln in zh_snap["log"]))

        # Switching back to EN matches original snapshot cleanly
        back_en = m.set_lang("en")
        self.assertEqual(back_en["humanName"], en_snap["humanName"])
        self.assertEqual(back_en["effectBannerText"], en_snap["effectBannerText"])

    def test_event_lines_localized_across_all_three_languages(self):
        dn_en = {"A": "Sora", "B": "AZKi"}
        dn_ja = {"A": "ときのそら", "B": "AZKi"}
        dn_zh = {"A": "時乃空", "B": "AZKi"}
        sample_events = [
            {"type": "attack", "player_id": "A", "attacker": "hSD01-005", "source": "Center", "target": "Center", "damage": 80, "base_damage": 50, "bonus": 30, "weakness_bonus": 0},
            {"type": "effect_damage", "player_id": "A", "target_player": "B", "target_card": "hSD01-008", "zone": "Center", "damage": 20},
            {"type": "cheer_attached", "player_id": "A", "card_number": "hY01-001", "zone": "Center"},
            {"type": "member_bloomed", "player_id": "A", "card_number": "hSD01-005", "zone": "Center"},
            {"type": "member_down", "player_id": "B", "card_number": "hSD01-008", "zone": "Center", "life_damage": 1},
            {"type": "oshi_skill_used", "player_id": "A", "effect_id": "hSD01-001.oshi"},
            {"type": "turn_started", "player_id": "A", "turn": 3},
            {"type": "choose_first_player"},
            {"type": "setup_preview_complete"},
            {"type": "deck_reset_shuffle", "player_id": "A", "both": True, "include_archive": True},
        ]
        for ev in sample_events:
            s_en = event_line(ev, self.names_by_lang["en"], dn_en, "en")
            s_ja = event_line(ev, self.names_by_lang["ja"], dn_ja, "ja")
            s_zh = event_line(ev, self.names_by_lang["zh_tw"], dn_zh, "zh_tw")
            self.assertTrue(s_en and s_ja and s_zh)
            self.assertNotEqual(s_en, s_ja)
            self.assertNotEqual(s_en, s_zh)
            self.assertNotEqual(s_ja, s_zh)

    def test_banner_tables_parity_and_helpers(self):
        self.assertEqual(set(SPECIFIC_BANNERS_JA.keys()), set(SPECIFIC_BANNERS_ZH_TW.keys()))
        self.assertEqual(format_cost_code("", "ja"), "コストなし")
        self.assertEqual(format_cost_code("", "zh_tw"), "無費用")
        self.assertEqual(format_cost_code("WBN", "ja"), "白1 + 青1 + 無色1")
        self.assertEqual(format_cost_code("WBN", "zh_tw"), "白1 + 藍1 + 無色1")
        self.assertIn("特効", format_damage_breakdown(90, 20, "青×1", 10, 50, 170, False, "ja"))
        self.assertIn("弱點", format_damage_breakdown(90, 20, "藍×1", 10, 50, 170, False, "zh_tw"))
        self.assertEqual(format_end_reason("Life depleted (No cards remaining in Life Area)", "ja"), "ライフ0")
        self.assertEqual(format_end_reason("Life depleted (No cards remaining in Life Area)", "zh_tw"), "生命歸零")
        self.assertIn("エール付け替え", format_cheer_transfer_title("モココ", "art", "ja"))
        self.assertIn("轉移應援", format_cheer_transfer_title("莫可可", "art", "zh_tw"))
        self.assertIn("攻撃中", format_cheer_transfer_attack_subtitle("Center", 120, True, "ja"))
        self.assertIn("攻擊中", format_cheer_transfer_attack_subtitle("Center", 120, True, "zh_tw"))
        self.assertIn("移動 1/2", format_cheer_transfer_hololis_subtitle(False, "ja"))
        self.assertIn("移動 2/2", format_cheer_transfer_hololis_subtitle(True, "zh_tw"))
        ds_ja = format_draft_strings("take", {"max_take": 2}, {"take": []}, False, 3, "ja")
        ds_zh = format_draft_strings("bottom", {"max_take": 1}, {"take": [], "bottom": []}, True, 2, "zh_tw")
        self.assertIn("最大2枚", ds_ja["prompt"])
        self.assertIn("牌組頂", ds_zh["prompt"])

    def test_stdio_bridge_protocol_start_and_set_lang(self):
        bridge = Path(__file__).resolve().parents[1] / "desktop_bridge.py"
        cmds = [
            {"cmd": "start", "seed": 42, "paced": True, "human": "A", "humanDeck": "raden", "botDeck": "vivi", "policy": "heuristic", "lang": "ja"},
            {"cmd": "set_lang", "lang": "zh_tw"},
            {"cmd": "set_lang", "lang": "en"},
        ]
        proc = subprocess.run(
            [sys.executable, "-B", str(bridge), str(CARDS_JSON)],
            input="\n".join(json.dumps(c) for c in cmds) + "\n",
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["humanName"], "儒烏風亭らでん")
        self.assertEqual(lines[0]["botName"], "綺々羅々ヴィヴィ")
        self.assertEqual(lines[1]["humanName"], "儒烏風亭螺鈿")
        self.assertEqual(lines[1]["botName"], "綺綺羅羅薇薇")
        self.assertEqual(lines[2]["humanName"], "Raden")
        self.assertEqual(lines[2]["botName"], "Vivi")
        self.assertEqual(lines[0]["version"], lines[1]["version"])
        self.assertEqual(lines[1]["version"], lines[2]["version"])


if __name__ == "__main__":
    unittest.main()
