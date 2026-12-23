using System;

namespace Holobot
{
    [Serializable] public class CardSet { public CardInfo[] cards; }
    [Serializable] public class CardInfo
    {
        public string card_id, display_name_en, summary_en, image, card_type, bloom_level;
        public string[] colors;
        public bool limited;
        public int hp, life;
        public ArtInfo[] arts;
    }
    [Serializable] public class ArtInfo { public string printed_damage; public CostInfo[] cost; }
    [Serializable] public class CostInfo { public string color; public int amount; }
    [Serializable] public class Choice
    {
        public string label, number, phaseEnd, actionKind, damageBreakdown;
        public bool inspect, spSkill, cancelSelection, hasRandomBonus;
        public int art, baseDamage, previewDamage, weaknessBonus;
        public string[] cards;
    }
    [Serializable] public class SupportAttachmentInfo { public string number, subtype, name; }
    [Serializable] public class Slot
    {
        public string zone, number;
        public bool hidden, rested;
        public int hp, damage;
        public string[] attachments;
        public SupportAttachmentInfo[] supportAttachments;
    }
    [Serializable] public class Side
    {
        public string oshi;
        public string[] hand, archive;
        public int count, deck, cheer, life, power;
        public Slot[] slots;
    }
    [Serializable] public class BoardEvent
    {
        public string kind, source, target, number;
        public int damage, art;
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
        public string title, triggerCard;
        public bool canSkip;
        public int maxTotal;
        public CheerTransferTarget[] targets;
        public CheerTransferSource[] sources;
    }
    [Serializable] public class TableState
    {
        public int version, seed, turn, botSteps;
        public HandDrop[] drops; public string picker, pickerTitle; public int[] pickOrder;
        public string phase, active, result, reason, prompt, error;
        public string effectBannerCard, effectBannerText;
        public CheerTransferState cheerTransfer;
        public bool gameOver, botPending;
        public string botMessage, humanName, botName, revealedCheer;
        public string humanDeck, botDeck;
        public DeckInfo[] decks;
        public Choice[] options;
        public BoardEvent[] boardEvents;
        public string[] log, inspected, draftSelected;
        public Side human, bot;
    }
}
