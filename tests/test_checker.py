import csv
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError

from d2d import Checker
from d2d.engine import DEMO
from d2d.prepare import prepare


class ExampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = Checker.demo()
        cls.note = (DEMO / "note.txt").read_text()

    def test_full_example(self):
        result = self.checker.check(self.note)
        self.assertEqual(result["drugs"], ["Aspirin", "Lisinopril", "Metformin", "Warfarin"])
        self.assertEqual(result["pairs_checked"], 6)
        self.assertEqual([r["drugs"] for r in result["interactions"]], [["Aspirin", "Warfarin"]])
        self.assertEqual([m["edits"] for m in result["mentions"]], [1, 0, 0, 1])
        for mention in result["mentions"]:
            self.assertEqual(self.note[mention["start"] : mention["end"]], mention["mention"])

    def test_presentation_abbreviation_is_exact_only(self):
        result = self.checker.check("Home meds: Coumadn, ASA, Glucophage, lisinpril.")
        self.assertEqual(result["drugs"], self.checker.check(self.note)["drugs"])
        self.assertEqual(result["mentions"][1]["source"], "abbreviation")
        self.assertEqual(self.checker.check("asa ASB")["drugs"], [])

    def test_exact_only(self):
        result = self.checker.check(self.note, max_edits=0)
        self.assertEqual(result["drugs"], ["Aspirin", "Metformin"])
        self.assertEqual(result["pairs_checked"], 1)
        self.assertEqual(result["interactions"], [])

    def test_repeated_brand_generic_one_drug(self):
        result = self.checker.check("warfarin COUMADIN warfarin")
        self.assertEqual(len(result["mentions"]), 3)
        self.assertEqual(result["drugs"], ["Warfarin"])
        self.assertEqual(result["pairs_checked"], 0)

    def test_empty_and_thresholds(self):
        for text in ("", "123", "xspirin", "aspir", "asp"):
            self.assertEqual(self.checker.check(text)["drugs"], [])
        with self.assertRaises(ValueError):
            self.checker.check("aspirin", max_edits=-1)

    def test_command_line_exports(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "output.csv"
            cmd = [sys.executable, "-m", "d2d", "demo", "--csv", str(path), "--json"]
            result = subprocess.run(cmd, check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout)["pairs_checked"], 6)
            with path.open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 4)
            self.assertNotEqual(subprocess.run(cmd, check=False, capture_output=True).returncode, 0)


class TableTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.words = self.root / "words.txt"
        self.words.write_text("alpha\nalphe\n")
        self.vocab = self.root / "all_drugs.csv"
        self.pairs = self.root / "interaction_data.csv"
        self.vocab.write_text(
            "checked_name,source_type,final_name\n"
            "alpha,alias,Wrong\nalpha,unique,Alpha\nalphi,unique,Alphi\n"
            "bravo,unique,Bravo\nabc,alias,Alpha\n"
        )
        self.pairs.write_text(
            "Drug Name,Interacting Drug Name,Interaction Description,Severity\n"
            "Bravo,alpha,Evidence,Test\nAlpha,BRAVO,Evidence,Test\nAlpha,Bravo,,\n"
        )

    def check(self, text, **kwargs):
        return Checker(self.vocab, self.pairs, self.words).check(text, **kwargs)

    def test_priority_dictionary_and_short_names(self):
        self.assertEqual(self.check("alpha alphe")["drugs"], ["Alpha"])
        self.assertEqual(self.check("abc")["drugs"], [])
        self.assertEqual(self.check("abc", min_length=3)["drugs"], ["Alpha"])

    def test_ambiguous_fuzzy(self):
        r = self.check("alpho bravo")
        self.assertEqual(r["ambiguous"][0]["candidates"], ["Alpha", "Alphi"])
        self.assertEqual(r["drugs"], ["Bravo"])
        self.assertEqual(r["pairs_checked"], 0)

    def test_ambiguous_exact(self):
        with self.vocab.open("a") as stream:
            stream.write("abc,alias,Bravo\n")
        self.assertEqual(
            self.check("abc", min_length=3)["ambiguous"][0]["candidates"], ["Alpha", "Bravo"]
        )

    def test_reverse_duplicates_severity_and_blank_evidence(self):
        r = self.check("alpha bravo")
        self.assertEqual(
            r["interactions"][0]["records"],
            [{"description": "Evidence", "severity": "Test"}, {"description": "", "severity": ""}],
        )

    def test_invalid_csv(self):
        self.vocab.write_text("bad_header\n")
        with self.assertRaisesRegex(ValueError, "missing columns"):
            self.check("alpha")

    def test_malformed_rows(self):
        with self.pairs.open("a") as stream:
            stream.write("alpha,bravo\n")
        with self.assertRaisesRegex(ValueError, "inconsistent column count"):
            self.check("alpha")

    def test_xml_roundtrip(self):
        xml, output = self.root / "source.xml", self.root / "tables"
        xml.write_text("""<drugbank xmlns="urn:test"><drug><name>Alpha</name>
          <drugbank-id primary="true">A</drugbank-id>
          <synonyms><synonym language="english">Alias</synonym></synonyms>
          <drug-interactions><drug-interaction><name>Bravo</name><description>Test</description>
          </drug-interaction></drug-interactions></drug><drug><name>Bravo</name></drug></drugbank>""")
        self.assertEqual(prepare(xml, output), (2, 1))
        checker = Checker(output / self.vocab.name, output / self.pairs.name, self.words)
        self.assertEqual(
            checker.check("Alias Bravo")["interactions"][0]["drugs"], ["Alpha", "Bravo"]
        )
        with self.assertRaisesRegex(ValueError, "already exists"):
            prepare(xml, output)

    def test_failed_xml_leaves_no_partial_tables(self):
        xml, output = self.root / "source.xml", self.root / "tables"
        xml.write_text("<drugbank><drug><name>Alpha</name></drug>")
        with self.assertRaises(ParseError):
            prepare(xml, output)
        self.assertFalse(output.exists())
