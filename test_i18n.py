import ast
from pathlib import Path
from string import Formatter
import unittest
from unittest.mock import patch

from i18n import language, tr
from profiles import BASE, profile_label
from translations import MESSAGES


class LanguageTests(unittest.TestCase):
    def test_preference_and_fallback(self):
        for env, expected in [
            ({}, 'en'),
            (dict(LANG='de_DE.UTF-8'), 'en'),
            (dict(LANG='C.UTF-8'), 'en'),
            (dict(LANG='ru_RU.UTF-8'), 'ru'),
            (dict(LANG='ru', LC_MESSAGES='es_MX'), 'es'),
            (dict(LC_ALL='zh-Hans-CN', LC_MESSAGES='ru'), 'zh'),
            (dict(LANGUAGE='fr:es_ES:ru', LANG='ru'), 'es'),
            (dict(LANGUAGE='en:ru'), 'en'),
        ]:
            with self.subTest(env=env):
                self.assertEqual(language(env), expected)

    def test_profile_identity_and_formatting(self):
        with patch('i18n.LANGUAGE', 'en'):
            self.assertEqual(BASE, 'Основной')
            self.assertEqual(profile_label(BASE), 'Default')
            self.assertEqual(profile_label('Игра'), 'Игра')
            self.assertEqual(tr('Удалить «{0}»?', 'Игра {1}'), 'Delete “Игра {1}”?')

    def test_catalog(self):
        def fields(message):
            return sorted((name, spec) for _, name, spec, _ in Formatter().parse(message)
                          if name is not None)

        keys = set()
        for path in Path(__file__).parent.glob('*.py'):
            if path.name.startswith('test_'):
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'tr':
                    keys.add(ast.literal_eval(node.args[0]))
        self.assertEqual(keys, MESSAGES.keys())
        for source, translations in MESSAGES.items():
            self.assertEqual(set(translations), {'en', 'es', 'zh'})
            for code, text in translations.items():
                with self.subTest(source=source, language=code):
                    self.assertTrue(text.strip())
                    self.assertEqual(fields(source), fields(text))
