"""Runtime localization helpers for Holobot desktop bridge (EN, JA, ZH-TW).

Pure Python stdlib so the bundled Windows embeddable interpreter runs it offline.
English ('en') is the default and preserves exact historical strings for regression tests.
"""

import json
from pathlib import Path

SUPPORTED_LANGS = ("en", "ja", "zh_tw")


def normalize_lang(lang: str | None) -> str:
    if not lang:
        return "en"
    low = str(lang).strip().lower().replace("-", "_")
    if low in ("ja", "jp", "ja_jp"):
        return "ja"
    if low in ("zh_tw", "tc", "zh_hant", "zh_hk"):
        return "zh_tw"
    return "en"


def load_card_names_by_lang(cards_json_path: Path) -> dict[str, dict[str, str]]:
    """Load card_id -> localized display name maps for en, ja, zh_tw from Unity cards.json."""
    cards = json.loads(Path(cards_json_path).read_text(encoding="utf-8")).get("cards", [])
    en_map: dict[str, str] = {}
    ja_map: dict[str, str] = {}
    zh_map: dict[str, str] = {}
    for c in cards:
        cid = c["card_id"]
        en = c.get("display_name_en") or cid
        ja = c.get("name_ja") or en
        zh = c.get("display_name_zh_tw") or en
        en_map[cid] = en
        ja_map[cid] = ja
        zh_map[cid] = zh
    return {"en": en_map, "ja": ja_map, "zh_tw": zh_map}


SHORT_DECK_NAMES = {
    "en": {
        "start01_sora": "Sora",
        "start01_azki": "AZKi",
        "fuwamoco": "FUWAMOCO",
        "irys": "IRyS",
        "lamy": "Lamy",
        "raden": "Raden",
        "vivi": "Vivi",
        "mio": "Mio",
    },
    "ja": {
        "start01_sora": "ときのそら",
        "start01_azki": "AZKi",
        "fuwamoco": "FUWAMOCO",
        "irys": "IRyS",
        "lamy": "雪花ラミィ",
        "raden": "儒烏風亭らでん",
        "vivi": "綺々羅々ヴィヴィ",
        "mio": "大神ミオ",
    },
    "zh_tw": {
        "start01_sora": "時乃空",
        "start01_azki": "AZKi",
        "fuwamoco": "FUWAMOCO",
        "irys": "IRyS",
        "lamy": "雪花菈米",
        "raden": "儒烏風亭螺鈿",
        "vivi": "綺綺羅羅薇薇",
        "mio": "大神澪",
    },
}

FULL_DECK_NAMES = {
    "ja": {
        "start01_sora": "スタートデッキ01 - ときのそら",
        "start01_azki": "スタートデッキ01 - AZKi",
        "fuwamoco": "FUWAMOCO（赤／青）",
        "irys": "IRyS（白／紫）",
        "lamy": "雪花ラミィ（黄）",
        "raden": "儒烏風亭らでん（青）",
        "vivi": "綺々羅々ヴィヴィ（紫）",
        "mio": "大神ミオ（緑）",
    },
    "zh_tw": {
        "start01_sora": "起始牌組 01 - 時乃空",
        "start01_azki": "起始牌組 01 - AZKi",
        "fuwamoco": "FUWAMOCO（紅／藍）",
        "irys": "IRyS（白／紫）",
        "lamy": "雪花菈米（黃）",
        "raden": "儒烏風亭螺鈿（藍）",
        "vivi": "綺綺羅羅薇薇（紫）",
        "mio": "大神澪（綠）",
    },
}


