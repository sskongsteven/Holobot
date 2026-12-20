using System.Collections.Generic;

namespace Holobot
{
    public sealed class AttachedCheer
    {
        public readonly string ColorName, CardNumber;
        public int Count { get; private set; }

        AttachedCheer(string colorName, string cardNumber)
        {
            ColorName = colorName;
            CardNumber = cardNumber;
        }

        public static List<AttachedCheer> Read(Slot slot, Dictionary<string, CardInfo> catalog)
        {
            var groups = new List<AttachedCheer>();
            foreach (string number in slot.attachments ?? new string[0]) {
                CardInfo card;
                if (string.IsNullOrEmpty(number) || !catalog.TryGetValue(number, out card) ||
                    card.card_type != "cheer" || card.colors == null || card.colors.Length == 0) continue;
                string color = card.colors[0];
                var group = groups.Find(g => g.ColorName == color);
                if (group == null) {
                    group = new AttachedCheer(color, number);
                    groups.Add(group);
                }
                group.Count++;
            }
            groups.Sort((a,b) => string.CompareOrdinal(a.ColorName, b.ColorName));
            return groups;
        }
    }
}
