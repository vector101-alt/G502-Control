"""Resolve the desktop language once, before importing UI labels."""
import os

from translations import MESSAGES


def language(environ):
    locale = (environ.get('LC_ALL') or environ.get('LC_MESSAGES')
              or environ.get('LANG') or 'C')
    preferences = environ.get('LANGUAGE') or locale
    for tag in preferences.split(':'):
        code = tag.lower().split('.')[0].split('@')[0].replace('-', '_').split('_')[0]
        if code in ('ru', 'en', 'es', 'zh'):
            return code
    return 'en'


LANGUAGE = language(os.environ)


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
