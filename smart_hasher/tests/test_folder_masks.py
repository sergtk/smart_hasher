import ntpath
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cmd_line


class FolderMaskTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "input"
        self.names = [
            "root.txt",
            "team/src/code.py",
            "team/src/sub/test.py",
            "team/src/cache/temp.py",
            "team/other/notes.txt",
            "build/src/output.py",
            "docs en/readme.txt",
            ".cache/temporary.bin",
        ]
        for name in self.names:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test")

    def selected(self, *args):
        adapter = cmd_line.CommandLineAdapter()
        # Exercise the real parser and file discovery without processing any file.
        with mock.patch.object(cmd_line.hash_storages, "HashPerFileStorage", autospec=True), \
                mock.patch.object(adapter, "_handle_input_file", return_value=cmd_line.ExitCode.OK) as handle:
            result = adapter.run(["--input-folder", str(self.root), "-s", *args])
        self.assertEqual(result, cmd_line.ExitCode.OK)
        return [Path(call[0][1]).relative_to(self.root).as_posix() for call in handle.call_args_list]

    def test_no_folder_masks_keeps_the_full_tree(self):
        self.assertCountEqual(self.selected(), self.names)

    def test_separator_only_include_selects_nothing_like_a_file_mask(self):
        self.assertEqual(self.selected("--input-folder-file-mask-include", ";;"), [])
        self.assertEqual(self.selected("--input-folder-mask-include", ";;"), [])
        self.assertCountEqual(self.selected("--input-folder-mask-include", ""), self.names)

    def test_include_finds_nested_matches_and_their_descendants(self):
        self.assertCountEqual(
            self.selected("--input-folder-mask-include", "src;docs *"),
            ["team/src/code.py", "team/src/sub/test.py", "team/src/cache/temp.py",
             "build/src/output.py", "docs en/readme.txt"])

    def test_hidden_folder_mask_does_not_select_the_root_itself(self):
        self.assertEqual(self.selected("--input-folder-mask-include", ".*"),
                         [".cache/temporary.bin"])

    def test_exclusions_prune_before_descent_and_override_inclusions(self):
        with mock.patch.object(os, "scandir", wraps=os.scandir) as scan:
            names = self.selected("--input-folder-mask-include", "src;build",
                                  "--input-folder-mask-exclude", "bu*;cache")
        self.assertCountEqual(names, ["team/src/code.py", "team/src/sub/test.py"])
        visited = [Path(call[0][0]) for call in scan.call_args_list]
        self.assertIn(self.root / "team" / "src", visited)
        self.assertNotIn(self.root / "build", visited)
        self.assertNotIn(self.root / "team" / "src" / "cache", visited)

    def test_file_masks_and_explicit_files_remain_independent(self):
        self.assertCountEqual(
            self.selected("--input-folder-mask-include", "team",
                          "--input-folder-mask-exclude", "cache",
                          "--input-folder-file-mask-include", "*.py",
                          "--input-folder-file-mask-exclude", "test.*",
                          "--input-file", str(self.root / "root.txt")),
            ["team/src/code.py", "root.txt"])

    def test_each_input_root_is_matched_by_its_own_name(self):
        self.assertEqual(self.selected("--input-folder-mask-exclude", "input"), [])
        self.assertCountEqual(
            self.selected("--input-folder-mask-include", "src",
                          "--input-folder-mask-exclude", "team;cache;build",
                          "--input-folder", str(self.root / "team" / "src") + os.sep),
            ["team/src/code.py", "team/src/sub/test.py"])


class WindowsRootMaskTests(unittest.TestCase):
    def selected(self, root, include=None, exclude=None):
        def walk(folder):
            children = ["src", "cache"]
            yield folder, children, ["root.txt"]
            for name in children:
                yield ntpath.join(folder, name), [], [name + ".txt"]

        adapter = cmd_line.CommandLineAdapter()
        adapter._cmd_line_args = mock.Mock(input_folder_mask_include=include,
                                           input_folder_mask_exclude=exclude)
        # Simulate the path rules and directory tree without opening a drive or share.
        with mock.patch.object(cmd_line, "os", path=ntpath, sep=ntpath.sep,
                               curdir=ntpath.curdir, walk=walk):
            return [name for _, files in adapter._walk_input_folder(root) for name in files]

    def test_empty_patterns_do_not_match_a_nameless_root(self):
        for root in ("C:\\", "\\\\server\\share\\"):
            with self.subTest(root=root):
                self.assertEqual(self.selected(root, include="src;"), ["src.txt"])
                self.assertEqual(self.selected(root, exclude=";cache"), ["root.txt", "src.txt"])
                self.assertEqual(self.selected(root, include=";;"), [])
                self.assertEqual(self.selected(root, exclude=";;"), ["root.txt", "src.txt", "cache.txt"])
