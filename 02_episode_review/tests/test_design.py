"""Source-level guardrails for the documented workbench design system."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "02_episode_review" / "episode_review" / "static"


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.headings = []
        self.labels = []
        self.textareas = []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        if tag == "label" and "for" in attributes:
            self.labels.append(attributes["for"])
        if tag == "textarea":
            self.textareas.append(attributes)


class DesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (STATIC / "index.html").read_text(encoding="utf-8")
        cls.css = (STATIC / "styles.css").read_text(encoding="utf-8")
        cls.js = (STATIC / "app.js").read_text(encoding="utf-8")
        cls.design = (ROOT / "design.md").read_text(encoding="utf-8")
        cls.document = Document()
        cls.document.feed(cls.html)

    def test_white_surface_without_decorative_card_effects(self):
        self.assertIn("color-scheme: light", self.css)
        for effect in ("gradient(", "box-shadow", "backdrop-filter"):
            self.assertNotIn(effect, self.css)
        self.assertNotIn('class="panel ', self.html)
        self.assertNotIn("modal-card", self.html)

    def test_every_stylesheet_color_is_documented(self):
        for color in set(re.findall(r"#[0-9a-fA-F]{6}\b", self.css)):
            with self.subTest(color=color):
                self.assertIn(color.lower(), self.design.lower())
        self.assertIn("--overlay", self.design)

    def test_canvas_reuses_css_palette_instead_of_a_second_theme(self):
        self.assertIn("getComputedStyle(document.documentElement)", self.js)
        self.assertIn('themeValue("--paper")', self.js)
        self.assertIn('themeValue("--font-mono")', self.js)
        self.assertNotRegex(self.js, r"#[0-9a-fA-F]{6}\b")
        self.assertIn('$("trace-details").addEventListener("toggle"', self.js)
        self.assertIn("Episode time (s)", self.js)

    def test_semantic_heading_order_unique_ids_and_visible_field_labels(self):
        document = self.document
        self.assertEqual(document.headings.count(1), 1)
        self.assertEqual(len(document.ids), len(set(document.ids)))
        for previous, current in zip(document.headings, document.headings[1:]):
            self.assertLessEqual(current, previous + 1)
        for area in document.textareas:
            labelled = area.get("aria-labelledby") in document.ids or area["id"] in document.labels
            self.assertTrue(labelled, area["id"])
        self.assertIn('class="skip-link"', self.html)
        self.assertIn('aria-label="Workbench sections"', self.html)
        self.assertIn("aria-current=", self.js)

    def test_new_integrated_controls_remain_present(self):
        required = {
            "simulation-meta", "project-task-id", "project-instruction-id",
            "identity-note", "label-validity", "run-faults", "fault-config",
            "fault-summary", "download-faults", "reopen-export", "export-id-input",
            "download-reopen-manifest", "download-reopen-records", "harness-identity-note",
        }
        self.assertTrue(required.issubset(set(self.document.ids)))

    def test_signal_provenance_and_research_links_remain_explicit(self):
        required = {
            "trace-channel", "trace-semantics", "trace-values", "trace-interval",
            "data-contract-details", "contract-summary", "download-episode-bundle",
            "research-checks",
        }
        self.assertTrue(required.issubset(set(self.document.ids)))
        self.assertIn("not independently verified research-journal citations", self.html)
        self.assertIn("No image-space joint positions are inferred", self.html)
        self.assertIn("Signal meaning is not verified", self.js)
        self.assertIn("Locate in recording", self.js)

    def test_no_remote_fonts_or_tiny_explicit_font_sizes(self):
        self.assertNotIn("@import", self.css)
        self.assertNotIn("@font-face", self.css)
        self.assertNotIn("fonts.googleapis", self.html + self.css)
        for size in re.findall(r"font-size:\s*(\d+)px", self.css):
            self.assertGreaterEqual(int(size), 13)


if __name__ == "__main__":
    unittest.main()
