"""Offline regression tests for compatibility-report RAM inference."""
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("compatibility_report", HERE / "compatibility_report.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def fixture(rows):
    return MODULE.START + "\n\n" + "\n".join(rows) + "\n\n" + MODULE.END + "\n"


def issue(model, ram, result="Ran successfully", number=42):
    data = {
        "Raspberry Pi model": model, "RAM capacity": ram,
        "Operating system": "Raspberry Pi OS", "PIWOS version or commit": "abc1234",
        "Test result": result, "Test details": "Weather and radar worked",
        "Confirmation": MODULE.CONFIRM,
    }
    return {"title": "[Compatibility]: Test", "state": "OPEN", "number": number,
            "body": "\n\n".join(f"### {key}\n\n{value}" for key, value in data.items())}


class CompatibilityTests(unittest.TestCase):
    def test_higher_ram_only(self):
        original = fixture([
            "| Raspberry Pi 4 Model B (1 GB) | 1 GB | Likely |  |",
            "| Raspberry Pi 4 Model B (2 GB) | 2 GB | Likely |  |",
            "| Raspberry Pi 4 Model B (4 GB) | 4 GB | Likely | ✅ |",
            "| Raspberry Pi 4 Model B (8 GB) | 8 GB | Likely |  |",
            "| Raspberry Pi 5 | 1 / 2 / 4 / 8 / 16 GB | Likely |  |",
        ])
        report = issue("Raspberry Pi 4 Model B (2 GB)", "2 GB")
        state, result = MODULE.evaluate(report, original, apply=True)
        self.assertEqual(state, "updated")
        self.assertIn("| Raspberry Pi 4 Model B (2 GB) | 2 GB | Likely | ✅ |", result)
        self.assertIn("| Raspberry Pi 4 Model B (8 GB) | 8 GB | Likely; Very likely compatible — same model tested with lower RAM capacity |  |", result)
        self.assertIn("| Raspberry Pi 4 Model B (1 GB) | 1 GB | Likely |  |", result)
        self.assertIn("| Raspberry Pi 4 Model B (4 GB) | 4 GB | Likely | ✅ |", result)
        self.assertIn("| Raspberry Pi 5 | 1 / 2 / 4 / 8 / 16 GB | Likely |  |", result)
        self.assertEqual(MODULE.higher_ram_estimates(result), result)
        self.assertEqual(MODULE.evaluate(report, original, apply=False), ("eligible", original))
        self.assertEqual(MODULE.evaluate(issue("Raspberry Pi 4 Model B (2 GB)", "2 GB", "Failed to run"), original, apply=True), ("manual-review", original))

    def test_grouped_options_and_repeated_tests(self):
        original = fixture(["| Raspberry Pi 5 | 1 / 2 / 4 / 8 / 16 GB | Likely |  |"])
        _, first = MODULE.evaluate(issue("Raspberry Pi 5", "4 GB"), original, apply=True)
        self.assertIn("Higher-RAM options — very likely compatible; same model tested with lower RAM capacity", first)
        _, second = MODULE.evaluate(issue("Raspberry Pi 5", "8 GB", number=43), first, apply=True)
        self.assertIn("Higher-RAM options — very likely compatible; same model tested with lower RAM capacity", second)
        self.assertNotIn("same model tested with 4 GB", second)
        self.assertIn("✅ 4 GB [#42]", second)
        self.assertIn("8 GB [#43]", second)
        self.assertEqual(MODULE.higher_ram_estimates(second), second)
        note = "Higher-RAM options — very likely compatible; same model tested with lower RAM capacity"
        self.assertEqual(second.count(note), 1)
        state, third = MODULE.evaluate(issue("Raspberry Pi 5", "16 GB", number=44), second, apply=True)
        self.assertEqual(state, "updated")
        self.assertNotIn(note, third)
        self.assertEqual(MODULE.higher_ram_estimates(third), third)
        # Legacy capacity-specific notes must also be replaced, not duplicated.
        legacy = first.replace(note, "Higher-RAM options (8 GB, 16 GB) — very likely compatible; same model tested with 4 GB")
        self.assertEqual(MODULE.higher_ram_estimates(legacy), first)
        self.assertEqual(MODULE.higher_ram_estimates(first.replace(note, note + "; " + note)), first)


    def test_split_pi5_variants(self):
        original = fixture([
            "| Raspberry Pi 5 (1 GB) | 1 GB | Likely |  |",
            "| Raspberry Pi 5 (2 GB) | 2 GB | Likely |  |",
            "| Raspberry Pi 5 (4 GB) | 4 GB | Likely |  |",
            "| Raspberry Pi 5 (8 GB) | 8 GB | Likely |  |",
            "| Raspberry Pi 5 (16 GB) | 16 GB | Likely |  |",
        ])
        state, updated = MODULE.evaluate(issue("Raspberry Pi 5 (4 GB)", "4 GB"), original, apply=True)
        self.assertEqual(state, "updated")
        self.assertIn("| Raspberry Pi 5 (4 GB) | 4 GB | Likely | ✅ |", updated)
        for ram in (1, 2):
            self.assertIn(f"| Raspberry Pi 5 ({ram} GB) | {ram} GB | Likely |  |", updated)
        for ram in (8, 16):
            self.assertIn(f"| Raspberry Pi 5 ({ram} GB) | {ram} GB | Likely; Very likely compatible — same model tested with lower RAM capacity |  |", updated)
        self.assertEqual(MODULE.evaluate(issue("Raspberry Pi 5", "4 GB"), original, apply=True), (state, updated))
        with self.assertRaises(ValueError):
            MODULE.evaluate(issue("Raspberry Pi 5 (4 GB)", "8 GB"), original, apply=True)

    def test_split_remaining_ram_variants(self):
        groups = [["Raspberry Pi 1 Model B",["256 MB","512 MB"]],["Raspberry Pi 1 Model A+",["256 MB","512 MB"]],["Raspberry Pi Compute Module 4 / 4 Lite",["1 GB","2 GB","4 GB","8 GB"]],["Raspberry Pi Compute Module 4S / 4S Lite",["1 GB","2 GB","4 GB","8 GB"]],["Raspberry Pi Compute Module 5 / 5 Lite",["2 GB","4 GB","8 GB","16 GB"]]]
        for model, capacities in groups:
            with self.subTest(model=model):
                original = fixture([
                    f"| {model} ({ram}) | {ram} | Likely |  |"
                    for ram in capacities
                ])
                ram = capacities[0]
                state, updated = MODULE.evaluate(issue(f"{model} ({ram})", ram), original, apply=True)
                self.assertEqual(state, "updated")
                checked = next(line for line in updated.splitlines() if line.startswith(f"| {model} ({ram}) |"))
                self.assertIn("✅", checked)
                for higher in capacities[1:]:
                    self.assertIn(f"| {model} ({higher}) | {higher} | Likely; Very likely compatible — same model tested with lower RAM capacity |  |", updated)
                self.assertEqual(MODULE.evaluate(issue(model, ram), original, apply=True), (state, updated))
                self.assertEqual(MODULE.higher_ram_estimates(updated), updated)
                with self.assertRaises(ValueError):
                    MODULE.evaluate(issue(f"{model} ({ram})", capacities[-1]), original, apply=True)

    def test_readme_collapsible_model_tables(self):
        readme = (HERE.parent.parent / "README.md").read_text(encoding="utf-8")
        section = readme.split(MODULE.START, 1)[1].split(MODULE.END, 1)[0]
        self.assertIn("<summary><strong>Raspberry Pi 5</strong></summary>", section)
        self.assertEqual(section.count("<details>"), section.count("</details>"))
        self.assertIn("<table>\n<thead>", section)
        self.assertIn("</tbody>\n</table>", section)
        self.assertEqual(section.count("<tr><td>\n<details>"), section.count("<details>"))
        self.assertEqual(section.count("</details>\n</td></tr>"), section.count("</details>"))

        self.assertEqual(MODULE.higher_ram_estimates(section), section)
        model = "Raspberry Pi 5 (2 GB)"
        state, revised = MODULE.evaluate(issue(model, "2 GB"), readme, apply=True)
        # The live table may already contain an approved successful test.
        self.assertIn(state, ("updated", "already-tested"))
        self.assertEqual(revised.count("<details>"), readme.count("<details>"))
        self.assertEqual(revised.count("</details>"), readme.count("</details>"))
        self.assertIn("| Raspberry Pi 5 (2 GB) | 2 GB |", revised)
        row = next(line for line in revised.splitlines() if line.startswith("| Raspberry Pi 5 (2 GB) |"))
        self.assertIn("✅", row.split("|")[-2])
        self.assertIn("<summary><strong>Raspberry Pi 5</strong></summary>", revised)
        # Preserve the result for every other model and leave the README on disk unchanged.
        self.assertEqual(
            [line for line in readme.splitlines() if line.startswith("| Raspberry Pi 4 Model B")],
            [line for line in revised.splitlines() if line.startswith("| Raspberry Pi 4 Model B")],
        )

    def test_no_cross_model_inference(self):
        original = fixture([
            "| Raspberry Pi 1 Model B | 256 / 512 MB | Possibly |  |",
            "| Raspberry Pi 1 Model B+ | 512 MB | Possibly |  |",
        ])
        _, result = MODULE.evaluate(issue("Raspberry Pi 1 Model B", "256 MB"), original, apply=True)
        self.assertIn("Higher-RAM options — very likely compatible; same model tested with lower RAM capacity", result)
        self.assertIn("| Raspberry Pi 1 Model B+ | 512 MB | Possibly |  |", result)


if __name__ == "__main__":
    unittest.main()
