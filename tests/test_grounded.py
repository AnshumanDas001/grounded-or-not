import json
from pathlib import Path
import subprocess
import sys
import unittest

from grounded import check, segments


ROOT = Path(__file__).resolve().parents[1]


class CheckerTests(unittest.TestCase):
    def test_authored_examples(self):
        cases = json.loads((ROOT / "examples/cases.json").read_text())
        for case in cases:
            with self.subTest(case=case["name"]):
                result = check(case["reference"], case["answer"])
                self.assertEqual([c["verdict"] for c in result["claims"]], case["expected"])
                self.assertEqual(result["overall"], case["overall"])

    def test_high_overlap_does_not_establish_support(self):
        cases = [
            ("Unopened items can be returned within 30 days.", "Items can be returned within 30 days."),
            ("You may receive a refund.", "You will receive a refund."),
            ("Refunds arrive within 30 days.", "Refunds arrive within 10 days."),
            ("Alice pays Bob.", "Bob pays Alice."),
            ("Returns are free if the item is damaged.", "Returns are free."),
            ("Refunds cost $5.", "Refunds cost €5."),
            ("A receipt is required.", "A receipt is required and refunds are instant."),
            ("Refunds are issued.", "Refunds are always issued."),
        ]
        for reference, answer in cases:
            with self.subTest(answer=answer):
                self.assertEqual(check(reference, answer)["claims"][0]["verdict"], "not_supported")

    def test_contractions_case_and_unicode(self):
        self.assertEqual(check("You cannot return opened items.", "YOU CAN’T return opened items!")["overall"], "supported")

    def test_reference_conflict_is_not_silently_accepted(self):
        result = check("A receipt is required. A receipt is not required.", "A receipt is required.")
        self.assertEqual(result["overall"], "not_supported")
        self.assertEqual(len(result["claims"][0]["evidence"]), 2)

    def test_offsets_point_to_original_text(self):
        reference = "• Shipping costs exactly $5.50.\n  A receipt is required."
        answer = "  Shipping costs exactly $5.50; A receipt is required!"
        result = check(reference, answer)
        self.assertEqual(result["overall"], "supported")
        self.assertEqual(len(result["claims"]), 2)
        for claim in result["claims"]:
            self.assertEqual(answer[claim["start"]:claim["end"]], claim["claim"])
            for evidence in claim["evidence"]:
                self.assertEqual(reference[evidence["start"]:evidence["end"]], evidence["text"])

    def test_safe_negation_scope(self):
        for reference, answer in [
            ("Not all items are refundable.", "All items are refundable."),
            ("Returns are free if shipping is not delayed.", "Returns are free if shipping is delayed."),
        ]:
            self.assertEqual(check(reference, answer)["overall"], "not_supported")

    def test_no_evidence_is_invented(self):
        result = check("A receipt is required.", "Jupiter has many moons.")
        self.assertEqual(result["claims"][0]["evidence"], [])

    def test_paraphrase_abstains_documented_limitation(self):
        self.assertEqual(check("A receipt is required.", "You must provide proof of purchase.")["overall"], "not_supported")

    def test_empty_inputs_are_errors(self):
        for reference, answer in [("", "Hello"), ("Policy", " \n "), ("...", "Hello")]:
            with self.subTest(reference=reference, answer=answer), self.assertRaises(ValueError):
                check(reference, answer)

    def test_decimal_not_split(self):
        self.assertEqual([s.text for s in segments("Fee is $5.50. Receipt required.")], ["Fee is $5.50", "Receipt required"])


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "grounded.py"), *args], capture_output=True, text=True, cwd=ROOT.parent)

    def test_demo_from_another_directory(self):
        run = self.run_cli("--demo")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(len(json.loads(run.stdout)), 5)

    def test_file_input(self):
        run = self.run_cli("--reference", str(ROOT / "examples/policy.txt"), "--answer", str(ROOT / "examples/answer.txt"))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["overall"], "mixed")

    def test_missing_file_and_invalid_arguments(self):
        for args in [("--reference", "missing.txt", "--answer", "missing.txt"), (), ("--demo", "--answer", "x")]:
            with self.subTest(args=args):
                run = self.run_cli(*args)
                self.assertEqual(run.returncode, 2)
                self.assertNotIn("Traceback", run.stderr)


if __name__ == "__main__":
    unittest.main()
