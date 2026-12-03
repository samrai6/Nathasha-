import importlib.util
from pathlib import Path
import unittest


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "bot"
    / "helper"
    / "ext_utils"
    / "command_parser.py"
)
SPEC = importlib.util.spec_from_file_location("command_parser", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
parse_mirror_args = MODULE.parse_mirror_args


def defaults():
    return {
        "link": "",
        "-ud": "",
        "-dump": "",
        "-n": "",
        "-name": "",
        "-b": False,
        "-bulk": False,
        "-d": False,
        "-z": False,
        "-seed": False,
    }


class MirrorCommandParserTests(unittest.TestCase):
    def test_negative_dump_chat_id_and_url(self):
        args = parse_mirror_args(
            "/leech -ud -1002575745911 https://gofile.io/d/7h821bRt",
            defaults(),
        )
        self.assertEqual(args["-ud"], "-1002575745911")
        self.assertEqual(args["link"], "https://gofile.io/d/7h821bRt")

    def test_quoted_name_does_not_swallow_url(self):
        args = parse_mirror_args(
            '/leech -n "Pushpaka Vimanam S01" -ud -1002575745911 https://example.com/file',
            defaults(),
        )
        self.assertEqual(args["-n"], "Pushpaka Vimanam S01")
        self.assertEqual(args["-ud"], "-1002575745911")
        self.assertEqual(args["link"], "https://example.com/file")

    def test_bulk_range_and_url(self):
        args = parse_mirror_args(
            "/leech -b 1:4 -ud -1002575745911 https://example.com/list",
            defaults(),
        )
        self.assertEqual(args["-b"], "1:4")
        self.assertEqual(args["link"], "https://example.com/list")


    def test_dump_alias_with_negative_chat_id(self):
        args = parse_mirror_args(
            "/leech -dump -1002575745911 https://gofile.io/d/7h821bRt",
            defaults(),
        )
        self.assertEqual(args["-dump"], "-1002575745911")
        self.assertEqual(args["link"], "https://gofile.io/d/7h821bRt")

    def test_multi_word_name_keeps_following_url(self):
        args = parse_mirror_args(
            '/leech https://example.com/file -n Pushpaka Vimanam',
            defaults(),
        )
        self.assertEqual(args["link"], "https://example.com/file")
        self.assertEqual(args["-n"], "Pushpaka Vimanam")

    def test_flag_without_value_keeps_url_positional(self):
        args = parse_mirror_args(
            "/leech -z -ud -1002575745911 https://example.com/file",
            defaults(),
        )
        self.assertTrue(args["-z"] if "-z" in args else False)
        self.assertEqual(args["link"], "https://example.com/file")


if __name__ == "__main__":
    unittest.main()
