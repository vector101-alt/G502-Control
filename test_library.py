from i18n import tr
import os
import unittest
from tempfile import TemporaryDirectory
from PyQt6.QtCore import QSettings,QTimer
from PyQt6.QtWidgets import QApplication
from library import MacroDialog, Browser
from main import Panel
from macros import binding


class TestLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['QT_QPA_PLATFORM']='offscreen'
        cls.tmp=TemporaryDirectory()
        QSettings.setPath(QSettings.Format.NativeFormat,QSettings.Scope.UserScope,cls.tmp.name)
        cls.app=QApplication.instance() or QApplication([])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        s=QSettings('G502Control','Mouse')
        s.clear()
        s.setValue('index',4)
        self.w=Panel()
        self.addCleanup(self.w.close)

    def test_migration_and_reassignment(self):
        w=self.w
        uid=w.bindings[279]['macro_id']
        self.assertEqual(w.library.items[uid]['name'],tr('Спам ') + tr('ЛКМ'))
        w.assign_macro(None)
        self.assertFalse(w.bindings[279]['enabled'])
        second=w.library.store(binding(273))
        w.assign_macro(second)
        self.assertEqual(w.bindings[279]['steps'][0][0][0],[273])
        new=Panel()
        self.assertEqual(len(new.library.items),2)
        new.assign_macro(uid)
        self.assertEqual(new.bindings[279]['steps'],binding()['steps'])
        new.close()

    def test_independent_edits(self):
        w=self.w
        uid=w.bindings[279]['macro_id']
        w.select(275)
        w.assign_macro(uid)
        for value in (45,55,65):
            w.editor.table.cellWidget(0,1).setValue(value)
        self.assertEqual(w.bindings[279]['steps'],binding()['steps'])
        self.assertNotEqual(w.bindings[275]['macro_id'],uid)
        self.assertEqual(w.bindings[275]['steps'][0][0][1],65)
        self.assertEqual(len(w.library.items),2)
        with self.assertRaises(ValueError):
            w.library.delete(uid)

    def test_shared_library_edits(self):
        w=self.w
        uid=w.bindings[279]['macro_id']
        w.select(275)
        w.assign_macro(uid)
        draft=binding(273)
        w.library.store(draft,uid)
        self.assertEqual(w.bindings[279]['steps'],draft['steps'])
        self.assertEqual(w.bindings[275]['steps'],draft['steps'])
        self.assertIsNot(w.bindings[275]['steps'],w.bindings[279]['steps'])
        browser=Browser(w.library_bar,uid)
        self.assertFalse(browser.remove.isEnabled())
        browser.search.setText('missing')
        self.assertFalse(browser.use.isEnabled())
        browser.close()

    def test_append_replace_cancel(self):
        w=self.w
        def enter():
            dlg=self.app.activeModalWidget()
            dlg.keyboard.keys[30].click()
            dlg.finish.click()
        QTimer.singleShot(0,enter)
        w.editor.record_menu.actions()[0].trigger()
        self.assertEqual([s[0] for s in w.editor.steps()],[[272],[30]])
        QTimer.singleShot(0,lambda:self.app.activeModalWidget().reject())
        w.editor.record_menu.actions()[1].trigger()
        self.assertEqual(len(w.editor.steps()),2)
        QTimer.singleShot(0,enter)
        w.editor.record_menu.actions()[1].trigger()
        self.assertEqual([s[0] for s in w.editor.steps()],[[30]])
        self.assertEqual(len(w.library.items),1)

    def test_record_new(self):
        w=self.w
        original=w.bindings[279]['macro_id']
        def name():
            dlg=self.app.activeModalWidget()
            dlg.editor.name.setText('Новая запись')
            dlg.submit()
        def record():
            dlg=self.app.activeModalWidget()
            dlg.keyboard.keys[30].click()
            dlg.finish.click()
            QTimer.singleShot(0,name)
        QTimer.singleShot(0,record)
        w.editor.record_menu.actions()[-1].trigger()
        self.assertEqual(w.bindings[279]['name'],'Новая запись')
        self.assertEqual(w.bindings[279]['mode'],0)
        self.assertEqual(w.library.items[original]['steps'],binding()['steps'])
        self.assertEqual(len(w.library.items),2)

    def test_create_and_cancel(self):
        w=self.w
        def cancel():
            dlg=self.app.activeModalWidget()
            dlg.editor.add()
            dlg.reject()
        QTimer.singleShot(0,cancel)
        w.library_bar.create.click()
        self.assertEqual(len(w.library.items),1)
        self.assertEqual(w.bindings[279]['steps'],binding()['steps'])

    def test_profile_copy_and_blank(self):
        w=self.w
        w.profiles.update('Пустой','',duplicate=False)
        self.assertNotIn('macro_id',w.profiles.data['Пустой']['bindings'][279])
