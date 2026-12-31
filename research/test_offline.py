# SPDX-FileCopyrightText: 2026 Maarten Borms
# SPDX-License-Identifier: GPL-3.0-only

"""Editor integration checks using Node.js and no disc image or extracted assets."""
import subprocess
import unittest

from pi.editor.maps import build, decode, payload_for
from .extract_ramraid import victory_lane


class OfflineEditorTests(unittest.TestCase):
    def test_editor_script(self):
        # The editor serves its scripts together in one scope. Checking files
        # separately would miss duplicate declarations across modules.
        page = build(payload_for([]))
        script = page.split('<script>', 1)[1].split('</script>', 1)[0]
        self.assertIn('class MazeRun', script)
        subprocess.run(['node', '--check', '-'], input=script, text=True, check=True)

    def test_victory_lane_without_templates(self):
        # victory_lane also checks the JS export against the Python decoder.
        raw = victory_lane({})
        maze = decode(raw)
        self.assertEqual(len(raw), 51200)
        self.assertEqual(maze['doors'], [])
        self.assertEqual([(kind, x // 64, y // 64) for kind, x, y, *_ in maze['objects']],
                         [(1, 24, 32)] + [(2013, x, 32) for x in range(25, 41)] + [(8, 42, 32)])
