from apps.imports.services.grouping import group_deals
from apps.imports.tests.stage7_support import make_deal, utc
from django.test import SimpleTestCase


class PositionIdGroupingTests(SimpleTestCase):
    def test_deals_sharing_a_position_become_one_group(self):
        groups = group_deals(
            [
                make_deal(
                    ticket="1", position_id="555", volume="0.20", executed_at=utc(10)
                ),
                make_deal(
                    ticket="2",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    volume="0.10",
                    executed_at=utc(10, 30),
                ),
                make_deal(
                    ticket="3",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    volume="0.10",
                    executed_at=utc(11),
                ),
            ]
        )

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].key, "position:555")
        self.assertEqual(groups[0].deal_count, 3)
        self.assertEqual(groups[0].direction, "BUY")
        self.assertTrue(groups[0].is_closed)

    def test_two_positions_stay_separate(self):
        groups = group_deals(
            [
                make_deal(ticket="1", position_id="555", executed_at=utc(10)),
                make_deal(ticket="2", position_id="777", executed_at=utc(10, 5)),                make_deal(
                    ticket="3",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    executed_at=utc(11),
                ),
                make_deal(
                    ticket="4",
                    position_id="777",
                    direction="SELL",
                    classification="OUT",
                    executed_at=utc(11, 5),
                ),
            ]
        )

        self.assertEqual([group.key for group in groups], ["position:555", "position:777"])
        self.assertTrue(all(group.is_closed for group in groups))

    def test_partial_exits_stay_in_one_group(self):
        groups = group_deals(
            [
                make_deal(ticket="1", position_id="555", volume="0.20"),
                make_deal(
                    ticket="2",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    volume="0.10",
                ),
                make_deal(
                    ticket="3",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    volume="0.10",
                ),
            ]
        )

        self.assertEqual(len(groups), 1)
        self.assertTrue(groups[0].is_closed)
        self.assertEqual(groups[0].entry_volume, groups[0].exit_volume)

    def test_open_group_is_executable(self):
        groups = group_deals([make_deal(ticket="1", position_id="555")])

        self.assertFalse(groups[0].is_closed)
        self.assertTrue(groups[0].is_executable)

    def test_immediate_reversal_with_new_position_id_is_one_group(self):
        groups = group_deals(
            [
                make_deal(ticket="1", position_id="555", executed_at=utc(10)),
                make_deal(
                    ticket="2",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    executed_at=utc(11),
                ),
                make_deal(
                    ticket="3",
                    position_id="777",
                    direction="SELL",
                    executed_at=utc(11),
                ),
                make_deal(
                    ticket="4",
                    position_id="777",
                    classification="OUT",
                    executed_at=utc(12),
                ),
            ]
        )

        self.assertEqual(len(groups), 1)
        self.assertTrue(groups[0].is_reversal)
        self.assertEqual(groups[0].deal_count, 4)
        self.assertEqual(groups[0].position_ids, ["555", "777"])
        self.assertEqual(groups[0].direction, "BUY")

    def test_reversal_with_gap_is_two_groups(self):
        groups = group_deals(
            [
                make_deal(ticket="1", position_id="555", executed_at=utc(10)),
                make_deal(
                    ticket="2",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    executed_at=utc(11),
                ),
                make_deal(
                    ticket="3",
                    position_id="777",
                    direction="SELL",
                    executed_at=utc(11, 1),
                ),
            ]
        )

        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0].key, "position:555")
        self.assertEqual(groups[1].key, "position:777")


class FallbackEpisodeGroupingTests(SimpleTestCase):
    def test_without_position_ids_deals_form_episodes(self):
        groups = group_deals(
            [
                make_deal(ticket="1", executed_at=utc(10)),
                make_deal(
                    ticket="2",
                    direction="SELL",
                    classification="OUT",
                    executed_at=utc(11),
                ),
                make_deal(ticket="3", executed_at=utc(12)),
                make_deal(
                    ticket="4",
                    direction="SELL",
                    classification="OUT",
                    executed_at=utc(13),
                ),
            ]
        )

        self.assertEqual(len(groups), 2)
        self.assertEqual([group.key for group in groups], ["episode:EURUSD:0", "episode:EURUSD:1"])
        self.assertTrue(all(group.is_closed for group in groups))

    def test_interleaved_symbols_do_not_split_an_episode(self):
        groups = group_deals(
            [
                make_deal(ticket="1", symbol="EURUSD", executed_at=utc(10)),
                make_deal(ticket="2", symbol="GBPUSD", executed_at=utc(10, 30)),
                make_deal(
                    ticket="3",
                    symbol="EURUSD",
                    direction="SELL",
                    classification="OUT",
                    executed_at=utc(11),
                ),
            ]
        )

        self.assertEqual(len(groups), 2)
        by_symbol = {group.symbol: group for group in groups}
        self.assertTrue(by_symbol["EURUSD"].is_closed)
        self.assertFalse(by_symbol["GBPUSD"].is_closed)


class UnsupportedSequenceTests(SimpleTestCase):
    def test_out_by_is_unsupported(self):
        groups = group_deals(
            [
                make_deal(ticket="1", position_id="555"),
                make_deal(
                    ticket="2",
                    position_id="555",
                    direction="SELL",
                    classification="OUT_BY",
                ),
            ]
        )

        self.assertEqual(len(groups), 1)
        self.assertFalse(groups[0].is_executable)
        self.assertIn("out-by", groups[0].unsupported_reason)

    def test_exit_without_entry_is_unsupported(self):
        groups = group_deals(
            [
                make_deal(
                    ticket="1",
                    position_id="999",
                    direction="SELL",
                    classification="OUT",
                )
            ]
        )

        self.assertFalse(groups[0].is_executable)
        self.assertIn("no opening deal", groups[0].unsupported_reason)

    def test_exit_volume_above_entry_is_unsupported(self):
        groups = group_deals(
            [
                make_deal(ticket="1", position_id="555", volume="0.10"),
                make_deal(
                    ticket="2",
                    position_id="555",
                    direction="SELL",
                    classification="OUT",
                    volume="0.20",
                ),
            ]
        )

        self.assertFalse(groups[0].is_executable)
        self.assertIn("Exit volume exceeds entry volume", groups[0].unsupported_reason)
