"""Resolve the desktop language once, before importing UI labels."""
import os

from PyQt6.QtCore import QSettings

from translations import MESSAGES


LANGUAGES = {'en': 'English', 'ru': 'Русский', 'es': 'Español', 'zh': '简体中文'}


def preference(settings):
    code = settings.value('language', 'system')
    return code if code in LANGUAGES else 'system'


def language(environ, choice='system'):
    if choice in LANGUAGES:
        return choice
    locale = (environ.get('LC_ALL') or environ.get('LC_MESSAGES')
              or environ.get('LANG') or 'C')
    preferences = environ.get('LANGUAGE') or locale
    for tag in preferences.split(':'):
        code = tag.lower().split('.')[0].split('@')[0].replace('-', '_').split('_')[0]
        if code in LANGUAGES:
            return code
    return 'en'


LANGUAGE = language(os.environ, preference(QSettings('G502Control', 'Mouse')))


def tr(source, *values):
    message = source if LANGUAGE == 'ru' else MESSAGES[source][LANGUAGE]
    return message.format(*values) if values else message


def install_qt_translations(app):
    """Use Qt's localized standard dialog buttons when available."""
    from PyQt6.QtCore import QLibraryInfo, QTranslator

    if LANGUAGE != 'en':
        directory = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        translator = QTranslator(app)
        locale = 'zh_CN' if LANGUAGE == 'zh' else LANGUAGE
        if translator.load('qtbase_' + locale, directory):
            app.installTranslator(translator)
