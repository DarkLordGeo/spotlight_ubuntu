"""Run: python3 -m unittest discover -s tests   (no display needed)"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from glance import calc, files  # noqa: E402
from glance.fuzzy import score  # noqa: E402


class CalcTest(unittest.TestCase):
    def test_math(self):
        cases = {"2+2": "4", "sqrt(144)*2^3": "96", "10/4": "2.5", "2(3+4)": "14", "-3 * -3": "9",
                 "pi*2": "6.28318530718", "factorial(5)": "120", "1/3": "0.333333333333", "2^10=": "1024"}
        for expr, want in cases.items():
            self.assertEqual(calc.evaluate(expr), want, expr)

    def test_not_math(self):
        for q in ("firefox", "42", "", "1/0", "__import__('os')", "9**99999", "open('x')", "a+b"):
            self.assertIsNone(calc.evaluate(q), q)


class FuzzyTest(unittest.TestCase):
    def test_ranking(self):
        self.assertGreater(score("fire", "Firefox"), score("fire", "Bonfire Tool"))
        self.assertGreater(score("vsc", "Visual Studio Code"), 0)
        self.assertGreater(score("term", "Terminal"), score("term", "Determinant"))
        self.assertEqual(score("xyz", "Firefox"), 0)
        self.assertGreater(score("motorhead", "Motörhead"), 90)


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        os.makedirs(f"{root}/Projects/alpha/node_modules/junk")
        os.makedirs(f"{root}/.hidden")
        for p in ("Projects/report.pdf", "Projects/alpha/project-notes.md", ".hidden/project.txt",
                  "Projects/alpha/node_modules/junk/project.js"):
            open(f"{root}/{p}", "w").close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_index(self):
        idx = files.FileIndex(self.tmp.name)
        idx._building = True
        idx._build()
        names = [os.path.basename(p) for p, _ in idx.search("proj", 10)]
        self.assertEqual(names[0], "Projects")
        self.assertIn("project-notes.md", names)
        self.assertNotIn("project.txt", names)  # hidden skipped
        self.assertNotIn("project.js", names)  # node_modules skipped

    def test_browse(self):
        out = files.browse(self.tmp.name + "/Projects/")
        self.assertEqual([os.path.basename(p) for p, _ in out], ["alpha", "report.pdf"])
        self.assertEqual(len(files.browse(self.tmp.name + "/Projects/rep")), 1)


class SettingsTest(unittest.TestCase):
    def test_clamp_and_load(self):
        from glance import settings as mod
        with tempfile.TemporaryDirectory() as d:
            mod.PATH = __import__("pathlib").Path(d) / "settings.json"
            mod.PATH.write_text('{"opacity": 5, "y": 25, "width": "900", "bogus": 1}')
            s = mod.Settings()
            self.assertEqual((s["opacity"], s["y"], s["width"]), (1.0, 25.0, 900))
            s.set("dim", 0.3)
            s.save()
            self.assertIn("rgba(0, 0, 0, 0.30)", mod.Settings().css())


if __name__ == "__main__":
    unittest.main()
