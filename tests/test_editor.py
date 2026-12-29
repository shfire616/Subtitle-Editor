"""Headless regression tests. Run from the checkout: python -m unittest discover -s tests."""
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import numpy as np
from PyQt6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PyQt6.QtGui import QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import QApplication, QFileDialog, QLineEdit, QMessageBox

import main
from core.subtitle_parser import Subtitle, SubtitleParser as Parser
from core.workers import AudioExtractionWorker


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.file = self.folder / 'clip.sep'
        self.media = self.folder / 'clip.wav'
        self.answers = {}
        for name in ('question', 'warning', 'critical', 'information'):
            handle = patch.object(QMessageBox, name, return_value=QMessageBox.StandardButton.Cancel)
            self.answers[name] = handle.start()
            self.addCleanup(handle.stop)
        with patch.object(main.VideoPlayer, '_init_mpv'), \
                patch.object(main, 'QSettings', return_value=QSettings(
                    str(self.folder / 'test.ini'), QSettings.Format.IniFormat)), \
                patch.object(Path, 'home', return_value=self.folder):
            self.w = main.MainWindow()
        self.pc = self.w.project_controller
        self.t = self.w.timeline
        self.table = self.w.list_view
        self.rows = [Subtitle(1, 1., 2., '甲乙丙丁'), Subtitle(2, 3., 4., '下句')]
        self.w.subtitles = self.rows
        self.w.history.set_initial_state(self.rows)
        self.table.populate(self.rows)
        self.w.on_waveform_ready(16000, np.zeros((1600, 2), dtype=np.int16), 10.)

    def tearDown(self):
        self.answers['question'].return_value = QMessageBox.StandardButton.Discard
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def write_wave(self, seconds):
        with wave.open(str(self.media), 'wb') as f:
            f.setparams((1, 2, 16000, 0, 'NONE', 'NONE'))
            f.writeframes(bytes(32000 * seconds))

    def texts(self):
        return [s.text for s in self.w.subtitles]

    def edit(self, text):
        self.w.show()
        self.table.show()
        self.w.activateWindow()
        self.app.processEvents()
        self.table.setCurrentCell(0, 3)
        self.table.itemClicked.emit(self.table.item(0, 3))
        self.app.processEvents()
        editor = self.app.focusWidget()
        self.assertIsInstance(editor, QLineEdit)
        editor.setText(text)
        return editor

    def key(self, obj, key, modifiers=Qt.KeyboardModifier.NoModifier):
        self.app.sendEvent(obj, QKeyEvent(QEvent.Type.KeyPress, key, modifiers))
        self.app.processEvents()

    def test_existing_project_is_not_implicit_save_target(self):
        self.write_wave(2)
        Parser.save_project(self.file, str(self.media), self.rows)
        old = self.file.read_bytes()
        self.media.with_suffix('.srt').write_text(Parser.to_srt(self.rows[:1]), encoding='utf-8')
        self.assertTrue(self.pc.handle_file_open(self.media))
        self.assertEqual(self.texts(), ['甲乙丙丁'])
        with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')):
            self.assertFalse(self.pc.save_file())
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(self.file.with_suffix('')), '')):
            self.assertFalse(self.pc.save_file_as())
        self.assertEqual(self.file.read_bytes(), old)

    def test_failed_write_preserves_old_bytes_and_dirty_state(self):
        self.assertTrue(self.pc._write_project(str(self.file)))
        saved = self.file.read_bytes()
        self.table.item(0, 3).setText('unsaved')
        with patch('core.subtitle_parser.os.replace', side_effect=OSError('I/O error')):
            self.assertFalse(self.pc.save_file())
        self.assertTrue(self.w.is_dirty)
        self.assertEqual(self.file.read_bytes(), saved)

    def test_open_cancel_keeps_edits_and_undo(self):
        Parser.save_project(self.file, None, self.rows)
        self.table.item(0, 3).setText('unsaved')
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(self.file), '')):
            self.w.open_file_dialog()
        self.answers['question'].assert_called_once()
        self.assertEqual(self.texts()[0], 'unsaved')
        self.w.undo()
        self.assertEqual(self.texts()[0], '甲乙丙丁')

    def test_failed_recovery_survives_exit_and_later_autosaves(self):
        self.pc.recovery_dir.mkdir()
        draft = self.pc.recovery_dir / 'autosave.sep'
        Parser.save_project(draft, str(self.media), self.rows)
        original = draft.read_bytes()
        self.answers['question'].return_value = QMessageBox.StandardButton.Yes
        self.pc.check_autosave_recovery()
        self.assertNotIn('Recovered', self.w.windowTitle())
        self.table.item(0, 3).setText('other')
        self.pc.perform_autosave()
        self.pc.clear_autosave()
        self.assertEqual(draft.read_bytes(), original)

    def test_subtitle_only_save_reopen(self):
        self.assertTrue(self.pc._write_project(str(self.file)))
        self.pc.close_project()
        self.assertTrue(self.pc.handle_file_open(self.file))
        self.assertEqual(self.texts(), ['甲乙丙丁', '下句'])
        self.assertFalse(self.w.is_dirty)

    def test_dirty_state_at_save_undo_redo_and_zero_rows(self):
        self.table.item(0, 3).setText('edited')
        self.assertTrue(self.pc._write_project(str(self.file)))
        self.w.undo()
        self.assertFalse(self.pc.confirm_close_project())
        self.w.redo()
        self.assertFalse(self.w.is_dirty)
        for item in self.t._iter_subtitle_items():
            item.setSelected(True)
        self.w.delete_selected()
        self.assertFalse(self.w.subtitles)
        self.assertFalse(self.pc.confirm_close_project())
        self.w.undo()
        self.assertEqual(self.texts(), ['edited', '下句'])

    def test_retime_moves_display_and_model_together(self):
        self.table.item(1, 1).setText('00:00:00,500')
        self.assertEqual(self.table.item(0, 3).text(), '下句')
        self.table.item(0, 3).setText('first')
        self.assertEqual(self.texts(), ['first', '甲乙丙丁'])
        self.assertEqual(self.w.subtitles[0].start_time, .5)

    def test_split_commits_in_progress_text_including_non_bmp(self):
        editor = self.edit('改😀丙丁')
        editor.setCursorPosition(3)
        self.key(editor, Qt.Key.Key_Return)
        self.assertEqual(self.texts(), ['改😀', '丙丁', '下句'])

    def test_merge_commits_in_progress_text(self):
        editor = self.edit('修改丙丁')
        editor.end(False)
        self.key(editor, Qt.Key.Key_Delete)
        self.assertEqual(self.texts(), ['修改丙丁 下句'])

    def test_bom_and_multiline_roundtrip(self):
        self.rows[0].text = '第一句\n下一行'
        path = self.folder / 'in.srt'
        path.write_text(Parser.to_srt(self.rows), encoding='utf-8-sig')
        self.assertEqual([s.text for s in Parser.parse_srt(path)], self.texts())

    def test_auto_format_preserves_line_breaks_through_export_and_undo(self):
        original = ['今晚 8 點 ，\nSee you', '請按 A 鍵\nOK', 'Exit 3\n下一站', '她說\n「等等」']
        rows = [Subtitle(i, i, i + 1, text) for i, text in enumerate(original, 1)]
        source = self.folder / 'in.srt'
        source.write_text(Parser.to_srt(rows), encoding='utf-8')
        self.assertTrue(self.pc.load_subtitles(source))

        self.w.perform_auto_format()
        expected = ['今晚8點，\nSee you', '請按A鍵\nOK', 'Exit 3\n下一站', '她說\n「等等」']
        self.assertEqual(self.texts(), expected)
        output = self.folder / 'out.srt'
        with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(output), '')):
            self.pc.export_final_srt()
        self.assertEqual([s.text for s in Parser.parse_srt(output)], expected)

        self.w.undo()
        self.assertEqual(self.texts(), original)

    def test_close_project_resets_media_and_waveform(self):
        self.pc.close_project()
        self.assertEqual(self.table.rowCount(), 0)
        self.assertIsNone(self.t.waveform_data)
        self.assertFalse(self.w.btn_audio_only.isChecked())

    def test_invalid_time_rolls_back(self):
        for bad in ('1:42', '00:99:01,456', '00:00:10,000'):
            self.table.item(0, 1).setText(bad)
            self.assertEqual(self.table.item(0, 1).text(), '00:00:01,000')
        self.assertFalse(self.w.is_dirty)

    def test_audio_only_reset_discards_old_callback(self):
        ac = self.w.audio_controller
        ac.audio_only_enabled = True
        ac.audio_only_path = 'old.flac'
        self.pc.close_project()
        with patch.object(self.w.player, 'load_video') as load:
            ac.on_audio_only_ready(True, 'old.flac', '')
            load.assert_not_called()
        self.assertIsNone(ac.audio_only_path)

    def test_cache_tracks_replaced_media_and_hits_on_repeat(self):
        values = []
        def extract():
            worker = AudioExtractionWorker(str(self.media))
            worker.finished.connect(lambda rate, data, seconds: values.append(seconds))
            worker.run()
        self.write_wave(2)
        extract()
        self.write_wave(5)
        extract()
        with patch('core.workers.AudioProcessor.extract_waveform', side_effect=AssertionError('miss')):
            extract()
        self.assertEqual(values, [2., 5., 5.])

    def test_mouse_release_sends_last_seek(self):
        seeks = []
        self.t.time_seek_request.connect(seeks.append)
        self.t.is_scrubbing = True
        self.t._handle_scrub(QPoint(100, 40))
        self.t.mouseReleaseEvent(QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(420., 40.),
                                 Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                                 Qt.KeyboardModifier.NoModifier))
        self.assertEqual(seeks[-1], self.t.current_time)
        self.assertNotEqual(seeks[0], seeks[-1])

    def test_project_zoom_after_waveform_thread(self):
        self.write_wave(2)
        Parser.save_project(self.file, str(self.media), self.rows, timeline_zoom=4.0)
        self.assertTrue(self.pc.handle_file_open(self.file))
        self.assertTrue(self.w.audio_worker.wait(5000))
        self.app.processEvents()
        self.assertEqual(self.t.zoom_level, 4.0)

    def test_millisecond_roundtrip(self):
        for ms in range(60000):
            value = f'00:00:{ms // 1000:02},{ms % 1000:03}'
            self.assertEqual(Parser.seconds_to_time(Parser.time_to_seconds(value)), value)

    def test_export_shortcut_has_one_owner(self):
        self.w.show()
        self.w.activateWindow()
        self.t.setFocus()
        self.app.processEvents()
        with patch.object(QFileDialog, 'getSaveFileName', return_value=('', '')) as save:
            self.key(self.t, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
            save.assert_called_once()

    def test_single_text_change_and_undo_keep_unrelated_scene_items(self):
        item = self.t.subtitle_items[self.rows[1]]
        self.table.item(0, 3).setText('edit')
        self.w.undo()
        self.assertIs(item, self.t.subtitle_items[self.w.subtitles[1]])
        self.assertEqual(self.table.item(0, 3).text(), '甲乙丙丁')

    def test_successful_recovery_retains_draft_until_saved(self):
        self.pc.recovery_dir.mkdir()
        draft = self.pc.recovery_dir / 'autosave.sep'
        Parser.save_project(draft, None, self.rows[:1])
        self.answers['question'].return_value = QMessageBox.StandardButton.Yes
        self.pc.check_autosave_recovery()
        self.assertTrue(self.w.is_dirty)
        self.assertEqual(self.texts(), ['甲乙丙丁'])
        self.assertTrue(draft.exists())
        self.assertTrue(self.pc._write_project(str(self.file)))
        self.assertFalse(draft.exists())
        self.assertEqual(Parser.load_project(self.file)[1][0].text, '甲乙丙丁')

    def test_save_during_delegate_edit_then_reopen_same_file(self):
        self.assertTrue(self.pc._write_project(str(self.file)))
        editor = self.edit('未離開編輯格')
        self.key(editor, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(Parser.load_project(self.file)[1][0].text, '未離開編輯格')
        self.table.item(0, 3).setText('再修改')
        self.answers['question'].return_value = QMessageBox.StandardButton.Save
        self.assertTrue(self.pc.handle_file_open(self.file))
        self.assertEqual(self.texts()[0], '再修改')

    def test_panning_picks_up_deferred_text_scale(self):
        self.rows[-1].start_time, self.rows[-1].end_time = 9., 9.5
        self.t.set_subtitles(self.rows)
        self.w.show()
        self.t.setFixedSize(420, 230)
        self.app.processEvents()
        self.t.set_zoom_level(3.)
        self.t.centerOn(200., 0.)
        self.app.processEvents()
        first, last = self.t._iter_subtitle_items()
        self.assertEqual(first.current_view_scale, 3.)
        self.t.centerOn(1440., 0.)
        self.app.processEvents()
        self.assertEqual(last.current_view_scale, 3.)

    def test_stale_waveform_after_close_does_not_restore_old_clip(self):
        self.write_wave(2)
        self.assertTrue(self.pc.handle_file_open(self.media))
        old = self.w.audio_worker
        self.assertTrue(old.wait(5000))
        self.pc.close_project()
        self.app.processEvents()
        self.assertIsNone(self.t.waveform_data)
        self.assertEqual(self.t.duration_seconds, 0)

    def test_failed_open_preserves_active_document(self):
        self.file.write_text('{"subtitles":[{"text":"broken"}]}', encoding='utf-8')
        self.assertFalse(self.pc.handle_file_open(self.file))
        self.assertEqual(self.texts(), ['甲乙丙丁', '下句'])
        self.answers['critical'].assert_called_once()