def short_deck_name(slug: str, fallback: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    return SHORT_DECK_NAMES.get(l, SHORT_DECK_NAMES["en"]).get(slug, fallback)


def full_deck_name(slug: str, fallback: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    return FULL_DECK_NAMES.get(l, {}).get(slug, fallback)


def mirror_suffix(is_human: bool, lang: str = "en") -> str:
    l = normalize_lang(lang)
    if l == "ja":
        return " (自分)" if is_human else " (AI)"
    if l == "zh_tw":
        return " (你)" if is_human else " (AI)"
    return " (You)" if is_human else " (Bot)"


def format_zone(zone: str, lang: str = "en") -> str:
    if not zone:
        return ""
    l = normalize_lang(lang)
    if l == "en":
        return "Back" if zone.startswith("Back") else zone
    if zone == "Center":
        return "センター" if l == "ja" else "中央"
    if zone == "Collab":
        return "コラボ" if l == "ja" else "聯動"
    if zone == "Oshi":
        return "推し" if l == "ja" else "推"
    if zone.startswith("Back"):
        return "バック" if l == "ja" else "後台"
    if zone == "Stage":
        return "ステージ" if l == "ja" else "舞台"
    return zone


def format_zone_exact(zone: str, lang: str = "en") -> str:
    if not zone:
        return ""
    l = normalize_lang(lang)
    if l == "en":
        return zone
    if zone.startswith("Back") and len(zone) > 4:
        return ("バック" if l == "ja" else "後台") + zone[4:]
    return format_zone(zone, l)


def format_cost_code(cost_str: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    if not cost_str:
        return {"en": "Free", "ja": "コストなし", "zh_tw": "無費用"}[l]
    names_by_lang = {
        "en": {"W": "White", "G": "Green", "R": "Red", "B": "Blue", "P": "Purple", "Y": "Yellow", "N": "Any"},
        "ja": {"W": "白", "G": "緑", "R": "赤", "B": "青", "P": "紫", "Y": "黄", "N": "無色"},
        "zh_tw": {"W": "白", "G": "綠", "R": "紅", "B": "藍", "P": "紫", "Y": "黃", "N": "無色"},
    }
    cmap = names_by_lang[l]
    counts: dict[str, int] = {}
    order: list[str] = []
    for ch in cost_str:
        lbl = cmap.get(ch, ch)
        if lbl not in counts:
            counts[lbl] = 0
            order.append(lbl)
        counts[lbl] += 1
    if l == "en":
        return " + ".join(f"{counts[k]} {k}" for k in order)
    return " + ".join(f"{k}{counts[k]}" for k in order)


ABILITY_SLOTS = {
    "en": {
        "oshi": "Oshi Skill",
        "sp_oshi": "SP Oshi Skill",
        "stage_skill": "Stage Skill",
        "bloom": "Bloom Effect",
        "collab": "Collab Effect",
        "debut": "Debut Effect",
        "gift": "Gift",
        "art.1": "Art 1",
        "art.2": "Art 2",
        "ability.1": "Effect",
        "ability.2": "Effect 2",
        "perf_end": "Make-up",
    },
    "ja": {
        "oshi": "推しスキル",
        "sp_oshi": "SP推しスキル",
        "stage_skill": "ステージスキル",
        "bloom": "ブルームエフェクト",
        "collab": "コラボエフェクト",
        "debut": "デビューエフェクト",
        "gift": "ギフト",
        "art.1": "アーツ1",
        "art.2": "アーツ2",
        "ability.1": "効果",
        "ability.2": "効果2",
        "perf_end": "メイクアップ",
    },
    "zh_tw": {
        "oshi": "推技能",
        "sp_oshi": "SP推技能",
        "stage_skill": "舞台技能",
        "bloom": "綻放效果",
        "collab": "聯動效果",
        "debut": "出道效果",
        "gift": "天賦",
        "art.1": "藝能1",
        "art.2": "藝能2",
        "ability.1": "效果",
        "ability.2": "效果2",
        "perf_end": "彩妝",
    },
}


def format_ability_slot(ability: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    return ABILITY_SLOTS[l].get(ability, ability.replace("_", " ").replace(".", " "))


LABELS_BY_LANG = {
    "en": {
        "end_main": "Finish Main", "end_performance": "Finish Performance",
        "finish_back": "Finish placing Back holomem", "choose_first": "Go first",
        "choose_center": "Set Center", "place_back": "Set", "deploy": "Deploy",
        "bloom": "Bloom", "promote_center": "Promote to Center", "collab": "Collab",
        "attach_life": "Attach Life Cheer", "attach_cheer": "Attach Cheer",
        "attach_support": "Attach", "play_support": "Play",
        "oshi_skill": "Use Oshi skill", "sp_oshi_skill": "Use SP Oshi skill", "stage_skill": "Use Stage skill",
        "baton_pass": "Baton Pass", "roll": "Roll the die", "green_target": "Choose holomem",
        "search": "Search", "look_power": "Take from Holo Power", "replace_power": "Choose card",
        "recover_cheer": "Choose card", "green_cheer": "Recover Cheer", "paint": "Choose from Archive",
        "send_top": "Send Cheer", "reattach": "Move Cheer", "swap": "Choose opposing target",
        "move_back": "Move to Back", "look_and_order": "Inspect cards and choose their order",
        "choose_penalty": "Choose cards to return", "attack": "Attack",
    },
    "ja": {
        "end_main": "メイン終了", "end_performance": "パフォーマンス終了",
        "finish_back": "配置を完了", "choose_first": "先攻を選ぶ",
        "choose_center": "センターに置く", "place_back": "配置", "deploy": "場に出す",
        "bloom": "ブルーム", "promote_center": "センターに出す", "collab": "コラボ",
        "attach_life": "ライフエールを付ける", "attach_cheer": "エールを付ける",
        "attach_support": "付ける", "play_support": "使う",
        "oshi_skill": "推しスキルを使う", "sp_oshi_skill": "SP推しスキルを使う", "stage_skill": "ステージスキルを使う",
        "baton_pass": "バトンタッチ", "roll": "サイコロを振る", "green_target": "ホロメンを選択",
        "search": "サーチ", "look_power": "ホロパワーから選ぶ", "replace_power": "カードを選択",
        "recover_cheer": "カードを選択", "green_cheer": "エール回収", "paint": "アーカイブから選ぶ",
        "send_top": "エールを送る", "reattach": "エール付け替え", "swap": "相手ホロメンを選択",
        "move_back": "バックへ移動", "look_and_order": "カードを見て順番を選ぶ",
        "choose_penalty": "戻すカードを選択", "attack": "アーツ",
    },
    "zh_tw": {
        "end_main": "結束主要階段", "end_performance": "結束演出階段",
        "finish_back": "完成後台配置", "choose_first": "選擇先攻",
        "choose_center": "設為中央", "place_back": "放置", "deploy": "登場",
        "bloom": "綻放", "promote_center": "推上中央", "collab": "聯動",
        "attach_life": "附加生命應援", "attach_cheer": "附加應援",
        "attach_support": "裝備", "play_support": "使用",
        "oshi_skill": "使用推技能", "sp_oshi_skill": "使用SP推技能", "stage_skill": "使用舞台技能",
        "baton_pass": "交棒", "roll": "擲骰子", "green_target": "選擇成員",
        "search": "搜尋", "look_power": "從力量區選擇", "replace_power": "選擇卡牌",
        "recover_cheer": "選擇卡牌", "green_cheer": "回收應援", "paint": "從棄牌區選擇",
        "send_top": "附加應援", "reattach": "移動應援", "swap": "選擇對手目標",
        "move_back": "退回後台", "look_and_order": "檢視並排列卡牌",
        "choose_penalty": "選擇放回的牌", "attack": "藝能攻擊",
    },
}


def format_result(winner: str | None, deck_names: dict[str, str], lang: str = "en") -> str:
    l = normalize_lang(lang)
    if winner == "Draw":
        return {"en": "Draw", "ja": "引き分け", "zh_tw": "平手"}[l]
    if winner in deck_names:
        w = deck_names[winner]
        if l == "ja":
            return f"{w} の勝利"
        if l == "zh_tw":
            return f"{w} 獲勝"
        return f"{w} wins"
    return ""


def format_end_reason(reason: str | None, lang: str = "en") -> str:
    if not reason:
        return ""
    l = normalize_lang(lang)
    if l == "en":
        return reason
    low = reason.lower()
    if "failed forced mulligans" in low:
        return "強制マリガン失敗" if l == "ja" else "強制重抽失敗"
    if "deck out" in low:
        return "デッキ切れ" if l == "ja" else "牌組抽乾"
    if "life" in low and "depleted" in low:
        return "ライフ0" if l == "ja" else "生命歸零"
    if "stage collapse" in low:
        return "ステージにホロメンなし" if l == "ja" else "舞台無成員"
    return reason


def format_art_self_label(code: str, n: int = 0, lang: str = "en") -> str:
    l = normalize_lang(lang)
    if code == "sympathy":
        return {"en": "Sympathy", "ja": "シンパシー", "zh_tw": "共鳴"}[l]
    if code == "blue_cheer":
        return {"en": f"{n} Blue", "ja": f"青×{n}", "zh_tw": f"藍×{n}"}[l]
    if code == "red_cheer":
        return {"en": "Red Cheer", "ja": "赤エール", "zh_tw": "紅應援"}[l]
    if code == "mococo_art":
        return {"en": "Mococo Art", "ja": "モココアーツ", "zh_tw": "莫可可藝能"}[l]
    if code == "purple_cheer":
        return {"en": f"{n} Purple", "ja": f"紫×{n}", "zh_tw": f"紫×{n}"}[l]
    if code == "opp_hand_ge":
        return {"en": f"Opp {n}+ hand", "ja": f"相手手札{n}+", "zh_tw": f"對手手牌{n}+"}[l]
    if code == "opp_hand_cnt":
        return {"en": f"{n} opp hand", "ja": f"相手手札{n}", "zh_tw": f"對手手牌{n}"}[l]
    return code


def format_damage_breakdown(
    base: int,
    art_self_bonus: int,
    art_self_label: str,
    stage_mod: int,
    weak_bonus: int,
    total: int,
    has_random: bool,
    lang: str = "en",
) -> str:
    l = normalize_lang(lang)
    if l == "en":
        parts = [f"{base} base"]
        if art_self_bonus:
            parts.append(f"+{art_self_bonus} ({art_self_label})")
        if stage_mod > 0:
            parts.append(f"+{stage_mod} buff")
        elif stage_mod < 0:
            parts.append(f"{stage_mod} shield")
        if weak_bonus > 0:
            parts.append(f"+{weak_bonus} weak")
        return " ".join(parts) + f" = {total}" + ("~" if has_random else "")

    base_lbl = "素点" if l == "ja" else "基礎"
    buff_lbl = "強化" if l == "ja" else "加成"
    shield_lbl = "軽減" if l == "ja" else "減傷"
    weak_lbl = "特効" if l == "ja" else "弱點"
    parts = [f"{base_lbl}{base}"]
    if art_self_bonus:
        parts.append(f"+{art_self_bonus}({art_self_label})")
    if stage_mod > 0:
        parts.append(f"+{stage_mod} {buff_lbl}")
    elif stage_mod < 0:
        parts.append(f"{stage_mod} {shield_lbl}")
    if weak_bonus > 0:
        parts.append(f"+{weak_bonus} {weak_lbl}")
    return " ".join(parts) + f" = {total}" + ("~" if has_random else "")


def format_special_action_label(kind: str, action: dict, human_pid: str, bot_name: str, lang: str = "en") -> str | None:
    l = normalize_lang(lang)
    if kind == "choose_first":
        if action["first_player_id"] == human_pid:
            return {"en": "Play first", "ja": "先攻で始める", "zh_tw": "我方先攻"}[l]
        if l == "ja":
            return f"{bot_name} を先攻にする"
        if l == "zh_tw":
            return f"讓 {bot_name} 先攻"
        return f"Let {bot_name} play first"
    if kind == "voluntary_mulligan":
        if action["redraw"]:
            return {"en": "Redraw opening hand", "ja": "マリガン (引き直す)", "zh_tw": "重抽起手"}[l]
        return {"en": "Keep opening hand", "ja": "キープ (このまま)", "zh_tw": "保留手牌"}[l]
    if kind == "choose_center" and not (action.get("card_number") or action.get("card_id")):
        return {"en": "Leave Center empty", "ja": "センターを空のままにする", "zh_tw": "中央留空"}[l]
    if "card_id" in action and action["card_id"] is None:
        return {"en": "Skip selection", "ja": "スキップ", "zh_tw": "跳過"}[l]
    if kind == "roll":
        if "declare" in action:
            n = action["declare"]
            return {"en": f"Declare {n}", "ja": f"{n} を宣言", "zh_tw": f"宣告 {n}"}[l]
        if action.get("roll"):
            return {"en": "Roll the die", "ja": "サイコロを振る", "zh_tw": "擲骰子"}[l]
        return {"en": "Skip roll", "ja": "振らない", "zh_tw": "跳過擲骰"}[l]
    if kind == "move_back" and not action.get("zone"):
        return {"en": "Stay in Collab", "ja": "コラボに残る", "zh_tw": "留在聯動區"}[l]
    return None


def format_zone_owner_label(zone: str, view_zones: dict, names: dict[str, str], lang: str = "en") -> str:
    l = normalize_lang(lang)
    if not zone.startswith("Back"):
        return format_zone(zone, l)
    occupied = [k for k, c in view_zones.items() if k.startswith("Back") and c]
    if zone not in occupied:
        return format_zone("Back", l)
    number = view_zones[zone].get("card_number")
    hidden_lbl = {"en": "Face-down holomem", "ja": "裏向きのホロメン", "zh_tw": "覆蓋的成員"}[l]
    name = names.get(number, hidden_lbl)
    pos = zone[4:]
    if l == "ja":
        return f"{name} (バック左から{pos})"
    if l == "zh_tw":
        return f"{name} (後台左起第{pos})"
    return f"{name} (Back, {pos} from left)"


# =========================================================================
# Match Log Event Formatting (all ~45 public events)
# =========================================================================

def format_event_line(e: dict, names: dict[str, str], deck_names: dict[str, str], lang: str = "en") -> str:
    l = normalize_lang(lang)
    kind = e["type"]
    who = deck_names.get(e.get("player_id"), "")
    number = e.get("card_number") or e.get("attacker") or ""
    card = names.get(number, number)
    raw_zone = e.get("zone") or e.get("target") or ""
    if raw_zone.startswith("Back"):
        raw_zone = "Back"
    zone = format_zone(raw_zone, l)

    if l == "en":
        return _event_line_en(e, kind, who, card, raw_zone, names, deck_names)
    if l == "ja":
        return _event_line_ja(e, kind, who, card, zone, names, deck_names)
    return _event_line_zh_tw(e, kind, who, card, zone, names, deck_names)


def _words(value) -> str:
    return str(value or "").replace("_", " ").strip().capitalize()


def _event_line_en(e, kind, who, card, zone, names, deck_names) -> str:
    if kind == "attack":
        src_z = e.get("source", "")
        src_lbl = f" ({src_z})" if src_z else ""
        dmg = int(e.get("damage", 0) or 0)
        base_d = e.get("base_damage")
        bonus_d = int(e.get("bonus", 0) or 0)
        weak_d = int(e.get("weakness_bonus", 0) or 0)
        if base_d is not None and (bonus_d != 0 or weak_d != 0):
            parts = [f"{base_d} base"]
            if bonus_d > 0:
                parts.append(f"+{bonus_d} mod")
            elif bonus_d < 0:
                parts.append(f"{bonus_d} mod")
            if weak_d > 0:
                parts.append(f"+{weak_d} weak")
            return f"{who} attacked {zone} with {card}{src_lbl} for {dmg} dmg ({' '.join(parts)})."
        return f"{who} attacked {zone} with {card}{src_lbl} for {dmg} dmg."
    if kind == "effect_damage":
        tgt_who = deck_names.get(e.get("target_player"), "")
        tgt_card = names.get(e.get("target_card", ""), e.get("target_card", ""))
        return f"{who} dealt {e.get('damage', 0)} special damage to {tgt_who}'s {tgt_card} ({zone})."
    if kind == "arts_bonus":
        amt = int(e.get("amount", 0) or 0)
        sign = "+" if amt >= 0 else ""
        tgt_desc = e.get("target_desc") or (f"{card} ({zone})" if zone else card) or "holomem"
        src_eid = e.get("source_eid", "")
        via = ""
        if src_eid:
            s_num, _, s_ab = src_eid.partition(".")
            s_name = names.get(s_num, s_num)
            via = f" via {s_name} ({format_ability_slot(s_ab, 'en')})" if s_ab else f" via {s_name}"
        return f"{who} gave {tgt_desc} {sign}{amt} Arts{via}."
    if kind == "hp_healed":
        return f"{who} healed {e.get('amount', 0)} HP on {card} ({zone})."
    if kind == "cheer_attached":
        return f"{who} attached {card} to {zone}."
    if kind == "cheer_revealed":
        return f"{who} revealed {card} from Cheer Deck."
    if kind == "life_revealed":
        return f"{who} revealed Life Cheer ({card})."
    if kind == "life_attached":
        return f"{who} attached Life Cheer ({card}) to {zone}."
    if kind == "effect_cheer":
        return f"{who} moved/attached {card} to {zone}."
    if kind == "cheer_archived":
        return f"{who} archived {card} from {zone}."
    if kind == "cheer_archived_from_deck":
        return f"{who} archived {card} from Cheer Deck."
    if kind == "cheer_returned_to_deck":
        src_z = e.get("source", "")
        src_lbl = "Back" if src_z.startswith("Back") else src_z
        return f"{who} returned {card} from {src_lbl or 'Stage'} to bottom of Cheer Deck."
    if kind == "support_unattached":
        return f"{who} archived attached {card} from {zone}."
    if kind == "support_returned_to_deck_top":
        return f"{who} returned {card} from {zone} to top of Deck."
    if kind == "member_rested":
        return f"{who}'s {card} ({zone}) became Rested."
    if kind == "member_moved_back_rested":
        return f"{who}'s {card} moved to {zone} Rested (won't unrest next Reset)."
    if kind == "chicken_venue_armed":
        return f"{who} armed Chicken Warming Venue on Center ({card})."
    if kind == "forced_collab_move":
        return f"{who} moved {card} to Collab."
    if kind == "member_deployed":
        return f"{who} deployed {card} to {zone}."
    if kind == "member_bloomed":
        return f"{who} Bloomed {zone} into {card}."
    if kind == "member_down":
        ld = int(e.get("life_damage", 1) or 0)
        life_txt = f" (Life -{ld})" if ld > 0 else " (no Life loss)"
        return f"{who}'s {card} ({zone}) was Downed{life_txt}."
    if kind == "support_attached":
        return f"{who} attached {card} to {zone}."
    if kind == "deck_milled":
        return f"{who} archived {card} from top of Deck."
    if kind == "hand_archived":
        return f"{who} archived {card} from hand."
    if kind == "hand_to_deck_top":
        cnt = int(e.get("count", 1) or 1)
        return f"{who} placed {cnt} card{'s' if cnt != 1 else ''} from hand on top of Deck."
    if kind == "baton_pass":
        return f"{who} Baton Passed Center with {zone}."
    if kind == "collab":
        return f"{who} Collabed with {card or zone}."
    if kind == "mulligan_penalty":
        cnt = int(e.get("count", 0) or 0)
        return f"{who} returned {cnt} card{'s' if cnt != 1 else ''} for Mulligan penalty."
    if kind == "first_player_selected":
        first = deck_names[e["first_player_id"]]
        return f"{first} will play first."
    if kind == "voluntary_mulligan_decision":
        return who + (" redrew the opening hand." if e["redraw"] else " kept the opening hand.")
    if kind == "center_decision":
        return f"{who} set a face-down Center." if e["placed"] else f"{who} left Center empty."
    if kind == "back_placement":
        return f"{who} placed a face-down Back holomem."
    if kind in ("effect_draw", "hand_step_draw"):
        return f"{who} drew {e['count']}."
    if kind == "holopower_to_hand":
        return f"{who} added {e['count']} card from Holo Power to hand."
    if kind == "holopower_added":
        cnt = int(e.get("count", 1) or 1)
        return f"{who} placed {cnt} card{'s' if cnt != 1 else ''} from Deck into Holo Power."
    if kind == "holopower_archived":
        shown = ", ".join(names.get(n, n) for n in e.get("cards", ()))
        cnt = int(e.get("count", len(e.get("cards", ()))) or 1)
        return f"{who} archived {cnt} Holo Power ({shown})." if shown else f"{who} archived {cnt} Holo Power."
    if kind == "deck_reset_shuffle":
        if e.get("include_archive"):
            return "Both players shuffled their hands and Archives (Holomem/Supports) into Decks."
        if e.get("both"):
            return "Both players shuffled their hands into Decks."
        return f"{who} shuffled hand into Deck."
    if kind == "deck_to_hand_hidden":
        return f"{who} added {e['count']} card from Deck to hand."
    if kind == "cards_revealed":
        shown = ", ".join(names.get(n, n) for n in e.get("cards", ()))
        return f"{who} revealed {shown}."
    if kind == "revealed_to_hand":
        if e.get("reason") == "holopower_gift":
            return f"{who} returned {card} from Archive to hand (Gift from Holo Power)."
        return f"{who} revealed and added {card} to hand."
    if kind == "hand_returned_to_deck_top":
        return f"{who} revealed {card} and placed it on top of Deck."
    if kind == "die_roll":
        return f"{who} rolled {e['rolled']} (result {e['result']})."
    if kind in ("oshi_skill_used", "effect_started"):
        num, _, ability = e["effect_id"].partition(".")
        return f"{who} activated {names.get(num, num)} ({format_ability_slot(ability, 'en')})."
    if kind == "turn_started":
        t = e.get("turn", "")
        return f"Turn {t} started ({who})." if t else f"{who}'s turn started."
    if kind == "turn_ended":
        return f"{who} ended their turn."
    if kind == "main_completed":
        return f"{who} finished Main Step (Performance skipped)." if e.get("performance_skipped") else f"{who} finished Main Step."
    if kind == "performance_completed":
        return f"{who} finished Performance Step."
    if kind == "reset_completed":
        return f"{who} completed Reset Step."
    if kind == "collab_returned_rested":
        return f"{who}'s Collab holomem returned to Back (Rested)."
    if kind == "setup_member_revealed":
        return f"{who} revealed {zone}: {card}."
    if kind == "cheer_deck_empty":
        return f"{who}'s Cheer Deck is empty."
    if kind == "forced_mulligan_redraw":
        return f"{who} redrew opening hand (forced mulligan #{e.get('forced_redraws', 1)})."
    if kind == "choose_first_player":
        return "Choose first player."
    if kind == "setup_preview_complete":
        return "Opening setup complete — Match begins!"
    if kind == "game_over":
        return e["reason"]
    details = " · ".join(t for t in (card, zone) if t)
    return " ".join(filter(None, (who, _words(kind), details)))


def _event_line_ja(e, kind, who, card, zone, names, deck_names) -> str:
    if kind == "attack":
        src_z = format_zone(e.get("source", ""), "ja")
        src_lbl = f"({src_z})" if src_z else ""
        dmg = int(e.get("damage", 0) or 0)
        base_d = e.get("base_damage")
        bonus_d = int(e.get("bonus", 0) or 0)
        weak_d = int(e.get("weakness_bonus", 0) or 0)
        if base_d is not None and (bonus_d != 0 or weak_d != 0):
            parts = [f"素点{base_d}"]
            if bonus_d > 0:
                parts.append(f"+{bonus_d}")
            elif bonus_d < 0:
                parts.append(f"{bonus_d}")
            if weak_d > 0:
                parts.append(f"+{weak_d}特効")
            return f"{who}の{card}{src_lbl}が{zone}に{dmg}ダメージ（{' '.join(parts)}）。"
        return f"{who}の{card}{src_lbl}が{zone}に{dmg}ダメージ。"
    if kind == "effect_damage":
        tgt_who = deck_names.get(e.get("target_player"), "")
        tgt_card = names.get(e.get("target_card", ""), e.get("target_card", ""))
        return f"{who}が{tgt_who}の{tgt_card}({zone})に特殊ダメージ{e.get('damage', 0)}。"
    if kind == "arts_bonus":
        amt = int(e.get("amount", 0) or 0)
        sign = "+" if amt >= 0 else ""
        tgt_desc = e.get("target_desc") or (f"{card}({zone})" if zone else card) or "ホロメン"
        src_eid = e.get("source_eid", "")
        via = ""
        if src_eid:
            s_num, _, s_ab = src_eid.partition(".")
            s_name = names.get(s_num, s_num)
            via = f" [{s_name}・{format_ability_slot(s_ab, 'ja')}]" if s_ab else f" [{s_name}]"
        return f"{who}: {tgt_desc}のアーツ{sign}{amt}{via}。"
    if kind == "hp_healed":
        return f"{who}が{card}({zone})のHPを{e.get('amount', 0)}回復。"
    if kind == "cheer_attached":
        return f"{who}が{card}を{zone}に付けた。"
    if kind == "cheer_revealed":
        return f"{who}がエールデッキから{card}を公開。"
    if kind == "life_revealed":
        return f"{who}がライフエール({card})を公開。"
    if kind == "life_attached":
        return f"{who}がライフエール({card})を{zone}に付けた。"
    if kind == "effect_cheer":
        return f"{who}が{card}を{zone}に付け替えた。"
    if kind == "cheer_archived":
        return f"{who}が{zone}の{card}をアーカイブ。"
    if kind == "cheer_archived_from_deck":
        return f"{who}がエールデッキから{card}をアーカイブ。"
    if kind == "cheer_returned_to_deck":
        src_lbl = format_zone(e.get("source", ""), "ja") or "ステージ"
        return f"{who}が{src_lbl}の{card}をエールデッキの下に戻した。"
    if kind == "support_unattached":
        return f"{who}が{zone}の{card}をアーカイブ。"
    if kind == "support_returned_to_deck_top":
        return f"{who}が{zone}の{card}をデッキの上に戻した。"
    if kind == "member_rested":
        return f"{who}の{card}({zone})がお休みになった。"
    if kind == "member_moved_back_rested":
        return f"{who}の{card}がお休み状態で{zone}へ移動（次のリセットで起きない）。"
    if kind == "chicken_venue_armed":
        return f"{who}がセンター({card})にチキン温め会場を適用。"
    if kind == "forced_collab_move":
        return f"{who}が{card}をコラボに移動。"
    if kind == "member_deployed":
        return f"{who}が{card}を{zone}に出した。"
    if kind == "member_bloomed":
        return f"{who}が{zone}を{card}にブルーム。"
    if kind == "member_down":
        ld = int(e.get("life_damage", 1) or 0)
        life_txt = f"（ライフ-{ld}）" if ld > 0 else "（ライフ減少なし）"
        return f"{who}の{card}({zone})がダウン{life_txt}。"
    if kind == "support_attached":
        return f"{who}が{card}を{zone}に装備。"
    if kind == "deck_milled":
        return f"{who}がデッキの上から{card}をアーカイブ。"
    if kind == "hand_archived":
        return f"{who}が手札から{card}をアーカイブ。"
    if kind == "hand_to_deck_top":
        cnt = int(e.get("count", 1) or 1)
        return f"{who}が手札{cnt}枚をデッキの上に戻した。"
    if kind == "baton_pass":
        return f"{who}がセンターと{zone}をバトンタッチ。"
    if kind == "collab":
        return f"{who}が{card or zone}でコラボ。"
    if kind == "mulligan_penalty":
        cnt = int(e.get("count", 0) or 0)
        return f"{who}がマリガンペナルティで{cnt}枚戻した。"
    if kind == "first_player_selected":
        first = deck_names[e["first_player_id"]]
        return f"{first}が先攻。"
    if kind == "voluntary_mulligan_decision":
        return f"{who}が" + ("マリガンした。" if e["redraw"] else "手札をキープした。")
    if kind == "center_decision":
        return f"{who}がセンターを裏向きで配置。" if e["placed"] else f"{who}がセンターを空にした。"
    if kind == "back_placement":
        return f"{who}がバックに裏向きで配置。"
    if kind in ("effect_draw", "hand_step_draw"):
        return f"{who}が{e['count']}枚引いた。"
    if kind == "holopower_to_hand":
        return f"{who}がホロパワーから{e['count']}枚を手札に加えた。"
    if kind == "holopower_added":
        cnt = int(e.get("count", 1) or 1)
        return f"{who}がデッキから{cnt}枚をホロパワーに置いた。"
    if kind == "holopower_archived":
        shown = "、".join(names.get(n, n) for n in e.get("cards", ()))
        cnt = int(e.get("count", len(e.get("cards", ()))) or 1)
        return f"{who}がホロパワー{cnt}枚をアーカイブ（{shown}）。" if shown else f"{who}がホロパワー{cnt}枚をアーカイブ。"
    if kind == "deck_reset_shuffle":
        if e.get("include_archive"):
            return "お互いの手札とアーカイブ（ホロメン・サポート）をデッキに戻してシャッフル。"
        if e.get("both"):
            return "お互いの手札をデッキに戻してシャッフル。"
        return f"{who}が手札をデッキに戻してシャッフル。"
    if kind == "deck_to_hand_hidden":
        return f"{who}がデッキから{e['count']}枚を手札に加えた。"
    if kind == "cards_revealed":
        shown = "、".join(names.get(n, n) for n in e.get("cards", ()))
        return f"{who}が{shown}を公開。"
    if kind == "revealed_to_hand":
        if e.get("reason") == "holopower_gift":
            return f"{who}が{card}をギフトで手札に加えた（ホロパワー由来）。"
        return f"{who}が{card}を公開し手札に加えた。"
    if kind == "hand_returned_to_deck_top":
        return f"{who}が{card}を公開しデッキの上に戻した。"
    if kind == "die_roll":
        return f"{who}のサイコロ: {e['rolled']}（結果 {e['result']}）。"
    if kind in ("oshi_skill_used", "effect_started"):
        num, _, ability = e["effect_id"].partition(".")
        return f"{who}が{names.get(num, num)}（{format_ability_slot(ability, 'ja')}）を発動。"
    if kind == "turn_started":
        t = e.get("turn", "")
        return f"ターン{t}開始（{who}）。" if t else f"{who}のターン開始。"
    if kind == "turn_ended":
        return f"{who}がターンを終了。"
    if kind == "main_completed":
        return f"{who}がメイン終了（パフォーマンススキップ）。" if e.get("performance_skipped") else f"{who}がメインステップ終了。"
    if kind == "performance_completed":
        return f"{who}がパフォーマンスステップ終了。"
    if kind == "reset_completed":
        return f"{who}がリセットステップ完了。"
    if kind == "collab_returned_rested":
        return f"{who}のコラボがお休みでバックに戻った。"
    if kind == "setup_member_revealed":
        return f"{who}が{zone}を公開: {card}。"
    if kind == "cheer_deck_empty":
        return f"{who}のエールデッキが空です。"
    if kind == "forced_mulligan_redraw":
        return f"{who}が強制マリガン（{e.get('forced_redraws', 1)}回目）。"
    if kind == "choose_first_player":
        return "先攻プレイヤーを選択中。"
    if kind == "setup_preview_complete":
        return "対戦準備完了 — バトル開始！"
    if kind == "game_over":
        return format_end_reason(e.get("reason"), "ja")
    details = " · ".join(t for t in (card, zone) if t)
    return " ".join(filter(None, (who, _words(kind), details)))


def _event_line_zh_tw(e, kind, who, card, zone, names, deck_names) -> str:
    if kind == "attack":
        src_z = format_zone(e.get("source", ""), "zh_tw")
        src_lbl = f"({src_z})" if src_z else ""
        dmg = int(e.get("damage", 0) or 0)
        base_d = e.get("base_damage")
        bonus_d = int(e.get("bonus", 0) or 0)
        weak_d = int(e.get("weakness_bonus", 0) or 0)
        if base_d is not None and (bonus_d != 0 or weak_d != 0):
            parts = [f"基礎{base_d}"]
            if bonus_d > 0:
                parts.append(f"+{bonus_d}")
            elif bonus_d < 0:
                parts.append(f"{bonus_d}")
            if weak_d > 0:
                parts.append(f"+{weak_d}弱點")
            return f"{who}的{card}{src_lbl}攻擊{zone}造成 {dmg} 傷害（{' '.join(parts)}）。"
        return f"{who}的{card}{src_lbl}攻擊{zone}造成 {dmg} 傷害。"
    if kind == "effect_damage":
        tgt_who = deck_names.get(e.get("target_player"), "")
        tgt_card = names.get(e.get("target_card", ""), e.get("target_card", ""))
        return f"{who}對{tgt_who}的{tgt_card}({zone})造成 {e.get('damage', 0)} 特殊傷害。"
    if kind == "arts_bonus":
        amt = int(e.get("amount", 0) or 0)
        sign = "+" if amt >= 0 else ""
        tgt_desc = e.get("target_desc") or (f"{card}({zone})" if zone else card) or "成員"
        src_eid = e.get("source_eid", "")
        via = ""
        if src_eid:
            s_num, _, s_ab = src_eid.partition(".")
            s_name = names.get(s_num, s_num)
            via = f" [{s_name}・{format_ability_slot(s_ab, 'zh_tw')}]" if s_ab else f" [{s_name}]"
        return f"{who}：{tgt_desc} 藝能 {sign}{amt}{via}。"
    if kind == "hp_healed":
        return f"{who}為{card}({zone})回復 {e.get('amount', 0)} HP。"
    if kind == "cheer_attached":
        return f"{who}將{card}附加至{zone}。"
    if kind == "cheer_revealed":
        return f"{who}從應援牌組翻開{card}。"
    if kind == "life_revealed":
        return f"{who}翻開生命應援（{card}）。"
    if kind == "life_attached":
        return f"{who}將生命應援（{card}）附加至{zone}。"
    if kind == "effect_cheer":
        return f"{who}將{card}移動／附加至{zone}。"
    if kind == "cheer_archived":
        return f"{who}棄置了{zone}的{card}。"
    if kind == "cheer_archived_from_deck":
        return f"{who}從應援牌組棄置了{card}。"
    if kind == "cheer_returned_to_deck":
        src_lbl = format_zone(e.get("source", ""), "zh_tw") or "舞台"
        return f"{who}將{src_lbl}的{card}放回應援牌組底部。"
    if kind == "support_unattached":
        return f"{who}棄置了{zone}裝備的{card}。"
    if kind == "support_returned_to_deck_top":
        return f"{who}將{zone}的{card}放回牌組頂端。"
    if kind == "member_rested":
        return f"{who}的{card}({zone})轉為休息。"
    if kind == "member_moved_back_rested":
        return f"{who}的{card}以休息狀態退回{zone}（下回合重置不會醒來）。"
    if kind == "chicken_venue_armed":
        return f"{who}在中央({card})啟動了炸雞保溫會場。"
    if kind == "forced_collab_move":
        return f"{who}將{card}移至聯動區。"
    if kind == "member_deployed":
        return f"{who}將{card}登場至{zone}。"
    if kind == "member_bloomed":
        return f"{who}將{zone}綻放為{card}。"
    if kind == "member_down":
        ld = int(e.get("life_damage", 1) or 0)
        life_txt = f"（生命 -{ld}）" if ld > 0 else "（無生命損失）"
        return f"{who}的{card}({zone})被擊倒{life_txt}。"
    if kind == "support_attached":
        return f"{who}將{card}裝備於{zone}。"
    if kind == "deck_milled":
        return f"{who}從牌組頂端棄置了{card}。"
    if kind == "hand_archived":
        return f"{who}從手牌棄置了{card}。"
    if kind == "hand_to_deck_top":
        cnt = int(e.get("count", 1) or 1)
        return f"{who}將 {cnt} 張手牌放回牌組頂端。"
    if kind == "baton_pass":
        return f"{who}以中央與{zone}交棒。"
    if kind == "collab":
        return f"{who}以{card or zone}進行聯動。"
    if kind == "mulligan_penalty":
        cnt = int(e.get("count", 0) or 0)
        return f"{who}因重抽懲罰放回 {cnt} 張牌。"
    if kind == "first_player_selected":
        first = deck_names[e["first_player_id"]]
        return f"{first} 先攻。"
    if kind == "voluntary_mulligan_decision":
        return f"{who}" + ("重抽了起手。" if e["redraw"] else "保留了起手。")
    if kind == "center_decision":
        return f"{who}覆蓋配置了中央成員。" if e["placed"] else f"{who}將中央留空。"
    if kind == "back_placement":
        return f"{who}覆蓋配置了後台成員。"
    if kind in ("effect_draw", "hand_step_draw"):
        return f"{who}抽了 {e['count']} 張牌。"
    if kind == "holopower_to_hand":
        return f"{who}從力量區將 {e['count']} 張牌加入手牌。"
    if kind == "holopower_added":
        cnt = int(e.get("count", 1) or 1)
        return f"{who}從牌組放置 {cnt} 張牌至力量區。"
    if kind == "holopower_archived":
        shown = "、".join(names.get(n, n) for n in e.get("cards", ()))
        cnt = int(e.get("count", len(e.get("cards", ()))) or 1)
        return f"{who}棄置了 {cnt} 張力量（{shown}）。" if shown else f"{who}棄置了 {cnt} 張力量。"
    if kind == "deck_reset_shuffle":
        if e.get("include_archive"):
            return "雙方將全部手牌與棄牌區的成員／支援卡洗回牌組。"
        if e.get("both"):
            return "雙方將全部手牌洗回牌組。"
        return f"{who}將手牌洗回牌組。"
    if kind == "deck_to_hand_hidden":
        return f"{who}從牌組將 {e['count']} 張牌加入手牌。"
    if kind == "cards_revealed":
        shown = "、".join(names.get(n, n) for n in e.get("cards", ()))
        return f"{who}公開了{shown}。"
    if kind == "revealed_to_hand":
        if e.get("reason") == "holopower_gift":
            return f"{who}透過天賦將{card}加入手牌（來自力量區）。"
        return f"{who}公開並將{card}加入手牌。"
    if kind == "hand_returned_to_deck_top":
        return f"{who}公開{card}並放回牌組頂端。"
    if kind == "die_roll":
        return f"{who}擲出 {e['rolled']}（結果 {e['result']}）。"
    if kind in ("oshi_skill_used", "effect_started"):
        num, _, ability = e["effect_id"].partition(".")
        return f"{who}發動了{names.get(num, num)}（{format_ability_slot(ability, 'zh_tw')}）。"
    if kind == "turn_started":
        t = e.get("turn", "")
        return f"第 {t} 回合開始（{who}）。" if t else f"{who}的回合開始。"
    if kind == "turn_ended":
        return f"{who}結束了回合。"
    if kind == "main_completed":
        return f"{who}結束主要階段（跳過演出）。" if e.get("performance_skipped") else f"{who}結束主要階段。"
    if kind == "performance_completed":
        return f"{who}結束演出階段。"
    if kind == "reset_completed":
        return f"{who}完成重置階段。"
    if kind == "collab_returned_rested":
        return f"{who}的聯動成員休息並退回後台。"
    if kind == "setup_member_revealed":
        return f"{who}公開了{zone}：{card}。"
    if kind == "cheer_deck_empty":
        return f"{who}的應援牌組已空。"
    if kind == "forced_mulligan_redraw":
        return f"{who}進行強制重抽（第 {e.get('forced_redraws', 1)} 次）。"
    if kind == "choose_first_player":
        return "請選擇先攻玩家。"
    if kind == "setup_preview_complete":
        return "開場配置完成 — 對戰開始！"
    if kind == "game_over":
        return format_end_reason(e.get("reason"), "zh_tw")
    details = " · ".join(t for t in (card, zone) if t)
    return " ".join(filter(None, (who, _words(kind), details)))


# =========================================================================
# Forced-Effect Action Banner Localization (all ~60 cards + step counters)
# =========================================================================

SPECIFIC_BANNERS_JA = {
    ("hBP08-037.bloom", "swap"): "{cname} (ブルーム) — 光っている相手ホロメンを1人クリックして20ダメージ",
    ("hBP08-039.art.1", "reattach"): "{cname} (アーツ) — 青エールをフワワ1人に付け替え",
    ("hBP08-057.collab", "reattach"): "{cname} (コラボ) — ステージのエールをモココ1人に付け替え",
    ("hBP08-059.art.1", "reattach"): "{cname} (アーツ) — 赤エールをモココ1人に付け替え",
    ("hBP01-108.ability.1", "swap"): "{cname} — 相手のバックホロメンを1人クリックしてセンターと交代",
    ("hSD01-001.sp", "swap"): "{cname} (SPスキル) — 相手のバックホロメンを1人クリックしてセンターと交代",
    ("hSD01-001.oshi", "reattach"): "{cname} (推しスキル) — エール1枚を別のホロメンに付け替え",
    ("hSD12-014.collab", "green_target"): "{cname} (コラボ) — バックのDebutを1人クリックして山札下へ（またはスキップ）",
    ("hSD12-013.collab", "green_target"): "{cname} (コラボ) — バックのDebutを1人クリックして山札下へ（またはスキップ）",
    ("hBP08-012.bloom", "reattach"): "{cname} (ブルーム) — エールを1枚エールデッキ下に戻すホロメンを選択（またはスキップ）",
    ("hBP08-003.oshi", "paint"): "{cname} (推しスキル) — アーカイブの#Adventホロメン1枚を手札に戻す",
    ("hBP08-003.oshi", "recover_cheer"): "{cname} (推しスキル) — 光っている#Adventホロメンをクリックしてアーカイブのエールを付ける",
    ("hBP08-034.collab", "search"): "{cname} (コラボ) — デッキからDebutフワワとモココを1枚ずつ場に出す",
    ("hBP03-038.bloom", "search"): "{cname} (ブルーム) — デッキから1stフワワ・アビスガード1枚を手札に加える",
    ("hBP08-039.bloom", "green_target"): "{cname} (ブルーム) — お休み中のフワワ・アビスガードを1人クリックしてアクティブにする",
    ("hBP08-092.ability.1", "swap"): "{cname} — 相手のホロメンを1人クリックして特殊ダメージ20",
    ("hSD12-015.ability.1", "recover_cheer"): "{cname} — 光っているホロメンをクリックしてアーカイブのエールを付ける",
    ("hBP03-050.art.1", "recover_cheer"): "{cname} (アーツ) — #Adventホロメンをクリックしてエールデッキからエールを付ける",
    ("hBP08-055.collab", "recover_cheer"): "{cname} (コラボ) — #Adventホロメンをクリックしてアーカイブのエールを付ける",
    ("hBP10-018.art.1", "recover_cheer"): "{cname} (アーツ) — IRySをクリックしてアーカイブのマスコット/ファンを装備（またはスキップ）",
    ("hBP01-094.bloom", "green_target"): "{cname} (ブルーム) — 色を参照する#Promiseホロメンを1人クリック",
    ("hBP01-094.bloom", "recover_cheer"): "{cname} (ブルーム) — 同色のエールを付ける#Promiseホロメンを1人クリック",
    ("hBP07-091.ability.1", "recover_cheer"): "{cname} — アーカイブのファンを装備するホロメンを1人クリック",
    ("hBP06-090.ability.1", "bloom"): "{cname} — 手札から1stホロメンをもう1回ブルーム（またはスキップ）",
    ("hBP08-001.oshi", "green_target"): "{cname} (推しスキル) — ホロメンを1人クリックしてアーツ+20（紫エールありで+50）",
    ("hBP08-008.collab", "green_target"): "{cname} (コラボ) — #Promiseホロメンを1人クリックしてアーツ+30",
    ("hBP07-055.bloom", "green_target"): "{cname} (ブルーム) — #Promiseホロメンを1人クリックしてアーツ+50",
    ("hBP07-097.ability.1", "green_target"): "{cname} — ホロメンを1人クリックしてアーツ+20",
    ("hBP05-074.ability.1", "replace_power"): "{cname} — デッキの下に戻す手札を1枚選択",
    ("hBP10-046.art.1", "green_target"): "{cname} (アーツ) — らでんをクリックしてパワー1枚アーカイブ＆#ReGLOSS Debut2枚展開（またはスキップ）",
    ("hBP10-046.art.1", "search"): "{cname} (アーツ) — デッキから#ReGLOSSのDebutホロメン最大2枚を場に出す",
    ("hBP10-048.collab", "green_target"): "{cname} (コラボ) — コラボのらでんをクリックしてパワー1枚アーカイブ＆エール付与（またはスキップ）",
    ("hBP10-049.art.1", "swap"): "{cname} (アーツ) — 相手のホロメンを1人クリックして特殊ダメージ30",
    ("hBP10-050.bloom", "replace_power"): "{cname} (ブルーム) — ホロパワーに置く手札を1枚選択",
    ("hBP10-051.art.1", "green_target"): "{cname} (アーツ) — らでんをクリックしてパワー1枚アーカイブでアーツ+50（またはスキップ）",
    ("hBP10-052.art.1", "green_target"): "{cname} (アーツ) — 2ndらでんをクリックしてパワー3枚アーカイブ＆2人に100ダメージ（またはスキップ）",
    ("hBP10-052.art.1", "swap"): "{cname} (アーツ) — 相手のDebut以外のホロメンをクリックして特殊ダメージ100",
    ("hBP10-093.ability.1", "replace_power"): "{cname} — ホロパワーに置く手札を1枚選択",
    ("hBP08-101.ability.1", "replace_power"): "{cname} — アーカイブする手札を1枚選択",
    ("hSD17-010.ability.1", "swap"): "{cname} — 相手のDebut以外のバックホロメンを1人クリックして特殊ダメージ20",
    ("hBP09-093.ability.1", "green_target"): "{cname} — エールを付けるホロメンを1人クリック（またはスキップ）",
    ("hBP09-109.perf_end", "bloom"): "{cname} (メイクアップ) — #FLOW GLOWホロメンを追加ブルーム（またはスキップ）",
    ("hBP04-043.art.1", "swap"): "{cname} (アーツ) — 相手のホロメンを1人クリックして特殊ダメージ10（ライフ減少なし）",
    ("hBP03-088.ability.1", "green_target"): "{cname} — コラボへ移動させるバックホロメンを1人選択",
    ("hBP07-106.collab", "green_target"): "{cname} (ハトタウロス) — コラボのミオをクリックしてデッキ上に戻しホロメン回収（またはスキップ）",
    ("hBP09-032.collab", "replace_power"): "{cname} (コラボ) — 任意：デッキ上に戻すマスコット/ファンを1枚公開（またはスキップ）",
    ("hBP07-027.bloom", "green_target"): "{cname} (ブルーム) — 他のバックホロメンを1人クリックしてアーツ+30",
    ("hBP09-033.bloom", "green_target"): "{cname} (ブルーム) — 任意：ミオをクリックして山札上1枚アーカイブ（サポートならエール付与）またはスキップ",
    ("hBP07-028.art.1", "green_target"): "{cname} (アーツ) — 任意：ミオをクリックして山札上1枚アーカイブ（サポートなら+50）またはスキップ",
    ("hBP09-035.bloom", "replace_power"): "{cname} (ブルーム) — デッキの上に戻す手札を選択",
    ("hBP02-026.bloom", "recover_cheer"): "{cname} (ブルーム) — 同色エールを付けるホロメンをクリック",
    ("hBP07-003.oshi", "paint"): "{cname} (推しスキル) — デッキ上2枚から1枚を手札に加える（残りは上へ）",
    ("hBP07-003.sp_oshi", "paint"): "{cname} (SP推し) — デッキ上6枚から3枚を手札に加える（残りを上に戻し全員HP50回復）",
    ("hBP07-023.collab", "paint"): "{cname} (コラボ) — デッキ上3枚から1枚を手札に加える（残りを好きな順で上へ）",
    ("hBP07-028.collab", "paint"): "{cname} (コラボ) — デッキ上2枚から1枚を手札に加える（残りは上へ）",
    ("hBP07-106.collab", "paint"): "{cname} (ハトタウロス) — アーカイブのホロメン1枚を手札に戻す",
    ("hBP08-009.collab", "look_power"): "{cname} (コラボ) — ホロパワーからサポート1枚を手札へ（山札上→パワー）またはスキップ",
    ("hBP10-047.collab", "look_power"): "{cname} (コラボ) — ホロパワーから#文化サポート1枚を手札へ＆シャッフル（またはスキップ）",
    ("hBP08-010.bloom", "search"): "{cname} (ブルーム) — デッキからBloom＆GloomまたはGuyRySを1枚サーチ",
    ("hBP10-018.collab", "look_power"): "{cname} (コラボ) — ホロパワーから2枚を選んで手札に加える（非公開）",
    ("hBP07-091.ability.1", "paint"): "{cname} — アーカイブのホロメン1枚を手札に戻す",
    ("hBP06-087.ability.1", "paint"): "{cname} — アーカイブの儒烏風亭らでん1枚を手札に戻す",
    ("hBP10-004.oshi", "paint"): "{cname} (推しスキル) — アーカイブしたホロパワー3枚から1枚を手札に加える",
    ("hBP09-065.collab", "search"): "{cname} (コラボ) — デッキから綺々羅々ヴィヴィ最大2枚を手札へ（相手1ドロー）",
    ("hBP09-068.art.2", "search"): "{cname} (アーツ2) — デッキから#FLOW GLOWホロメン1枚を手札へ",
    ("hBP10-068.bloom", "paint"): "{cname} (ブルーム) — 任意：アーカイブの#FLOW GLOWホロメン1枚を手札へ（相手1ドロー）",
    ("hSD10-009.collab", "paint"): "{cname} (コラボ) — デッキ上から1枚を選んで手札に加える",
    ("hBP09-093.ability.1", "recover_cheer"): "{cname} — アーカイブのエール1枚を付けるホロメンをクリック",
    ("hBP09-007.oshi", "search"): "{cname} (推しスキル) — デッキから#ラミィのお酒サポート1～2枚を手札へ",
    ("hBP09-078.collab", "replace_power"): "{cname} (コラボ) — 手札1枚をアーカイブ（#ラミィのお酒でなければもう1枚）",
    ("hBP09-080.collab", "recover_cheer"): "{cname} (コラボ) — アーカイブのエール1枚を付ける#お酒ホロメンをクリック",
    ("hBP09-081.art.1", "paint"): "{cname} (アーツ) — 任意：付いているエール2枚をアーカイブして特殊ダメージ40（またはスキップ）",
    ("hBP09-081.art.1", "swap"): "{cname} (アーツ) — 相手のDebut以外のホロメンを1人クリックして特殊ダメージ40",
    ("hBP09-095.ability.1", "swap"): "{cname} — 相手のセンターまたはコラボをクリックして特殊ダメージ",
    ("hBP07-097.ability.1", "search"): "{cname} — デッキから#Promiseホロメン最大2枚を手札へ",
    ("hBP08-101.ability.1", "search"): "{cname} — デッキから#ReGLOSSホロメン最大2枚を手札へ",
    ("hBP08-092.ability.1", "search"): "{cname} — デッキからフワワとモココを1枚ずつ手札へ",
    ("hBP10-051.collab", "search"): "{cname} (コラボ) — デッキから#文化サポート1枚を手札へ",
    ("hBP09-090.ability.1", "search"): "{cname} — 推しと同名のコラボエフェクト持ちホロメンを1枚サーチ",
    ("hBP01-104.ability.1", "search"): "{cname} — デッキからDebutホロメン1枚を場に出す",
    ("hBP05-074.ability.1", "search"): "{cname} — 何枚でも入れられるDebutホロメン1～2枚を場に出す",
}

SPECIFIC_BANNERS_ZH_TW = {
    ("hBP08-037.bloom", "swap"): "{cname} (綻放) — 點選 1 位發光的對手成員造成 20 傷害",
    ("hBP08-039.art.1", "reattach"): "{cname} (藝能) — 將藍應援轉移至 1 位芙瓦瓦",
    ("hBP08-057.collab", "reattach"): "{cname} (聯動) — 將舞台應援轉移至 1 位莫可可",
    ("hBP08-059.art.1", "reattach"): "{cname} (藝能) — 將紅應援轉移至 1 位莫可可",
    ("hBP01-108.ability.1", "swap"): "{cname} — 點選 1 位對手後台成員與中央互換",
    ("hSD01-001.sp", "swap"): "{cname} (SP推技能) — 點選 1 位對手後台成員與中央互換",
    ("hSD01-001.oshi", "reattach"): "{cname} (推技能) — 將 1 張應援轉移至另一位成員",
    ("hSD12-014.collab", "green_target"): "{cname} (聯動) — 點選 1 位後台 Debut 放回牌組底部（或跳過）",
    ("hSD12-013.collab", "green_target"): "{cname} (聯動) — 點選 1 位後台 Debut 放回牌組底部（或跳過）",
    ("hBP08-012.bloom", "reattach"): "{cname} (綻放) — 點選 1 位成員放回 1 張應援至應援牌組底（或跳過）",
    ("hBP08-003.oshi", "paint"): "{cname} (推技能) — 從棄牌區將 1 張 #Advent 成員返回手牌",
    ("hBP08-003.oshi", "recover_cheer"): "{cname} (推技能) — 點選發光的 #Advent 成員以附加棄牌區應援",
    ("hBP08-034.collab", "search"): "{cname} (聯動) — 從牌組搜尋 Debut 芙瓦瓦與莫可可各 1 張登場",
    ("hBP03-038.bloom", "search"): "{cname} (綻放) — 從牌組搜尋 1 張 1st 芙瓦瓦·阿比斯加德加入手牌",
    ("hBP08-039.bloom", "green_target"): "{cname} (綻放) — 點選 1 位休息中的芙瓦瓦·阿比斯加德使其醒來",
    ("hBP08-092.ability.1", "swap"): "{cname} — 點選 1 位對手成員造成 20 特殊傷害",
    ("hSD12-015.ability.1", "recover_cheer"): "{cname} — 點選發光的成員以附加棄牌區應援",
    ("hBP03-050.art.1", "recover_cheer"): "{cname} (藝能) — 點選 #Advent 成員從應援牌組附加應援",
    ("hBP08-055.collab", "recover_cheer"): "{cname} (聯動) — 點選 #Advent 成員以附加棄牌區應援",
    ("hBP10-018.art.1", "recover_cheer"): "{cname} (藝能) — 點選 IRyS 裝備棄牌區的吉祥物／粉絲（或跳過）",
    ("hBP01-094.bloom", "green_target"): "{cname} (綻放) — 點選 1 位 #Promise 成員以指定應援顏色",
    ("hBP01-094.bloom", "recover_cheer"): "{cname} (綻放) — 點選 1 位 #Promise 成員以附加同色應援",
    ("hBP07-091.ability.1", "recover_cheer"): "{cname} — 點選 1 位成員裝備棄牌區的粉絲",
    ("hBP06-090.ability.1", "bloom"): "{cname} — 從手牌再綻放 1 位 1st 成員（或跳過）",
    ("hBP08-001.oshi", "green_target"): "{cname} (推技能) — 點選 1 位成員藝能 +20（附加紫應援則 +50）",
    ("hBP08-008.collab", "green_target"): "{cname} (聯動) — 點選 1 位 #Promise 成員藝能 +30",
    ("hBP07-055.bloom", "green_target"): "{cname} (綻放) — 點選 1 位 #Promise 成員藝能 +50",
    ("hBP07-097.ability.1", "green_target"): "{cname} — 點選 1 位成員藝能 +20",
    ("hBP05-074.ability.1", "replace_power"): "{cname} — 選擇 1 張手牌放回牌組底部",
    ("hBP10-046.art.1", "green_target"): "{cname} (藝能) — 點選發光的螺鈿棄置 1 張力量並搜尋 2 張 #ReGLOSS Debut（或跳過）",
    ("hBP10-046.art.1", "search"): "{cname} (藝能) — 從牌組搜尋最多 2 張 #ReGLOSS Debut 成員登場",
    ("hBP10-048.collab", "green_target"): "{cname} (聯動) — 點選聯動的螺鈿棄置 1 張力量並附加頂端應援（或跳過）",
    ("hBP10-049.art.1", "swap"): "{cname} (藝能) — 點選 1 位對手成員造成 30 特殊傷害",
    ("hBP10-050.bloom", "replace_power"): "{cname} (綻放) — 選擇 1 張手牌放置於力量區",
    ("hBP10-051.art.1", "green_target"): "{cname} (藝能) — 點選螺鈿棄置 1 張力量使藝能 +50（或跳過）",
    ("hBP10-052.art.1", "green_target"): "{cname} (藝能) — 點選 2nd 螺鈿棄置 3 張力量並對 2 位非 Debut 造成 100 傷害（或跳過）",
    ("hBP10-052.art.1", "swap"): "{cname} (藝能) — 點選 1 位對手非 Debut 成員造成 100 特殊傷害",
    ("hBP10-093.ability.1", "replace_power"): "{cname} — 選擇 1 張手牌放置於力量區",
    ("hBP08-101.ability.1", "replace_power"): "{cname} — 選擇 1 張手牌送至棄牌區",
    ("hSD17-010.ability.1", "swap"): "{cname} — 點選 1 位對手非 Debut 後台成員造成 20 特殊傷害",
    ("hBP09-093.ability.1", "green_target"): "{cname} — 點選 1 位成員附加應援（或跳過）",
    ("hBP09-109.perf_end", "bloom"): "{cname} (彩妝) — 可額外綻放 1 位 #FLOW GLOW 成員（或跳過）",
    ("hBP04-043.art.1", "swap"): "{cname} (藝能) — 點選 1 位對手成員造成 10 特殊傷害（不扣生命）",
    ("hBP03-088.ability.1", "green_target"): "{cname} — 選擇 1 位後台成員移至聯動區",
    ("hBP07-106.collab", "green_target"): "{cname} (鳩頭牛) — 點選聯動的大神澪將鳩頭牛放回牌組頂並回收成員（或跳過）",
    ("hBP09-032.collab", "replace_power"): "{cname} (聯動) — 選用：公開 1 張吉祥物／粉絲放回牌組頂（或跳過）",
    ("hBP07-027.bloom", "green_target"): "{cname} (綻放) — 點選其他 1 位後台成員使其藝能 +30",
    ("hBP09-033.bloom", "green_target"): "{cname} (綻放) — 選用：點選發光的大神澪棄置牌組頂 1 張（若為支援卡則附加應援）或跳過",
    ("hBP07-028.art.1", "green_target"): "{cname} (藝能) — 選用：點選發光的大神澪棄置牌組頂 1 張（若為支援卡則 +50）或跳過",
    ("hBP09-035.bloom", "replace_power"): "{cname} (綻放) — 選擇手牌放回牌組頂端",
    ("hBP02-026.bloom", "recover_cheer"): "{cname} (綻放) — 點選成員以從應援牌組附加同色應援",
    ("hBP07-003.oshi", "paint"): "{cname} (推技能) — 檢視牌組頂 2 張：選 1 張加入手牌（另 1 張放回頂端）",
    ("hBP07-003.sp_oshi", "paint"): "{cname} (SP推技能) — 檢視牌組頂 6 張：選 3 張加入手牌（餘牌排回頂端並全體回復 50）",
    ("hBP07-023.collab", "paint"): "{cname} (聯動) — 檢視牌組頂 3 張：選 1 張加入手牌（餘牌依序排回頂端）",
    ("hBP07-028.collab", "paint"): "{cname} (聯動) — 檢視牌組頂 2 張：選 1 張加入手牌（另 1 張放回頂端）",
    ("hBP07-106.collab", "paint"): "{cname} (鳩頭牛) — 從棄牌區將 1 張成員返回手牌",
    ("hBP08-009.collab", "look_power"): "{cname} (聯動) — 檢視力量區：公開 1 張支援卡加入手牌（牌組頂→力量）或跳過",
    ("hBP10-047.collab", "look_power"): "{cname} (聯動) — 檢視力量區：公開 1 張 #文化 支援卡加入手牌並洗混（或跳過）",
    ("hBP08-010.bloom", "search"): "{cname} (綻放) — 從牌組搜尋 1 張 Bloom＆Gloom 或 GuyRyS",
    ("hBP10-018.collab", "look_power"): "{cname} (聯動) — 從力量區選擇 2 張牌加入手牌（不公開）",
    ("hBP07-091.ability.1", "paint"): "{cname} — 從棄牌區將 1 張成員返回手牌",
    ("hBP06-087.ability.1", "paint"): "{cname} — 從棄牌區將 1 張儒烏風亭螺鈿返回手牌",
    ("hBP10-004.oshi", "paint"): "{cname} (推技能) — 從棄置的 3 張力量中選擇 1 張加入手牌",
    ("hBP09-065.collab", "search"): "{cname} (聯動) — 從牌組搜尋最多 2 張綺綺羅羅薇薇加入手牌（對手抽 1）",
    ("hBP09-068.art.2", "search"): "{cname} (藝能2) — 從牌組搜尋 1 張 #FLOW GLOW 成員加入手牌",
    ("hBP10-068.bloom", "paint"): "{cname} (綻放) — 選用：從棄牌區返回 1 張 #FLOW GLOW 成員（對手抽 1）",
    ("hSD10-009.collab", "paint"): "{cname} (聯動) — 從牌組頂端選擇 1 張牌加入手牌",
    ("hBP09-093.ability.1", "recover_cheer"): "{cname} — 點選成員以附加棄牌區 1 張應援",
    ("hBP09-007.oshi", "search"): "{cname} (推技能) — 從牌組搜尋 1～2 張 #菈米的酒 支援卡加入手牌",
    ("hBP09-078.collab", "replace_power"): "{cname} (聯動) — 棄置 1 張手牌（若非 #菈米的酒，再棄置 1 張）",
    ("hBP09-080.collab", "recover_cheer"): "{cname} (聯動) — 點選 #酒 成員以附加棄牌區 1 張應援",
    ("hBP09-081.art.1", "paint"): "{cname} (藝能) — 選用：棄置身上 2 張應援以造成 40 特殊傷害（或跳過）",
    ("hBP09-081.art.1", "swap"): "{cname} (藝能) — 點選 1 位對手非 Debut 成員造成 40 特殊傷害",
    ("hBP09-095.ability.1", "swap"): "{cname} — 點選對手中央或聯動成員造成特殊傷害",
    ("hBP07-097.ability.1", "search"): "{cname} — 從牌組搜尋最多 2 張 #Promise 成員加入手牌",
    ("hBP08-101.ability.1", "search"): "{cname} — 從牌組搜尋最多 2 張 #ReGLOSS 成員加入手牌",
    ("hBP08-092.ability.1", "search"): "{cname} — 從牌組搜尋芙瓦瓦與莫可可各 1 張加入手牌",
    ("hBP10-051.collab", "search"): "{cname} (聯動) — 從牌組搜尋 1 張 #文化 支援卡加入手牌",
    ("hBP09-090.ability.1", "search"): "{cname} — 從牌組搜尋 1 張與推同名且有聯動效果的成員",
    ("hBP01-104.ability.1", "search"): "{cname} — 從牌組搜尋 1 張 Debut 成員登場至舞台",
    ("hBP05-074.ability.1", "search"): "{cname} — 從牌組搜尋 1～2 張可放任意張數的 Debut 成員登場",
}


def format_effect_banner_localized(match, pending: dict, revealed_cheer: str, lang: str) -> tuple[str, str]:
    """Localized forced-effect banner for 'ja' and 'zh_tw' (EN handled verbatim by desktop_bridge)."""
    l = normalize_lang(lang)
    ja = l == "ja"
    if match.game.game_over or match.game.current_player_id != match.human or not match.legal:
        return "", ""

    if match.draft:
        mode = match.draft["mode"]
        if mode == "baton_pass":
            need = match.draft["action"].get("cost", 1)
            have = len(match.draft["take"])
            if ja:
                return "", f"バトンタッチコスト — アーカイブするエールを{need}枚選択 ({have}/{need})"
            return "", f"交棒費用 — 請選擇 {need} 張要棄置的應援 ({have}/{need})"
        if mode == "choose_penalty":
            need = match.draft["action"].get("count", 1)
            have = len(match.draft["take"])
            if ja:
                return "", f"強制マリガン ({need}回・Debutなし) — 戻す手札を{need}枚クリック ({have}/{need})"
            return "", f"強制重抽 (第{need}次・無Debut) — 請點選 {need} 張手牌放回牌組底 ({have}/{need})"
        return "", ""

    eid = pending.get("effect_id", "")
    step = pending.get("step", "")
    if eid:
        card_id = eid.split(".")[0]
        cname = match.names.get(card_id, card_id)
        trig = eid.split(".")[1] if "." in eid else ""
        trig_map = (
            {"bloom": "ブルーム", "collab": "コラボ", "art": "アーツ", "oshi": "推しスキル",
             "sp": "SPスキル", "ability": "効果", "gift": "ギフト"}
            if ja else
            {"bloom": "綻放", "collab": "聯動", "art": "藝能", "oshi": "推技能",
             "sp": "SP技能", "ability": "效果", "gift": "天賦"}
        )
        trig_lbl = trig_map.get(trig, _words(trig))
        fx_frame = (match.game.effects.frame if match.game.effects else {}) or {}

        # Dynamic step-progress & state-dependent banners
        if (eid, step) == ("hBP09-035.art.1", "green_target"):
            has_skip = any(a.get("card_id") is None and not a.get("zone") for a in match.legal)
            if has_skip:
                return card_id, (
                    f"{cname} (アーツ) — 任意：光っているミオをクリックして山札上2枚アーカイブ（サポート1枚につき+30）またはスキップ"
                    if ja else
                    f"{cname} (藝能) — 選用：點選發光的大神澪棄置牌組頂 2 張（每張支援卡 +30 藝能）或跳過"
                )
            return card_id, (
                f"{cname} (アーツ) — アーツ強化を受けるホロメンを1人クリック"
                if ja else
                f"{cname} (藝能) — 點選 1 位成員獲得藝能加成"
            )
        if (eid, step) == ("hBP08-092.ability.1", "search"):
            if fx_frame.get("phase") == "mococo":
                s = "ステップ 2/2: モココ・アビスガード1枚を手札へ" if ja else "步驟 2/2：選擇 1 張莫可可·阿比斯加德加入手牌"
            else:
                s = "ステップ 1/2: フワワ・アビスガード1枚を手札へ" if ja else "步驟 1/2：選擇 1 張芙瓦瓦·阿比斯加德加入手牌"
            return card_id, f"{cname} — {s}"
        if (eid, step) == ("hBP08-034.collab", "search"):
            if fx_frame.get("phase") == "mococo":
                s = "ステップ 2/2: Debutモココ・アビスガード1枚をバックに出す" if ja else "步驟 2/2：將 1 張 Debut 莫可可·阿比斯加德登場至後台"
            else:
                s = "ステップ 1/2: Debutフワワ・アビスガード1枚をバックに出す" if ja else "步驟 1/2：將 1 張 Debut 芙瓦瓦·阿比斯加德登場至後台"
            return card_id, f"{cname} ({trig_lbl}) — {s}"
        if (eid, step) == ("hBP09-095.ability.1", "swap"):
            kanpai_cnt = sum(1 for c in match.game.players[match.human].archive if c.has_name("君に乾杯"))
            dmg = 40 if kanpai_cnt >= 2 else 10
            if ja:
                return card_id, f"{cname} — 相手センターまたはコラボに特殊ダメージ{dmg}（アーカイブに君に乾杯 {kanpai_cnt}/2）"
            return card_id, f"{cname} — 點選對手中央或聯動造成 {dmg} 特殊傷害（棄牌區向你乾杯 {kanpai_cnt}/2）"
        if (eid, step) == ("hBP09-081.art.1", "paint"):
            if fx_frame.get("phase") == "c2":
                return card_id, (
                    f"{cname} (アーツ) — ステップ 2/2（必須）: アーカイブする2枚目のエールを選択"
                    if ja else
                    f"{cname} (藝能) — 步驟 2/2（必選）：選擇第 2 張要棄置的應援以造成 40 特殊傷害"
                )
            return card_id, (
                f"{cname} (アーツ) — ステップ 1/2（任意）: 特殊ダメージ40のためアーカイブする1枚目のエールを選択（またはスキップ）"
                if ja else
                f"{cname} (藝能) — 步驟 1/2（選用）：選擇第 1 張要棄置的應援以造成 40 特殊傷害（或跳過）"
            )
        if (eid, step) == ("hBP09-035.bloom", "replace_power"):
            idx_num = int(fx_frame.get("put_idx", 0) or 0) + 1
            tot_num = int(fx_frame.get("put_total", 2) or 2)
            if ja:
                pos = "一番上" if idx_num == 1 else "上から2番目"
                return card_id, f"{cname} (ブルーム) — ステップ {idx_num}/{tot_num}: デッキの{pos}に戻す手札を選択"
            pos = "最頂端" if idx_num == 1 else "頂端第 2 張"
            return card_id, f"{cname} (綻放) — 步驟 {idx_num}/{tot_num}：選擇要放回牌組{pos}的手牌"
        if (eid, step) == ("hBP09-078.collab", "replace_power"):
            if fx_frame.get("phase") == "disc2":
                return card_id, (
                    f"{cname} (コラボ) — ステップ 2/2: #ラミィのお酒以外のため、もう1枚手札をアーカイブ"
                    if ja else
                    f"{cname} (聯動) — 步驟 2/2：非 #菈米的酒，須再棄置 1 張手牌"
                )
            return card_id, (
                f"{cname} (コラボ) — ステップ 1/2: 手札1枚をアーカイブ（#ラミィのお酒でなければもう1枚）"
                if ja else
                f"{cname} (聯動) — 步驟 1/2：棄置 1 張手牌（若非 #菈米的酒，再棄置 1 張）"
            )
        if (eid, step) == ("hBP10-051.art.1", "green_target"):
            if int(fx_frame.get("hp_archived", 0) or 0) >= 1:
                return card_id, (
                    f"{cname} (アーツ) — 任意2枚目：らでんをクリックしてもう1枚パワーアーカイブで合計+100（またはスキップ）"
                    if ja else
                    f"{cname} (藝能) — 選用第 2 張：點選螺鈿再棄置 1 張力量合計 +100（或跳過）"
                )
            return card_id, (
                f"{cname} (アーツ) — らでんをクリックしてパワー1枚アーカイブでアーツ+50（またはスキップ）"
                if ja else
                f"{cname} (藝能) — 點選螺鈿棄置 1 張力量使藝能 +50（或跳過）"
            )
        if (eid, step) == ("hBP10-052.art.1", "swap"):
            if ja:
                t_lbl = "対象 2/2" if fx_frame.get("phase") == "t2" else "対象 1/2"
                return card_id, f"{cname} (アーツ) — {t_lbl}: 相手のDebut以外のホロメンに特殊ダメージ100"
            t_lbl = "目標 2/2" if fx_frame.get("phase") == "t2" else "目標 1/2"
            return card_id, f"{cname} (藝能) — {t_lbl}：點選對手非 Debut 成員造成 100 特殊傷害"
        if (eid, step) == ("hBP10-004.oshi", "paint"):
            has_052 = any(a.get("card_number") == "hBP10-052" for a in match.legal)
            if ja:
                extra = "（2ndらでんも自動で手札に戻ります！）" if has_052 else ""
                return card_id, f"{cname} (推しスキル) — アーカイブしたパワー3枚から1枚を手札に加える{extra}"
            extra = "（2nd 螺鈿亦會自動加入手牌！）" if has_052 else ""
            return card_id, f"{cname} (推技能) — 從棄置的 3 張力量中選 1 張加入手牌{extra}"
        if (eid, step) == ("hBP09-007.oshi", "search"):
            left = int(fx_frame.get("picks_left", 2) or 1)
            return card_id, (
                f"{cname} (推しスキル) — 選択 {3 - left}/2: #ラミィのお酒サポートを手札へ（またはスキップ）"
                if ja else
                f"{cname} (推技能) — 選擇 {3 - left}/2：搜尋 #菈米的酒 支援卡加入手牌（或跳過）"
            )
        if (eid, step) == ("hBP09-065.collab", "search"):
            left = int(fx_frame.get("picks_left", 2) or 1)
            return card_id, (
                f"{cname} (コラボ) — 選択 {3 - left}/2: 綺々羅々ヴィヴィを手札へ（相手1ドロー）"
                if ja else
                f"{cname} (聯動) — 選擇 {3 - left}/2：搜尋綺綺羅羅薇薇加入手牌（對手抽 1）"
            )
        if (eid, step) == ("hBP07-097.ability.1", "search"):
            left = int(fx_frame.get("picks_left", 2) or 1)
            return card_id, (
                f"{cname} — 選択 {3 - left}/2: #Promiseホロメンを手札へ"
                if ja else
                f"{cname} — 選擇 {3 - left}/2：搜尋 #Promise 成員加入手牌"
            )
        if (eid, step) == ("hBP08-101.ability.1", "search"):
            left = int(fx_frame.get("picks_left", 2) or 1)
            return card_id, (
                f"{cname} — 選択 {3 - left}/2: #ReGLOSSホロメンを手札へ"
                if ja else
                f"{cname} — 選擇 {3 - left}/2：搜尋 #ReGLOSS 成員加入手牌"
            )
        if (eid, step) == ("hBP10-046.art.1", "search"):
            left = int(fx_frame.get("picks_left", 2) or 1)
            return card_id, (
                f"{cname} (アーツ) — 選択 {3 - left}/2: #ReGLOSSのDebutをバックに出す（またはスキップ）"
                if ja else
                f"{cname} (藝能) — 選擇 {3 - left}/2：將 #ReGLOSS Debut 成員登場至後台（或跳過）"
            )
        if (eid, step) == ("hBP05-074.ability.1", "search"):
            dep = int(fx_frame.get("deployed", 0) or 0)
            return card_id, (
                f"{cname} — 選択 {dep + 1}/2: 何枚でも入れられるDebutを場に出す（2枚目は手札1枚を山札下へ）"
                if ja else
                f"{cname} — 選擇 {dep + 1}/2：登場任意張數 Debut（第 2 張須將 1 張手牌放回牌組底）"
            )
        if (eid, step) == ("hBP10-018.collab", "look_power"):
            left = int(fx_frame.get("picks_left", 2) or 1)
            return card_id, (
                f"{cname} (コラボ) — 選択 {3 - left}/2: ホロパワーから手札に加えるカードを選択（非公開）"
                if ja else
                f"{cname} (聯動) — 選擇 {3 - left}/2：從力量區選擇卡牌加入手牌（不公開）"
            )
        if (eid, step) == ("hBP10-018.art.1", "recover_cheer"):
            left = int(fx_frame.get("attach_left", 2) or 1)
            return card_id, (
                f"{cname} (アーツ) — 装備 {3 - left}/2: アーカイブのマスコット/ファンを付けるIRySをクリック（またはスキップ）"
                if ja else
                f"{cname} (藝能) — 裝備 {3 - left}/2：點選 IRyS 裝備棄牌區的吉祥物／粉絲（或跳過）"
            )
        if (eid, step) == ("hBP07-003.sp_oshi", "paint"):
            left = int(fx_frame.get("ltt_picks_left", 3) or 1)
            return card_id, (
                f"{cname} (SP推し) — デッキ上6枚から選択 {4 - left}/3（残りを上に戻し全員HP50回復）"
                if ja else
                f"{cname} (SP推技能) — 從牌組頂 6 張中選擇 {4 - left}/3（餘牌排回頂端並全體回復 50）"
            )

        table = SPECIFIC_BANNERS_JA if ja else SPECIFIC_BANNERS_ZH_TW
        if (eid, step) in table:
            return card_id, table[(eid, step)].format(cname=cname)

        step_desc = (
            {
                "swap": "光っている相手ホロメンを1人クリック",
                "green_target": "光っているホロメンを1人クリック",
                "send_top": "公開されたエールを付けるホロメンをクリック",
                "reattach": "付け替えるエールを選択",
                "roll": "サイコロを振るかスキップ",
                "move_back": "コラボホロメンをバックへ戻すか残る",
                "recover_cheer": "エールと対象ホロメンを選択",
                "look_and_order": "カードを確認して順番を選択",
                "search": "デッキから対象カードを選択",
            }
            if ja else
            {
                "swap": "點選 1 位發光的對手成員",
                "green_target": "點選舞台上 1 位發光的成員",
                "send_top": "點選 1 位發光的成員附加翻開的應援",
                "reattach": "選擇要轉移的應援",
                "roll": "擲骰子或跳過",
                "move_back": "將聯動成員移回後台或留場",
                "recover_cheer": "選擇應援與目標成員",
                "look_and_order": "檢視卡牌並決定順序",
                "search": "從牌組搜尋符合條件的卡牌",
            }
        ).get(step, _words(step))
        return card_id, f"{cname} ({trig_lbl}) — {step_desc}"

    first_type = match.legal[0].get("type", "")
    if first_type == "promote_center":
        return "", (
            "センターがダウン — 光っているバックホロメンを1人クリックしてセンターに出す"
            if ja else
            "中央成員被擊倒 — 點選 1 位發光的後台成員推上中央"
        )
    if first_type == "attach_cheer":
        cname = match.names.get(revealed_cheer, "エール" if ja else "應援")
        return revealed_cheer, (
            f"エールステップ — 光っているホロメンをクリックして{cname}を付ける"
            if ja else
            f"應援步驟 — 點選 1 位發光的成員以附加{cname}"
        )
    if first_type == "attach_life":
        cname = match.names.get(revealed_cheer, "ライフエール" if ja else "生命應援")
        return revealed_cheer, (
            f"ライフダメージ — 光っているホロメンをクリックして{cname}を付ける"
            if ja else
            f"生命傷害 — 點選 1 位發光的成員以附加{cname}"
        )
    first_pid = match.view.get("first_player_id")
    if ja:
        order_prefix = "先攻" if first_pid == match.human else ("後攻" if first_pid == match.bot else "対戦準備")
    else:
        order_prefix = "你先攻" if first_pid == match.human else ("你後攻" if first_pid == match.bot else "開場準備")

    if first_type == "choose_first":
        return "", ("先攻・後攻 — 先攻プレイヤーを選択" if ja else "先後攻 — 請選擇先攻玩家")
    if first_type == "voluntary_mulligan":
        if ja:
            hint = "1ターン目アーツ・LIMITED不可" if first_pid == match.human else "1ターン目アーツ・LIMITED可"
            return "", f"{order_prefix}（{hint}）— 初手をキープまたはマリガン"
        hint = "第1回合不可攻擊／LIMITED" if first_pid == match.human else "第1回合可攻擊與LIMITED"
        return "", f"{order_prefix}（{hint}）— 保留起手或重抽？"
    if first_type == "choose_center":
        return "", (
            f"{order_prefix} — Debutホロメンを1人センターに配置（クリックまたはドラッグ）"
            if ja else
            f"{order_prefix} — 請將 1 位 Debut 成員配置於中央（點擊或拖曳）"
        )
    if first_type in ("place_back", "finish_back"):
        return "", (
            f"{order_prefix} — Debutをバックに配置して「配置を完了」をクリック"
            if ja else
            f"{order_prefix} — 將 Debut 配置至後台，再點選「完成配置」"
        )
    return "", ""


# =========================================================================
# Cheer Transfer Modal Texts & Draft Picker Texts
# =========================================================================

def format_cheer_transfer_title(trigger_name: str, trig: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    if l == "en":
        trig_lbl = {"art": "Art", "collab": "Collab", "oshi": "Oshi Skill", "ability": "Effect"}.get(trig, "")
        return f"{trigger_name} ({trig_lbl}) · Transfer Cheer" if trig_lbl else f"{trigger_name} · Transfer Cheer"
    if l == "ja":
        trig_lbl = {"art": "アーツ", "collab": "コラボ", "oshi": "推しスキル", "ability": "効果"}.get(trig, "")
        return f"{trigger_name} ({trig_lbl}) · エール付け替え" if trig_lbl else f"{trigger_name} · エール付け替え"
    trig_lbl = {"art": "藝能", "collab": "聯動", "oshi": "推技能", "ability": "效果"}.get(trig, "")
    return f"{trigger_name} ({trig_lbl}) · 轉移應援" if trig_lbl else f"{trigger_name} · 轉移應援"


def format_cheer_transfer_attack_subtitle(
    tgt_zone: str,
    total_dmg: int | None,
    locked_bonus: bool,
    lang: str = "en",
) -> str:
    l = normalize_lang(lang)
    if l == "en":
        tgt_label = f"Opponent {tgt_zone}"
        if total_dmg is not None:
            note = " (Cheer bonus already locked in)" if locked_bonus else ""
            return f"Attacking {tgt_label} for {total_dmg} dmg{note} — Resolve Art effect before damage"
        return f"Attacking {tgt_label} — Resolve Art effect before damage"
    tz = format_zone(tgt_zone, l)
    if l == "ja":
        if total_dmg is not None:
            note = "（エール補正は確定済み）" if locked_bonus else ""
            return f"攻撃中: 相手{tz}に{total_dmg}ダメージ{note} — ダメージ前にアーツ効果を解決"
        return f"攻撃中: 相手{tz} — ダメージ前にアーツ効果を解決"
    if total_dmg is not None:
        note = "（應援加成已鎖定）" if locked_bonus else ""
        return f"攻擊中：對對手{tz}造成 {total_dmg} 傷害{note} — 傷害結算前先處理藝能效果"
    return f"攻擊中：對手{tz} — 傷害結算前先處理藝能效果"


def format_cheer_transfer_hololis_subtitle(is_move2: bool, lang: str = "en") -> str:
    l = normalize_lang(lang)
    if l == "en":
        if is_move2:
            return "Move 2/2 — Optional: transfer 1 more Cheer (or Skip)"
        return "Move 1/2 — Transfer 1 Cheer (you can move a 2nd Cheer to another target next)"
    if l == "ja":
        if is_move2:
            return "移動 2/2 — 任意：もう1枚エールを付け替え（またはスキップ）"
        return "移動 1/2 — エールを1枚付け替え（続けて2枚目を別対象へ移動可能）"
    if is_move2:
        return "移動 2/2 — 選用：再轉移 1 張應援（或跳過）"
    return "移動 1/2 — 轉移 1 張應援（接著可再將第 2 張移至其他目標）"


def format_draft_strings(mode: str, a: dict, d: dict, is_top: bool, left_count: int, lang: str = "en") -> dict[str, str]:
    """Return localized button labels & prompt for Match.draft_options()."""
    l = normalize_lang(lang)
    if l == "en":
        if mode == "take":
            return {
                "verb": "Take",
                "done_btn": "Finish choosing cards for hand",
                "cancel_btn": "Cancel selection",
                "prompt": f"Choose up to {a['max_take']} for your hand. Selected {len(d['take'])}.",
            }
        if mode == "bottom":
            no_elig = not a.get("max_take")
            return {
                "verb": "Place next",
                "done_btn": (
                    ("Confirm TOP order" if left_count == 0 else "Keep order & confirm")
                    if is_top else
                    ("Confirm bottom order" if left_count == 0 else "Keep order & confirm")
                ),
                "cancel_btn": "Cancel selection",
                "prompt": (
                    "Choose TOP-of-deck order (1st = very top card drawn next)."
                    if is_top else
                    (
                        "No eligible cards found — choose bottom-of-deck order (nearest top first)."
                        if no_elig else
                        "Choose bottom cards in order, nearest the top first."
                    )
                ),
            }
        cost = a["count"] if mode == "choose_penalty" else a["cost"]
        return {
            "verb": "Select",
            "confirm_btn": "Confirm selection",
            "cancel_btn": "Cancel selection",
            "prompt": f"Select {cost} {'hand cards in bottom order' if mode == 'choose_penalty' else 'Cheer to archive'}. Selected {len(d['take'])}.",
        }

    ja = l == "ja"
    if mode == "take":
        return {
            "verb": "手札へ" if ja else "加入手牌",
            "done_btn": "次へ: 残りの順番" if ja else "下一步: 排列餘牌",
            "cancel_btn": "やり直す" if ja else "重新選擇",
            "prompt": (
                f"手札に加えるカードを最大{a['max_take']}枚選択してください（選択中: {len(d['take'])}）。"
                if ja else
                f"請選擇最多 {a['max_take']} 張加入手牌（已選 {len(d['take'])}）。"
            ),
        }
    if mode == "bottom":
        no_elig = not a.get("max_take")
        if ja:
            done_btn = (
                ("山札上の順番を確定" if left_count == 0 else "このまま確定")
                if is_top else
                ("山札下の順番を確定" if left_count == 0 else "このまま確定")
            )
            prompt = (
                "山札の上に戻す順番を選択してください（1番目＝次に引く一番上のカード）。"
                if is_top else
                (
                    "対象カードがありません — デッキの下に戻す順番を選んでください（上から順）。"
                    if no_elig else
                    "デッキの下に戻す順番を選んでください（上から順）。"
                )
            )
            return {"verb": "次へ配置", "done_btn": done_btn, "cancel_btn": "やり直す", "prompt": prompt}
        done_btn = (
            ("確認牌組頂順序" if left_count == 0 else "保持順序並確認")
            if is_top else
            ("確認牌組底順序" if left_count == 0 else "保持順序並確認")
        )
        prompt = (
            "請選擇放回牌組頂端的順序（第 1 張為最頂端、下次優先抽到）。"
            if is_top else
            (
                "未找到符合條件的卡牌 — 請決定放回牌組底部的順序（先選者在較上方）。"
                if no_elig else
                "請依序選擇放回牌組底部的卡牌（先選者在較上方）。"
            )
        )
        return {"verb": "依序放置", "done_btn": done_btn, "cancel_btn": "重新選擇", "prompt": prompt}

    cost = a["count"] if mode == "choose_penalty" else a["cost"]
    if ja:
        what = "下に戻す手札" if mode == "choose_penalty" else "アーカイブするエール"
        return {
            "verb": "選択",
            "confirm_btn": "確定",
            "cancel_btn": "キャンセル",
            "prompt": f"{what}を{cost}枚選択してください（選択中: {len(d['take'])}）。",
        }
    what = "要放回牌組底的手牌" if mode == "choose_penalty" else "要棄置的應援"
    return {
        "verb": "選擇",
        "confirm_btn": "確認",
        "cancel_btn": "取消",
        "prompt": f"請選擇 {cost} 張{what}（已選 {len(d['take'])}）。",
    }


def format_default_prompt(decision_type: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    prompts = {
        "en": {
            "default": "Choose your next action.",
            "voluntary_mulligan": "Keep this opening hand or redraw it.",
            "choose_center": "Choose a Debut holomem for Center.",
            "choose_first": "Choose who takes the first turn.",
            "finish_back": "Place your starting Back holomem, then finish.",
            "attach_cheer": "Choose a holomem for the revealed Cheer.",
            "attach_life": "Choose a holomem for the revealed Life Cheer.",
        },
        "ja": {
            "default": "次の行動を選んでください。",
            "voluntary_mulligan": "初期手札をキープするかマリガンしてください。",
            "choose_center": "センターに置くDebutホロメンを選んでください。",
            "choose_first": "先攻プレイヤーを選んでください。",
            "finish_back": "バックホロメンを配置し、配置を完了してください。",
            "attach_cheer": "公開されたエールを付けるホロメンを選んでください。",
            "attach_life": "公開されたライフエールを付けるホロメンを選んでください。",
        },
        "zh_tw": {
            "default": "請選擇下一個行動。",
            "voluntary_mulligan": "保留這組起手牌或重抽。",
            "choose_center": "請選擇 1 位 Debut 成員配置於中央。",
            "choose_first": "請選擇先攻玩家。",
            "finish_back": "配置開場後台成員後點選完成配置。",
            "attach_cheer": "請選擇要附加翻開應援的成員。",
            "attach_life": "請選擇要附加翻開生命應援的成員。",
        },
    }
    tbl = prompts[l]
    return tbl.get(decision_type, tbl["default"])


def format_bot_resolving(bot_name: str, lang: str = "en") -> str:
    l = normalize_lang(lang)
    if l == "ja":
        return f"{bot_name} が選択を処理しています。"
    if l == "zh_tw":
        return f"{bot_name} 正在處理選擇。"
    return f"{bot_name} is resolving a choice."
