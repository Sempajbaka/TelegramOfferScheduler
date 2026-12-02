"""Qt integration checks on synthetic profiles only; no Telegram connection."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from PySide6.QtWidgets import QApplication
from app import Window, configure_app


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        configure_app(cls.app)

    def wait_for(self, condition):
        deadline = time.monotonic() + 6
        while not condition() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertTrue(condition())

    def test_open_accounts_preserves_independent_settings_and_workers(self):
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            window.show()
            other = None
            try:
                self.wait_for(lambda: window.worker.initialized.is_set())
                window.text.setPlainText('Мой оффер о сотрудничестве')
                window.save_template()
                second = window.profiles.add('Second')
                window.busy = True
                window.operation = 'execute'
                window.enable_editing(False)
                window.open_account_window(second)
                other = window.account_windows[second]
                self.wait_for(lambda: other.worker.initialized.is_set())
                self.assertTrue(window.busy)
                self.assertIsNot(window.worker, other.worker)
                self.assertTrue(window.text.isEnabled())
                self.assertFalse(window.execute_button.isEnabled())
                self.assertTrue(other.execute_button.isEnabled())
                self.assertEqual(other.text.toPlainText(), '')
                self.assertFalse(other.loaded)
                self.assertEqual(other.queue_rows, [])
                other.text.setPlainText('Другой оффер')
                other.zone.setCurrentIndex(other.zone.findData('Europe/Moscow'))
                instant = other.start.dateTime().toSecsSinceEpoch()
                other.zone.setCurrentIndex(other.zone.findData('UTC'))
                self.assertEqual(other.start.dateTime().toSecsSinceEpoch(), instant)
                other.save_template()
                other.open_account_window('legacy')
                self.assertIs(other.account_windows['legacy'], window)
                self.assertEqual(window.text.toPlainText(), 'Мой оффер о сотрудничестве')
                self.assertTrue(other.config_path.exists())
            finally:
                window.busy = False
                if other is not None:
                    other.close()
                window.close()
                self.app.processEvents()

    def test_selected_groups_bulk_and_individual_settings(self):
        from PySide6.QtCore import Qt
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            try:
                self.wait_for(lambda: window.worker.initialized.is_set())
                window.config['templates']['Общий'] = 'Пример'
                window.result({'dialogs': [{'id': -1, 'title': 'Первая'},
                                           {'id': -2, 'title': 'Вторая'},
                                           {'id': -3, 'title': 'Третья'}]})
                for index in (0, 1):
                    window.chats.item(index, 0).setCheckState(Qt.CheckState.Checked)
                window.tabs.setCurrentWidget(window.selected_groups_tab)
                self.assertEqual(window.selected_groups_table.rowCount(), 2)
                window.set_template_for_selected_groups(window.all_groups_template.findData('Общий'))
                window.set_interval_for_selected_groups(window.all_groups_interval.findData(15))
                window.selected_groups_table.cellWidget(0, 2).setValue(60)
                self.assertEqual([c['template_id'] for c in window.selected_chats()], ['Общий', 'Общий'])
                self.assertEqual([c['manual'] for c in window.selected_chats()], [60, 15])
                self.assertEqual(window.chats.cellWidget(2, 3).value(), 0)
            finally:
                window.close()
                self.app.processEvents()

    def test_new_template_assignment_survives_reload(self):
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            try:
                self.wait_for(lambda: window.worker.initialized.is_set())
                window.config['templates']['Другой'] = 'Другие условия'
                window.result({'dialogs': [{'id': -1, 'title': 'Test'}]})
                window.chats.cellWidget(0, 5).setCurrentText('Другой')
                window.save()
                window.result({'dialogs': [{'id': -1, 'title': 'Test'}]})
                self.assertEqual(window.chats.cellWidget(0, 5).currentText(), 'Другой')
            finally:
                window.close()
                self.app.processEvents()

    def test_chat_search_and_participant_counts(self):
        from PySide6.QtCore import Qt
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            try:
                self.wait_for(lambda: window.worker.initialized.is_set())
                dialogs = [{'id': -1, 'title': 'Работа Москва', 'participants_count': 1200},
                           {'id': -2, 'title': 'Вакансии СПб', 'participants_count': None},
                           {'id': -3, 'title': 'Пустая группа', 'participants_count': 0}]
                window.result({'dialogs': dialogs})
                interval_widget = window.chats.cellWidget(1, 3)
                interval_widget.setValue(21)
                window.chats.item(1, 0).setCheckState(Qt.CheckState.Checked)
                self.assertEqual(window.chats.verticalHeader().logicalIndex(0), 1)
                self.assertLess(window.chats.rowViewportPosition(1), window.chats.rowViewportPosition(0))
                self.assertIs(window.chats.cellWidget(1, 3), interval_widget)
                window.chat_search.setText('  МОСКВА  ')
                self.assertFalse(window.chats.isRowHidden(0))
                self.assertTrue(window.chats.isRowHidden(1))
                self.assertEqual(window.chats.item(0, 9).text(), '1200')
                self.assertEqual(window.chats.item(1, 9).text(), 'Недоступно')
                self.assertEqual(window.chats.item(2, 9).text(), '0')
                self.assertEqual(window.selected_chats()[0]['id'], -2)
                self.assertEqual(window.selected_chats()[0]['manual'], 21)
                self.assertIn('скрыто поиском: 1', window.chat_filter_status.text())
                window.save()
                window.result({'dialogs': dialogs})
                self.assertTrue(window.chats.isRowHidden(1))
                window.chat_search.clear()
                self.assertFalse(any(window.chats.isRowHidden(i) for i in range(3)))
                self.assertEqual(window.chats.verticalHeader().logicalIndex(0), 1)
                window.chats.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
                self.assertEqual(window.chats.verticalHeader().logicalIndex(0), 0)
            finally:
                window.close()
                self.app.processEvents()

    def test_full_queue_button_prepares_without_publishing(self):
        from unittest.mock import Mock
        from PySide6.QtCore import Qt
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            try:
                self.wait_for(lambda: window.worker.initialized.is_set())
                window.result({'dialogs': [{'id': -1, 'title': 'Test'}]})
                window.chats.item(0, 0).setCheckState(Qt.CheckState.Checked)
                window.loaded = True
                window.test_mode.setChecked(True)
                window.cap.setValue(1)
                window.mode.setCurrentIndex(1)
                window.run = Mock()
                window.prepare_full_queue()
                self.assertFalse(window.test_mode.isChecked())
                self.assertEqual(window.cap.value(), 100)
                self.assertEqual(window.mode.currentIndex(), 0)
                window.run.assert_called_once()
                self.assertEqual(window.run.call_args.args[0], 'prepare')
                self.assertEqual(window.run.call_args.args[4], 86400)
                self.assertEqual(window.run.call_args.args[5], 100)
                self.assertFalse(window.run.call_args.args[7])
            finally:
                window.loaded = False
                window.close()
                self.app.processEvents()

    def test_schedule_failures_stay_visible_above_successes(self):
        from unittest.mock import patch

        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            try:
                self.wait_for(lambda: window.worker.initialized.is_set())
                window.result({'dialogs': [{'id': -1, 'title': 'Первая'}, {'id': -2, 'title': 'Вторая'}]})
                stamp = int(time.time()) + 600
                success = {'chat': -1, 'title': 'Первая', 'phase': 'Создание', 'status': 'Подтверждено 3 из 3'}
                failure = {'chat': -2, 'title': 'Вторая', 'phase': 'Создание', 'status': 'Telegram отклонил запрос.',
                           'error': True, 'stamp': stamp, 'confirmed': 1, 'total': 3}
                for report in (success, failure):
                    window.receive_progress({'chat': report['chat'], 'status': report['status'], 'schedule_report': report})
                window.schedule_operation = True
                with patch('app.QMessageBox.warning') as warning:
                    window.result({'done': 'Подтверждено слотов: 3 из 3.', 'schedule_reports': [success]})
                self.assertIn('Групп с ошибками: 1.', warning.call_args.args[2])
                summary = window.schedule_summary.toPlainText()
                self.assertEqual(window.tabs.tabText(window.tabs.currentIndex()), '5. Расписание')
                self.assertLess(summary.index('Вторая (ID -2)'), summary.index('Первая (ID -1)'))
                self.assertIn('Подтверждено 1 из 3. Telegram отклонил запрос.', summary)
                self.assertIn(window.format_time(stamp), window.chats.item(1, 7).toolTip())
            finally:
                window.close()
                self.app.processEvents()

    def test_global_api_and_html_survive_profile_switch(self):
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            try:
                self.wait_for(lambda: window.worker.initialized.is_set())
                window.api_id.setText('123')
                window.api_hash.setText('a' * 32)
                window.text.setPlainText('<b>Сотрудничество</b>')
                window.template_format.setCurrentIndex(1)
                window.save_template()
                self.assertEqual(window.api_hash.text(), '')
                self.assertEqual(window.api_config['api_id'], 123)
                other_id = window.profiles.add('Second')
                window.open_account_window(other_id)
                other = window.account_windows[other_id]
                try:
                    self.wait_for(lambda: other.worker.initialized.is_set())
                    self.assertEqual(other.api_id.text(), '123')
                    self.assertEqual(other.template_format.currentData(), 'plain')
                    self.assertEqual(window.template_format.currentData(), 'html')
                    self.assertEqual(window.text.toPlainText(), '<b>Сотрудничество</b>')
                finally:
                    other.close()
            finally:
                window.close()
                self.app.processEvents()
