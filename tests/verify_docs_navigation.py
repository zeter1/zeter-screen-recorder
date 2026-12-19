"""Regression tests for the explicit bilingual README navigation contract."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# check_project.py copies verify_*.py into the isolated source root.
here = Path(__file__).resolve().parent
scripts = here / "scripts" if (here / "scripts").is_dir() else here.parent / "scripts"
sys.path.insert(0, str(scripts))
import check_docs


class ReadmeNavigationTests(unittest.TestCase):
    def run_check(self, ru, en):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, content in (("AGENTS.md", ""), ("README.md", ru), ("README_EN.md", en)):
                (root / name).write_text(content, encoding="utf-8")
            with patch.object(check_docs, "ROUTES", {}):
                return check_docs.check(root)

    def test_valid_local_navigation_and_fenced_example(self):
        content = '[Start](#start)\n<a id="start"></a>\n```md\n[Example](#missing)\n<a id="start"></a>\n```\n'
        self.assertEqual(self.run_check(content, content), [])

    def test_missing_anchor(self):
        errors = self.run_check('[Start](#missing)\n', '')
        self.assertTrue(any('README.md:1: #missing' in error for error in errors), errors)

    def test_duplicate_anchor(self):
        content = '<a id="start"></a>\n<a id="start"></a>\n'
        errors = self.run_check(content, '<a id="start"></a>\n')
        self.assertTrue(any('duplicate README anchor' in error for error in errors), errors)

    def test_language_anchor_mismatch(self):
        errors = self.run_check('<a id="start"></a>\n', '<a id="other"></a>\n')
        self.assertTrue(any('README anchor parity' in error for error in errors), errors)

    def test_inline_anchor_example_is_not_a_target(self):
        errors = self.run_check('[Start](#example)\nExample: `<a id="example"></a>`\n', '')
        self.assertTrue(any('README.md:1: #example' in error for error in errors), errors)

    def test_existing_file_link_validation(self):
        errors = self.run_check('[Missing](missing.md)\n', '')
        self.assertTrue(any('README.md:1: missing.md' in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
