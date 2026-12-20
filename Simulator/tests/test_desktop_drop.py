import unittest

from desktop_bridge import Match


class DesktopDropTests(unittest.TestCase):
    def test_drop_uses_physical_hand_copy_and_exact_back_slot(self):
        match=Match(42,{})
        state=match.snapshot()
        state=match.choose(state['version'],0)
        self.assertTrue(all(drop['zone']=='own/Center' for drop in state['drops']))
        state=match.drop(state['version'],0)
        target=next(i for i,d in enumerate(state['drops']) if d['zone']=='own/Back6')
        action=match.drop_actions[target].copy()
        version=state['version']
        for invalid in (-1, len(state['drops']), True):
            with self.assertRaises(ValueError): match.drop(version,invalid)
        self.assertEqual(state,match.snapshot())
        after=match.drop(version,target)
        self.assertEqual(match.game.players[match.human].zones['Back6'].id,action['card_id'])
        self.assertNotIn('own/Back6',[drop['zone'] for drop in after['drops']])
        with self.assertRaises(ValueError): match.drop(version,target)
        self.assertEqual(after,match.snapshot())
