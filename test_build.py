"""Regression checks against the CSS shipped to Cider. Run with python3 -m unittest."""
import io
import math
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import build


def tokens(css, selector):
    block = re.search(r"^" + re.escape(selector) + r" \{([^{}]*)\}", css, re.M)
    return dict(re.findall(r"--([\w-]+): ([^;]+);", block[1]))


class ThemeTests(unittest.TestCase):
    def test_shipped_contrast(self):
        main = (build.HERE / "main.css").read_text(encoding="utf-8")
        for mode in ("light", "dark"):
            body = f"body.body--{mode}"
            base = tokens(main, body)
            for slug, _, _ in build.ACCENTS:
                accent = {}
                if slug != "frost":
                    css = (build.HERE / f"accent-{slug}.css").read_text(encoding="utf-8")
                    accent = tokens(css, "html " + body)
                for high_contrast in (False, True):
                    with self.subTest(mode=mode, accent=slug, high_contrast=high_contrast):
                        t = {**base, **accent}
                        if high_contrast:
                            t.update(tokens(main, "html.a11y-high-contrast " + body))
                        r, g, b, alpha = map(float, t["imm-glass"][5:-1].split(","))
                        glass = build.hexc(math.ceil(255 - (255 - c) * alpha) for c in (r, g, b))
                        for role, target in (("imm-accent-text", 4.5), ("imm-link", 4.5),
                                             ("imm-accent-icon", 3), ("imm-accent-ui", 3),
                                             ("imm-highlight", 4.5), ("imm-special", 3)):
                            self.assertGreaterEqual(build.contrast(t[role], glass), target, role)
                        for bg in ("surface-2", "current-card"):
                            self.assertGreaterEqual(build.contrast(t["accent-icon"], t[bg]), 3, bg)

    def test_missing_appearance_token(self):
        for mode in ("light", "dark"):
            pair = {"light": {}, "dark": {}}
            pair[mode]["extra"] = "#000000"
            with self.subTest(mode=mode), self.assertRaisesRegex(SystemExit, "extra"):
                build.assert_mode_geometry(pair)

    def test_preview_priorities(self):
        css = ("@font-face { font-family: Nord; } @keyframes fade { to { opacity: 1; } } "
               ".card { -webkit-backdrop-filter: none; --bg: red; color: red !important; }")
        preview = build.importantize(css)
        self.assertIn("-webkit-backdrop-filter: none !important;", preview)
        self.assertIn("--bg: red !important;", preview)
        self.assertEqual(preview.count("!important"), 3)
        self.assertEqual(build.importantize(preview), preview)

    def test_check_is_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(build, "HERE", root), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(SystemExit, "main.css"):
                    build.main(["--check"])
                self.assertEqual(list(root.iterdir()), [])
                build.main([])
                count = len(build.CHECKS)
                build.main(["--check"])
                self.assertEqual(len(build.CHECKS), count)
                stale = root / "aurora.css"
                stale.write_bytes(b"stale")
                with self.assertRaisesRegex(SystemExit, "aurora.css"):
                    build.main(["--check"])
                self.assertEqual(stale.read_bytes(), b"stale")

    def test_build_checks_all_appearances(self):
        with redirect_stdout(io.StringIO()):
            build.main(["--check"])
        observed = {label.split()[0] for label, *_ in build.CHECKS if " role " in label}
        expected = {mode + "/" + slug + suffix for mode in ("dark", "light")
                    for slug, _, _ in build.ACCENTS for suffix in ("", "/high-contrast")}
        self.assertEqual(observed, expected)

    def test_reduced_motion_rules(self):
        css = (build.HERE / "main.css").read_text(encoding="utf-8")
        for trigger in ("@media (prefers-reduced-motion: reduce)", "html[reduced-motion=true] &"):
            with self.subTest(trigger=trigger):
                rules = css.split(trigger, 1)[1].split("\n  }", 1)[0]
                self.assertIn(":is(.q-menu, .c-btn, .c-listitem):not([no-reduced-motion])", rules)
                self.assertIn("transition: none;", rules)
                self.assertIn("animation: none;", rules)


if __name__ == "__main__":
    unittest.main()
