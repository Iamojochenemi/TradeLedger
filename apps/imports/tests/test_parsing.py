from django.test import SimpleTestCase

from apps.imports.services.parsing import EmptyFile, probe_bytes

DEAL_COLUMNS = [
    "Time",
    "Deal",
    "Symbol",
    "Type",
    "Direction",
    "Volume",
    "Price",
    "Order",
    "Commission",
    "Swap",
    "Profit",
    "Balance",
    "Comment",
]

DEAL_VALUES = [
    "2024.01.15 12:30:00",
    "1001",
    "EURUSD",
    "buy",
    "in",
    "0.10",
    "1.10000",
    "500",
    "-0.50",
    "0.00",
    "0.00",
    "10000.00",
    "entry",
]


def build(separator=",", values=None, columns=None):
    columns = columns or DEAL_COLUMNS
    values = values or DEAL_VALUES
    return separator.join(columns) + "\n" + separator.join(values) + "\n"


class ProbeDialectTests(SimpleTestCase):
    def test_comma_export(self):
        result = probe_bytes(build(",").encode("utf-8"))
        self.assertEqual(result.dialect.separator, ",")
        self.assertEqual(len(result.header), 13)
        self.assertEqual(len(result.rows), 1)

    def test_semicolon_export(self):
        result = probe_bytes(build(";").encode("utf-8"))
        self.assertEqual(result.dialect.separator, ";")
        self.assertEqual(result.header[0], "Time")
        self.assertEqual(result.rows[0].raw[1], "1001")

    def test_tab_export(self):
        result = probe_bytes(build("\t").encode("utf-8"))
        self.assertEqual(result.dialect.separator, "\t")
        self.assertEqual(result.rows[0].raw[2], "EURUSD")

    def test_leading_blank_lines_are_skipped(self):
        text = "\n\n" + build(";")

        result = probe_bytes(text.encode("utf-8"))

        self.assertEqual(result.header[0], "Time")
        self.assertEqual(len(result.rows), 1)
        self.assertEqual(result.rows[0].raw[0], "2024.01.15 12:30:00")

    def test_header_only_file_has_no_data_rows(self):
        text = ",".join(DEAL_COLUMNS) + "\n"

        result = probe_bytes(text.encode("utf-8"))

        self.assertEqual(result.rows, [])

    def test_blank_file_is_rejected(self):
        with self.assertRaises(EmptyFile):
            probe_bytes(b"\n\n\n")


class ProbeEncodingTests(SimpleTestCase):
    def test_utf8_bom_is_stripped(self):
        text = "\ufeff" + build(",")

        result = probe_bytes(text.encode("utf-8"))

        self.assertEqual(result.header[0], "Time")

    def test_cp1252_comments_decode(self):
        values = [*DEAL_VALUES]
        values[-1] = "Café entry"
        text = build(";", values=values)

        result = probe_bytes(text.encode("cp1252"))

        self.assertEqual(result.encoding, "cp1252")
        self.assertEqual(result.rows[0].raw[-1], "Café entry")
