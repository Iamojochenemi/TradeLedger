"""Geometry tests for the server-rendered SVG charts."""

from decimal import Decimal

from django.test import SimpleTestCase

from apps.analytics.charts import bar_chart, line_chart, period_entries


class LineChartTests(SimpleTestCase):
    def test_empty_series_has_no_data_and_no_path(self):
        chart = line_chart([])

        self.assertFalse(chart.has_data)
        self.assertEqual(chart.line_path, "")
        self.assertEqual(chart.area_path, "")

    def test_zero_is_always_inside_the_value_range(self):
        rising = line_chart([Decimal("10"), Decimal("20")])
        falling = line_chart([Decimal("-10"), Decimal("-20")])

        self.assertEqual(rising.low, Decimal("0"))
        self.assertEqual(rising.high, Decimal("20"))
        self.assertEqual(falling.low, Decimal("-20"))
        self.assertEqual(falling.high, Decimal("0"))

    def test_rising_series_descends_in_pixels(self):
        chart = line_chart([Decimal("10"), Decimal("20")])

        self.assertGreater(chart.points[0].y, chart.points[1].y)
        self.assertEqual(chart.points[0].x, 16)
        self.assertEqual(chart.points[-1].x, chart.width - 16)

    def test_single_value_is_drawn_as_a_flat_segment(self):
        chart = line_chart([Decimal("5")])

        self.assertTrue(chart.has_data)
        self.assertEqual(len(chart.points), 2)
        self.assertEqual(chart.points[0].y, chart.points[1].y)

    def test_all_zero_series_sits_on_the_middle_line(self):
        chart = line_chart([Decimal("0"), Decimal("0")])

        middle = chart.height / 2
        self.assertEqual(chart.points[0].y, middle)
        self.assertEqual(chart.zero_y, middle)

    def test_area_path_closes_back_to_the_zero_line(self):
        chart = line_chart([Decimal("10"), Decimal("20")])

        self.assertTrue(chart.area_path.startswith(chart.line_path))
        self.assertTrue(chart.area_path.endswith("Z"))
        self.assertIn(f",{chart.zero_y} L", chart.area_path)


class BarChartTests(SimpleTestCase):
    def test_empty_entries_have_no_data(self):
        chart = bar_chart([])

        self.assertFalse(chart.has_data)
        self.assertEqual(chart.bars, ())

    def test_positive_and_negative_bars_sit_on_opposite_sides(self):
        chart = bar_chart([("2026-01", Decimal("20")), ("2026-02", Decimal("-10"))])

        positive, negative = chart.bars
        self.assertTrue(positive.positive)
        self.assertFalse(negative.positive)
        self.assertLessEqual(positive.y, chart.zero_y)
        self.assertAlmostEqual(positive.y + positive.height, chart.zero_y, places=1)
        self.assertAlmostEqual(negative.y, chart.zero_y, places=1)
        self.assertGreater(positive.height, negative.height)

    def test_all_positive_bars_rise_from_the_bottom(self):
        chart = bar_chart([("2026-01", Decimal("5")), ("2026-02", Decimal("10"))])

        self.assertEqual(chart.zero_y, chart.height - 16)
        for bar in chart.bars:
            self.assertAlmostEqual(bar.y + bar.height, chart.zero_y, places=1)

    def test_all_negative_bars_hang_from_the_top(self):
        chart = bar_chart([("2026-01", Decimal("-5")), ("2026-02", Decimal("-10"))])

        self.assertAlmostEqual(chart.zero_y, 16)
        for bar in chart.bars:
            self.assertAlmostEqual(bar.y, chart.zero_y, places=1)

    def test_bars_do_not_overlap(self):
        chart = bar_chart([("a", Decimal("1")), ("b", Decimal("2"))])

        first, second = chart.bars
        self.assertLess(first.x + first.width, second.x + 1)


class PeriodEntriesTests(SimpleTestCase):
    class _Group:
        def __init__(self, label, net_pnl):
            self.label = label
            self.metrics = type(
                "Metrics", (), {"overall": type("Overall", (), {"net_pnl": net_pnl})()}
            )()

    def test_limit_keeps_the_most_recent_periods(self):
        groups = [self._Group(f"2026-0{i}", Decimal(i)) for i in range(1, 6)]

        entries = period_entries(groups, limit=2)

        self.assertEqual([label for label, _ in entries], ["2026-04", "2026-05"])

    def test_no_limit_keeps_everything(self):
        groups = [self._Group("2026-01", Decimal("1"))]

        self.assertEqual(len(period_entries(groups)), 1)
