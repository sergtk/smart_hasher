import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cmd_line


class InputPathTests(unittest.TestCase):
    def parse_inputs(self, args):
        adapter = cmd_line.CommandLineAdapter()
        with patch.object(adapter, '_handle_input', return_value=cmd_line.ExitCode.OK):
            self.assertEqual(adapter.run(args), cmd_line.ExitCode.OK)
        return adapter._cmd_line_args

    def test_lists_and_repeated_options(self):
        args = self.parse_inputs([
            '-i', 'one.txt;two words.txt', '--input-file', 'three.txt',
            '--input-folder', 'a;b', '--input-folder', 'c;d'])
        self.assertEqual(args.input_file, ['one.txt', 'two words.txt', 'three.txt'])
        self.assertEqual(args.input_folder, ['a', 'b', 'c', 'd'])

    def test_existing_literal_semicolon(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'file;name.txt'
            path.touch()
            args = self.parse_inputs(['-i', str(path)])
            self.assertEqual(args.input_file, [str(path)])

    def test_empty_list_is_not_an_input(self):
        adapter = cmd_line.CommandLineAdapter()
        with patch.object(adapter, '_handle_input') as handle:
            self.assertEqual(adapter.run(['-i', ';;']), cmd_line.ExitCode.INVALID_COMMAND_LINE_PARAMETERS)
            handle.assert_not_called()
