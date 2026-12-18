import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from fastapi.testclient import TestClient

from backend import config, database, documentation
from backend.main import app
from backend.schemas import AnalysisResult, Component, DetectionFlag, Relationship
from backend.validation import apply_validation_rules


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


class BasicAPITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_home_endpoint(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "running")

    def test_rejects_invalid_file(self):
        response = self.client.post(
            "/analyze",
            files={"file": ("not_image.txt", b"hello", "text/plain")},
            data={"prompt_type": "complete"},
        )
        self.assertEqual(response.status_code, 415)

    def test_rejects_unknown_prompt(self):
        response = self.client.post(
            "/analyze",
            files={"file": ("not_image.txt", b"hello", "text/plain")},
            data={"prompt_type": "unknown"},
        )
        self.assertEqual(response.status_code, 400)


class ConfidenceAndValidationTests(unittest.TestCase):
    def test_flags_unreadable_uncertain_missing_and_incorrect(self):
        raw = AnalysisResult(
            image_type="Flowchart",
            description="Sample with errors",
            components=[
                Component(id="n1", label="[unreadable]", type="process", confidence="high"),
                Component(id="n2", label="Validate", type="decision", confidence="low"),
                Component(id="n3", label="Orphan step", type="process", confidence="high"),
            ],
            relationships=[
                Relationship(source="n1", target="n2", type="unknown", confidence="low"),
                Relationship(source="n2", target="n_missing", type="directed", confidence="medium"),
            ],
        )
        validated = apply_validation_rules(raw)
        categories = {f.category for f in validated.flags}
        self.assertIn("unreadable_text", categories)
        self.assertIn("uncertain_arrow", categories)
        self.assertIn("missing_connection", categories)
        self.assertIn("potentially_incorrect", categories)
        self.assertIn("not a calibrated probability", validated.confidence_disclaimer.lower())

        # n1 is unreadable yet high confidence -> flagged as potentially_incorrect
        self.assertTrue(
            any(
                f.category == "potentially_incorrect" and f.target_id == "n1" and f.source == "validation"
                for f in validated.flags
            )
        )
        # n3 has no relationships -> flagged as missing_connection
        self.assertTrue(
            any(
                f.category == "missing_connection" and f.target_id == "n3"
                for f in validated.flags
            )
        )

    def test_all_high_confidence_with_uncertainties_flagged(self):
        raw = AnalysisResult(
            image_type="Architecture",
            description="All high despite uncertainty",
            components=[
                Component(id="a", label="Client", type="client", confidence="high"),
                Component(id="b", label="Server", type="server", confidence="high"),
            ],
            relationships=[
                Relationship(source="a", target="b", type="directed", confidence="high"),
            ],
            uncertainties=["Arrow label is faint"],
        )
        validated = apply_validation_rules(raw)
        self.assertTrue(
            any(f.category == "potentially_incorrect" and f.source == "validation" for f in validated.flags)
        )

    def test_detection_flag_normalizes_category_aliases(self):
        flag = DetectionFlag(category="unclear_arrow", severity="HIGH", message="Direction ambiguous")
        self.assertEqual(flag.category, "uncertain_arrow")
        self.assertEqual(flag.severity, "high")


class VerificationWorkflowTests(unittest.TestCase):
    def test_analyze_and_human_verification_persistence(self):
        mocked_result = apply_validation_rules(
            AnalysisResult(
                image_type="Flowchart",
                description="Mocked test diagram",
                components=[
                    Component(id="c1", label="[unreadable]", type="process", confidence="low"),
                    Component(id="c2", label="End", type="terminator", confidence="high"),
                ],
                relationships=[
                    Relationship(source="c1", target="c2", type="directed", confidence="medium"),
                ],
            )
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "test.db")
            out_dir = str(Path(tmpdir) / "outputs")
            with (
                patch.object(database, "DATABASE_PATH", db_path),
                patch.object(documentation, "OUTPUT_DIR", out_dir),
                patch.object(config, "OUTPUT_DIR", out_dir),
                patch("backend.main.OUTPUT_DIR", out_dir),
                patch("backend.main.analyze_image", return_value=mocked_result),
            ):
                database.init_db()
                client = TestClient(app)

                resp = client.post(
                    "/analyze",
                    files={"file": ("sample.png", _make_png_bytes(), "image/png")},
                    data={"prompt_type": "complete"},
                )
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                analysis_id = body["analysis_id"]
                self.assertEqual(body["verification"]["status"], "pending")
                self.assertTrue(len(body["analysis"]["flags"]) >= 2)

                verify_resp = client.post(
                    f"/analyses/{analysis_id}/verify",
                    json={
                        "status": "verified",
                        "notes": "Verified c1 reads 'Login' in original diagram.",
                        "checked_flags": ["c1 unreadable_text"],
                    },
                )
                self.assertEqual(verify_resp.status_code, 200)
                vdata = verify_resp.json()["verification"]
                self.assertEqual(vdata["status"], "verified")
                self.assertEqual(vdata["notes"], "Verified c1 reads 'Login' in original diagram.")
                self.assertIsNotNone(vdata["verified_at"])

                get_resp = client.get(f"/analyses/{analysis_id}")
                self.assertEqual(get_resp.status_code, 200)
                self.assertEqual(get_resp.json()["verification"]["status"], "verified")

                md_text = Path(out_dir, f"analysis_{analysis_id}.md").read_text(encoding="utf-8")
                self.assertIn("Confidence & Error Detection", md_text)
                self.assertIn("Human Verification", md_text)
                self.assertIn("Verified c1 reads 'Login' in original diagram.", md_text)


if __name__ == "__main__":
    unittest.main()
