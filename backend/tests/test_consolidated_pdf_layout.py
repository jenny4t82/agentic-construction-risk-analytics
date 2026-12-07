"""Pure PDF layout regression tests: no application startup, network or database."""
import copy
from io import BytesIO
import json
from pathlib import Path
import unittest

from PIL import Image
from pypdf import PdfReader

from backend.app.consolidated_report_pdf import render_consolidated_report_pdf, _money, _original, _effective, _applicability
from backend.app.reporting_agent import ConsolidatedReport


def scenario():
    """Extend the existing synthetic contract fixture, never persistent records."""
    path = Path(__file__).resolve().parents[2] / "frontend/tests/fixtures/consolidated-report.json"
    data = json.loads(path.read_text(encoding="utf-8"))["incident"]
    template = copy.deepcopy(data["compliance"]["checks"][0])
    data["compliance"]["checks"] = []
    for index in range(1, 13):
        check = copy.deepcopy(template)
        check.update(rule_id=f"C{index:03}", result_id=index, reviews=[],
                     original_result="Needs Review", original_automated_outcome="UNCERTAIN",
                     effective_outcome="UNCERTAIN", compliance_status="Needs verification",
                     applicability_state="Unverified", interpretation_supported=True)
        data["compliance"]["checks"].append(check)
    mask = data["compliance"]["checks"][3]
    mask.update(original_automated_outcome="NON_COMPLIANT", original_result="Violation",
                effective_outcome="COMPLIANT", compliance_status="Compliant", applicability_state="Applicable")
    mask["reviews"] = [{"review_id": 1, "reviewer_user_id": "DO-NOT-PRINT-REVIEWER",
                        "decision": "more_evidence", "review_kind": "positive_inspection",
                        "inspection_result": "confirmed_present", "note": "Fictional disputed mask inspection."}]
    data["compliance"]["checks"][4].update(original_result="Not Applicable", original_automated_outcome=None,
                                            compliance_status="Not checked", applicability_state="Non-applicable")
    data["compliance"]["checks"][5].update(original_automated_outcome=None, compliance_status="Not checked")
    data["insurance"]["financials"].update(
        currency="INR", basis="hypothetical", known_subtotal="1340.00", total_exposure="1340.00",
        completeness="complete", missing_components=[], components=[
            {"name": name, "amount": value} for name, value in [
                ("medical", "1250.25"), ("property_damage", "80.10"),
                ("business_interruption", "0.00"), ("other", "9.65"),
            ]])
    data["associated_insurance"] = []
    data["safety"]["findings"][0]["detector_name"] = "synthetic-scenario"
    data["evidence"]["items"] = [
        {"observation_id": data["identity"]["observation_id"], "variant": variant,
         "availability": "available", "sha256": character * 64, "byte_count": 1234}
        for variant, character in [("original", "a"), ("annotated", "b")]
    ]
    return ConsolidatedReport.model_validate(data)


def evidence():
    images = []
    for variant, color in [("original", "#DEE8E0"), ("annotated", "#79AAAA")]:
        output = BytesIO()
        Image.new("RGB", (640, 320), color).save(output, format="PNG")
        images.append((variant, output.getvalue()))
    return images


class ConsolidatedPDFLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = scenario()
        cls.content = render_consolidated_report_pdf(cls.report, evidence())
        cls.reader = PdfReader(BytesIO(cls.content))
        cls.text = "\n".join(page.extract_text() for page in cls.reader.pages)

    def test_openable_sections_catalogue_and_page_footers(self):
        self.assertTrue(self.content.startswith(b"%PDF-"))
        self.assertLessEqual(len(self.reader.pages), 6)
        for section in ["Consolidated Observation Report", "Safety findings and Site Risk",
                        "Compliance evaluation and reviews", "Insurance information",
                        "Source provenance and limitations", "Evidence appendix"]:
            self.assertIn(section, self.text)
        for index in range(1, 13):
            self.assertIn(f"C{index:03}", self.text)
        for index, page in enumerate(self.reader.pages, 1):
            self.assertIn(f"Page {index} of {len(self.reader.pages)}", page.extract_text())
            self.assertGreater(len(page.extract_text().strip()), 80)

    def test_original_effective_and_applicability_stay_separate(self):
        checks = self.report.compliance.checks
        self.assertEqual((_original(checks[3]), _effective(checks[3])), ("Non-compliant", "Compliant"))
        self.assertEqual((_original(checks[4]), _effective(checks[4]), _applicability(checks[4])),
                         ("Not checked", "Not checked", "Not applicable"))
        self.assertEqual(_original(checks[5]), "Not checked")
        legacy = checks[0].model_copy(update={"interpretation_supported": False, "original_result": "Pass"})
        self.assertEqual(_original(legacy), "Saved legacy: Pass")
        self.assertEqual(_effective(legacy), "Not recorded (legacy)")
        self.assertIn("Original: Non-compliant. Effective: Compliant.", self.text)
        self.assertIn("original finding and evaluation remain unchanged", self.text)

    def test_decimal_precision_zero_and_unknown_are_not_conflated(self):
        for amount in ["1,250.25", "80.10", "0.00", "9.65", "1,340.00"]:
            self.assertIn("\u20b9" + amount, self.text)
        self.assertIn("Hypothetical cost subtotal", self.text)
        self.assertIn("not verified losses", self.text)
        self.assertEqual(_money(None, "INR"), "Not recorded")
        self.assertEqual(_money("0", "INR"), "\u20b90.00")
        self.assertEqual(_money("1.0001", "INR"), "\u20b91.0001")

    def test_no_internal_ids_json_dumps_or_pdf_actions(self):
        for forbidden in [self.report.generated_by_user_id, str(self.report.generation_id),
                          str(self.report.insurance.assessment_id),
                          str(self.report.compliance.evaluation_id),
                          "DO-NOT-PRINT-REVIEWER", "Unavailable / not supplied", "no records supplied",
                          "reviewer_user_id", "{\"", "'/", "No records supplied"]:
            self.assertNotIn(forbidden, self.text)
        self.assertNotIn("/AA", self.reader.trailer["/Root"])
        self.assertNotIn("/Names", self.reader.trailer["/Root"])
        self.assertTrue(all(not page.get("/Annots") for page in self.reader.pages))

    def test_both_landscape_images_share_appendix_and_keep_aspect_ratio(self):
        page = self.reader.pages[-1]
        self.assertIn("Original evidence", page.extract_text())
        self.assertIn("Annotated evidence", page.extract_text())
        self.assertEqual(len(page.images), 2)
        self.assertTrue(all(image.image.size == (640, 320) for image in page.images))
        from pypdf.generic import ContentStream
        operations = ContentStream(page.get_contents(), self.reader).operations
        matrices = []
        matrix = None
        for operands, operator in operations:
            if operator == b"cm":
                matrix = operands
            if operator == b"Do":
                matrices.append(matrix)
        self.assertEqual(len(matrices), 2)
        for matrix in matrices:
            self.assertAlmostEqual(abs(float(matrix[0]) / float(matrix[3])), 2, places=4)
        self.assertIn("SHA-256", page.extract_text())

    def test_conditional_insurance_and_no_input_mutation(self):
        report = self.report.model_copy(deep=True)
        report.insurance.availability = "not_included"
        report.associated_insurance = []
        before = report.model_dump_json()
        content = render_consolidated_report_pdf(report)
        text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)
        self.assertNotIn("Insurance information", text)
        self.assertEqual(report.model_dump_json(), before)

    def test_long_table_repeats_headers_and_long_notes_wrap(self):
        report = self.report.model_copy(deep=True)
        report.compliance.checks = [report.compliance.checks[0].model_copy(update={"rule_id": f"RULE-{i:03}"}) for i in range(80)]
        report.limitations.append("Long audit note: " + "long-reference-" * 120 + " END-OF-NOTE")
        reader = PdfReader(BytesIO(render_consolidated_report_pdf(report)))
        table_pages = [page.extract_text() for page in reader.pages if "RULE-" in page.extract_text()]
        self.assertGreater(len(table_pages), 1)
        self.assertTrue(all("Applicability" in text for text in table_pages))
        self.assertRegex("\n".join(table_pages), r"RULE-07\s*9")
        self.assertIn("END-OF-NOTE", "\n".join(page.extract_text() for page in reader.pages))

    def test_raster_pages_have_content_within_page_bounds(self):
        try:
            import pypdfium2
        except ImportError:
            self.skipTest("Optional local PDF rasterizer is not installed")
        document = pypdfium2.PdfDocument(self.content)
        for page in document:
            text = page.get_textpage()
            width, height = page.get_size()
            for index in range(text.count_chars()):
                left, bottom, right, top = text.get_charbox(index)
                self.assertGreaterEqual(left, 0)
                self.assertGreaterEqual(bottom, 0)
                self.assertLessEqual(right, width)
                self.assertLessEqual(top, height)
            bitmap = page.render(scale=1)
            self.assertLess(bitmap.to_pil().convert("L").getextrema()[0], 80)


if __name__ == "__main__":
    unittest.main()
