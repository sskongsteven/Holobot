using System;

namespace Holobot
{
    [Serializable] public class CardSet { public CardInfo[] cards; }
    [Serializable] public class CardInfo
    {
        public string card_id, name_ja, display_name_en, display_name_zh_tw;
        public string summary_en, summary_ja, summary_zh_tw;
        public string image, card_type, bloom_level, support_subtype;
        public string[] colors, tags, tags_ja, tags_zh_tw;
        public bool limited, is_buzz;
        public int hp, life, baton_pass_cost;
        public ArtInfo[] arts;
    }
    [Serializable] public class ArtInfo { public string name_ja, printed_damage; public CostInfo[] cost; }
    [Serializable] public class CostInfo { public string color; public int amount; }
    [Serializable] public class Choice
    {
        public string label, number, phaseEnd, actionKind, damageBreakdown;
        public bool inspect, spSkill, cancelSelection, hasRandomBonus;
        public int art, baseDamage, previewDamage, weaknessBonus;
        public string[] cards;
    }
    [Serializable] public class SupportAttachmentInfo { public string number, subtype, name; }
    [Serializable] public class LiveArtInfo
    {
        public int artIndex, baseDamage, previewDamage, weaknessBonus, costDelta;
        public bool hasRandomBonus, costModified;
        public string damageBreakdown, effectiveCost;
    }
    [Serializable] public class Slot
    {
        public string zone, number;
        public bool hidden, rested, lockedRest, chickenArmed;
        public int hp, damage, attackBonus;
        public string[] attachments;
        public SupportAttachmentInfo[] supportAttachments;
        public LiveArtInfo[] liveArts;
    }
    [Serializable] public class Side
    {
        public string oshi;
        public string[] hand, archive;
        public int count, deck, cheer, life, power;
        public bool oshiUsed, spUsed, limitedUsed;
        public Slot[] slots;
    }
    [Serializable] public class BoardEvent
    {
        public string kind, source, target, number;
        public int damage, art;
    }
    [Serializable] public class LogEntry
    {
        public int turn, damage;
        public string side, turnOwner, kind, cardNumber, targetCardNumber, badge, title, detail;
    }
    [Serializable] public class HandDrop { public string hand, zone; }
    [Serializable] public class DeckEntry { public string card_id; public int quantity; }
    [Serializable] public class DeckInfo
    {
        public string slug, name, fullName, oshi;
        public string[] cheerColors;
        public DeckEntry[] main, cheer;
    }
    [Serializable] public class CheerTransferTarget { public string zone, number, name; public int currentCheer; }
    [Serializable] public class CheerTransferSource
    {
        public string sourceZone, sourceNumber, sourceName, color, cheerNumber;
        public int available;
        public string[] allowedTargets;
    }
    [Serializable] public class CheerTransferState
    {
        public string title, subtitle, triggerCard;
        public bool canSkip, isAttackContext;
        public int maxTotal;
        public CheerTransferTarget[] targets;
        public CheerTransferSource[] sources;
    }
    [Serializable] public class TableState
    {
        public int version, seed, turn, botSteps;
        public HandDrop[] drops; public string picker, pickerTitle; public int[] pickOrder; public bool pickTopOrder;
        public string phase, active, firstPlayer, turnOrder, result, reason, prompt, error;
        public string effectBannerCard, effectBannerText;
        public CheerTransferState cheerTransfer;
        public bool gameOver, botPending;
        public float aiWinRate = -1f;
        public string botMessage, humanName, botName, revealedCheer;
        public string humanDeck, botDeck;
        public DeckInfo[] decks;
        public Choice[] options;
        public BoardEvent[] boardEvents;
        public LogEntry[] logEntries;
        public string[] log, inspected, draftSelected;
        public Side human, bot;
    }
}
