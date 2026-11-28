from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from clients import prompts


class PromptSelectionTests(unittest.TestCase):
    def tearDown(self):
        prompts.get_active_prompts.cache_clear()
        prompts.get_moderation_instructions.cache_clear()
        prompts.get_output_moderation_instructions.cache_clear()

    def test_yaml_selection_resolves_all_active_stages(self):
        prompts.get_active_prompts.cache_clear()
        for stage, filename in prompts.get_active_prompts().items():
            self.assertEqual(prompts._load_instructions(stage), prompts._load_instructions(stage, filename))

    def test_invalid_selection_is_rejected(self):
        cases = [
            'input_moderation: version_8_23_11.yaml\n',
            'input_moderation: ../test.yaml\ninput_question: test.yaml\noutput: test.yaml\n',
            'input_moderation: null\ninput_question: test.yaml\noutput: test.yaml\n',
            'input_moderation: test.txt\ninput_question: test.yaml\noutput: test.yaml\n',
            '- test.yaml\n',
        ]
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'active_prompts.yaml'
            with patch.object(prompts, 'ACTIVE_PROMPTS_PATH', config):
                for text in cases:
                    with self.subTest(text=text):
                        config.write_text(text)
                        prompts.get_active_prompts.cache_clear()
                        with self.assertRaises(ValueError):
                            prompts.get_active_prompts()

    def test_selection_change_is_loaded_after_cache_reset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'active_prompts.yaml'
            stage = root / 'prompts' / 'input_question'
            stage.mkdir(parents=True)
            (stage / 'first.yaml').write_text('instructions: First prompt\n')
            (stage / 'second.yaml').write_text('instructions: Second prompt\n')
            config.write_text('input_moderation: input.yaml\ninput_question: first.yaml\noutput: output.yaml\n')
            with patch.object(prompts, 'ACTIVE_PROMPTS_PATH', config), \
                 patch.object(prompts, '__file__', str(root / 'src' / 'clients' / 'prompts.py')):
                prompts.get_active_prompts.cache_clear()
                self.assertEqual(prompts._load_instructions(), 'First prompt')
                config.write_text(config.read_text().replace('first.yaml', 'second.yaml'))
                prompts.get_active_prompts.cache_clear()
                self.assertEqual(prompts._load_instructions(), 'Second prompt')
