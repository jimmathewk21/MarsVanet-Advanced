"""Offline dataset reproducibility, label semantics and validation failures."""
import csv
from dataclasses import replace
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from research.experiments.dataset import (
    DatasetSpec, FEATURE_COLUMNS, KEYS, PREDICTORS, canonical, file_hash, label_for, read_json,
)
from research.experiments.export_features import export_dataset
from research.experiments.validate_dataset import validate_dataset


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        cls.spec = DatasetSpec(seed=14, duration=10)
        cls.original = cls.root / "original"
        export_dataset(cls.spec, cls.original)

    def _modified(self, folder, name, change):
        path = self.root / folder
        shutil.copytree(self.original, path)
        file = path / name
        change(file)
        if name != "manifest.json":
            m = path / "manifest.json"
            manifest = read_json(m.read_text(encoding="utf-8"))
            manifest["artifact_sha256"][name] = file_hash(file)
            m.write_text(canonical(manifest), encoding="utf-8")
        return path

    def test_repeatable_exports_exact_allowlist_and_overwrite_guard(self):
        second = self.root / "repeated"
        export_dataset(replace(self.spec, duration=10.0, sample_every=5.0), second)
        for file in self.original.iterdir():
            self.assertEqual(file.read_bytes(), (second / file.name).read_bytes(), file.name)
        result = validate_dataset(second)
        self.assertEqual(result["records"], 24)
        self.assertEqual(result["predictive_features"], 5)
        self.assertEqual(result["labels"], {"attack": 0, "benign": 24, "mixed": 0})
        with (second / "features.csv").open(encoding="utf-8", newline="") as stream:
            header = next(csv.reader(stream))
            self.assertEqual(header, list(FEATURE_COLUMNS))
        self.assertEqual(set(FEATURE_COLUMNS)-set(KEYS),
                         {column for name in PREDICTORS for column in (name, name+"_missing")})
        with self.assertRaises(FileExistsError):
            export_dataset(self.spec, second)

    def test_attack_boundaries_and_unrelated_vehicle_labels(self):
        spec = DatasetSpec(scenario="combined", duration=20, attack_start=5, attack_end=10)
        self.assertEqual([label_for(spec, "V07", t)["exposure"] for t in (50, 100, 150)],
                         ["benign", "attack", "benign"])
        shifted = replace(spec, attack_start=4, attack_end=8)
        for t, exposure in ((50, "1.0"), (100, "3.0")):
            row = label_for(shifted, "V07", t)
            self.assertEqual((row["exposure"], row["attack_overlap_seconds"]), ("mixed", exposure))
            self.assertEqual(label_for(shifted, "V01", t)["exposure"], "benign")

    def test_frozen_training_prefix_and_join_integrity(self):
        out = self.root / "frozen"
        spec = DatasetSpec(scenario="combined", duration=55, attack_start=32,
                           attack_end=48, fit_until=30)
        manifest = export_dataset(spec, out)
        result = validate_dataset(out)
        self.assertEqual(result["records"], 60)
        self.assertEqual(result["labels"], {"attack": 2, "benign": 56, "mixed": 2})
        reference = read_json((out / "reference.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["frozen_reference"]["sha256"], file_hash(out / "reference.json"))
        self.assertTrue(reference["references"])
        with (out / "evidence.jsonl").open(encoding="utf-8") as stream:
            rows = [read_json(line)["evidence"] for line in stream]
        self.assertTrue(all(row["window_start"] >= 30-1e-7 for row in rows))
        self.assertTrue(all(row["baseline"]["version"].endswith(":frozen") for row in rows))
        with self.assertRaisesRegex(ValueError, "fit cutoff"):
            replace(spec, attack_start=29)
        with self.assertRaisesRegex(ValueError, "positive multiple"):
            replace(spec, sample_every=7)

    def test_validator_rejects_prohibited_columns_duplicates_and_nans(self):
        def modify_csv(file, operation):
            rows = list(csv.reader(file.read_text(encoding="utf-8").splitlines()))
            operation(rows)
            with file.open("w", encoding="utf-8", newline="") as stream:
                csv.writer(stream).writerows(rows)

        cases = (
            ("extra", lambda rows: rows[0].append("scenario"), "prohibited predictive field"),
            ("duplicate", lambda rows: rows.__setitem__(2, rows[1]), "misaligned feature record"),
            ("nan", lambda rows: rows[1].__setitem__(5, "NaN"), "feature value or missingness"),
            ("missing_flag", lambda rows: rows[1].__setitem__(6, "1"), "feature value or missingness"),
        )
        for folder, operation, message in cases:
            with self.subTest(folder=folder):
                path = self._modified(folder, "features.csv", lambda f: modify_csv(f, operation))
                with self.assertRaisesRegex(ValueError, message):
                    validate_dataset(path)

    def test_validator_rejects_misaligned_labels_and_manifest_metadata(self):
        def label(file):
            rows = file.read_text(encoding="utf-8").splitlines()
            rows[1] = rows[1].replace(",benign,", ",attack,")
            file.write_text("\n".join(rows) + "\n", encoding="utf-8")

        path = self._modified("wronglabel", "labels.csv", label)
        with self.assertRaisesRegex(ValueError, "Label join or attack exposure"):
            validate_dataset(path)

        for field, value, message in (
            ("predictive_features", {"outgoing_pps": "Mbps"}, "feature units"),
            ("dataset_schema", "unknown", "schema version"),
            ("record_counts", {"features": 2}, "record or label counts"),
        ):
            with self.subTest(field=field):
                def manifest(file):
                    m = read_json(file.read_text(encoding="utf-8"))
                    m[field] = value
                    file.write_text(canonical(m), encoding="utf-8")

                path = self._modified(field, "manifest.json", manifest)
                with self.assertRaisesRegex(ValueError, message):
                    validate_dataset(path)

    def test_validator_rejects_nonfinite_evidence_after_rehash(self):
        def mutate(file):
            lines = file.read_text(encoding="utf-8").splitlines()
            lines[0] = lines[0].replace('"observed_seconds":', '"nonfinite":NaN,"observed_seconds":', 1)
            file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        path = self._modified("nonfinite", "evidence.jsonl", mutate)
        with self.assertRaisesRegex(ValueError, "Non-finite JSON"):
            validate_dataset(path)
