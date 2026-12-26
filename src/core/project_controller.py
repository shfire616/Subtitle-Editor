import math
import os
from pathlib import Path
from uuid import uuid4

from PyQt6.QtWidgets import QFileDialog, QMessageBox

from core.subtitle_parser import SubtitleParser, atomic_write
from core.workers import AudioExtractionWorker


class ProjectController:
    def __init__(self, main_window):
        self.window = main_window
        self.settings = main_window.settings
        self.recovery_dir = Path.home() / '.subeditor_autosave'
        self.autosave_path = None
        self.workers = []

    def handle_file_open(self, file_path):
        if not file_path:
            return False
        path = str(file_path)
        ext = Path(path).suffix.lower()
        if not os.path.isfile(path):
            QMessageBox.warning(self.window, 'Open', f'File not found:\n{path}')
            return False
        if ext == '.sep':
            loaded = self.load_project(path)
        elif ext == '.srt':
            loaded = self.load_subtitles(path)
        elif ext in {'.mp4', '.mkv', '.avi', '.mov', '.mp3', '.wav', '.flac', '.aac', '.m4a', '.ogg'}:
            if not self.confirm_close_project():
                return False
            # Direct media opens may import the sidecar. A .sep always owns its rows.
            sidecar = Path(path).with_suffix('.srt')
            try:
                subs = SubtitleParser.parse_srt(sidecar) if sidecar.is_file() else []
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self.window, 'Open Subtitles', f'{sidecar}: {exc}')
                return False
            self.load_video_new_project(path)
            if subs:
                self.window.subtitles = subs
                self.window.list_view.populate(subs)
                self.window.history.set_initial_state(subs)
            loaded = True
        else:
            QMessageBox.warning(self.window, 'Unsupported File', f"File type '{ext}' is not supported.")
            return False
        if loaded:
            self.window.menu_manager.add_recent_file(path)
        return loaded

    def load_project(self, path):
        # If Save is chosen for the same path, read the newly saved version.
        if not self.confirm_close_project():
            return False
        # Validate before replacing the current document, including on recovery.
        try:
            video, subs, view = SubtitleParser.load_project(path)
            if video and not os.path.isfile(video):
                relative = Path(path).parent / Path(video).name
                if not relative.is_file():
                    QMessageBox.warning(self.window, 'Open Project', f'Video file not found:\n{video}')
                    return False
                video = str(relative)
            for sub in subs:
                if not (isinstance(sub.text, str) and isinstance(sub.index, int)
                        and math.isfinite(sub.start_time) and math.isfinite(sub.end_time)):
                    raise ValueError('Invalid subtitle data')
            pos, zoom = float(view['playhead_time']), float(view['timeline_zoom'])
            if not (math.isfinite(pos) and math.isfinite(zoom) and zoom > 0):
                raise ValueError('Invalid timeline settings')
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
            QMessageBox.critical(self.window, 'Open Project', f'Failed to load project: {exc}')
            return False
        self.load_video_new_project(video or None)
        w = self.window
        w.current_file_path = str(path)
        w.subtitles = subs
        w.list_view.populate(subs)
        w.history.set_initial_state(subs)
        if video:
            w._pending_timeline_zoom = zoom
            w._pending_playhead_time = pos
            w.player.seek(pos)
        else:
            w.timeline.set_zoom_level(zoom)
        w.update_window_title()
        return True

    def _reset(self):
        w = self.window
        self.clear_autosave()
        w.audio_worker = None
        w.audio_controller.reset()
        w._pending_timeline_zoom = w._pending_playhead_time = None
        w._last_preview_index = None
        w.selected_sub_item = None
        w.subtitles = []
        w.current_file_path = w.video_path = None
        w.is_dirty = False
        w.history.clear()
        w.player.reset()
        w.timeline.set_waveform_data(0, None, 0)
        w.list_view.populate([])
        w.edit_field.clear()
        w.update_window_title()

    def track_worker(self, worker):
        # Keep references until QThread has stopped, even across rapid media changes.
        self.workers = [thread for thread in self.workers if thread.isRunning()]
        self.workers.append(worker)
        worker.start()

    def load_video_new_project(self, video_path):
        self._reset()
        if video_path:
            self.window.video_path = video_path
            self.window.player.load_video(video_path)
            worker = self.window.audio_worker = AudioExtractionWorker(video_path)
            worker.finished.connect(self.window.on_waveform_ready)
            self.track_worker(worker)

    def load_subtitles(self, srt_path, is_import=True):
        try:
            subs = SubtitleParser.parse_srt(srt_path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self.window, 'Error', f'Failed to load subtitles: {exc}')
            return False
        if not self.confirm_close_project():
            return False
        self.clear_autosave()
        w = self.window
        w.subtitles = subs
        w.timeline.set_subtitles(subs)
        w.list_view.populate(subs)
        w.history.set_initial_state(subs)
        w.current_file_path = None
        w.is_dirty = is_import
        if is_import:
            w.history.saved_snapshot = None
        w.update_window_title()
        return True

    def save_file(self):
        w = self.window
        if w.current_file_path and w.current_file_path.lower().endswith('.sep'):
            return self._write_project(w.current_file_path)
        if w.video_path:
            suggested = Path(w.video_path).with_suffix('.sep')
            if not suggested.exists():
                return self._write_project(str(suggested), replace=False)
        return self.save_file_as()

    def save_file_as(self):
        video = self.window.video_path
        suggested = str(Path(video).with_suffix('.sep')) if video else ''
        path, _ = QFileDialog.getSaveFileName(
            self.window, 'Save Project', suggested, 'Sub Editor Project (*.sep)',
            options=QFileDialog.Option.DontConfirmOverwrite)
        if not path:
            return False
        if not path.lower().endswith('.sep'):
            path += '.sep'
        exists = os.path.exists(path)
        if exists:
            answer = QMessageBox.question(
                self.window, 'Replace Project?', f'Replace this existing project?\n{path}',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return False
        return self._write_project(path, replace=exists)

    def _write_project(self, file_path, *, replace=True):
        w = self.window
        w.finish_editing()
        try:
            SubtitleParser.save_project(file_path, w.video_path, w.subtitles,
                                        *w._capture_view_state(), replace=replace)
        except (OSError, TypeError, ValueError) as exc:
            QMessageBox.critical(w, 'Error', f'Could not save project:\n{exc}')
            return False
        w.current_file_path = str(file_path)
        w.history.mark_saved()
        w.is_dirty = False
        w.update_window_title()
        self.clear_autosave()
        w.menu_manager.add_recent_file(str(file_path))
        w._show_toast('Saved')
        return True

    def perform_autosave(self):
        w = self.window
        if not w.is_dirty:
            return
        try:
            self.recovery_dir.mkdir(parents=True, exist_ok=True)
            if self.autosave_path is None:
                self.autosave_path = self.recovery_dir / f'autosave-{uuid4().hex}.sep'
            SubtitleParser.save_project(self.autosave_path, w.video_path, w.subtitles,
                                        *w._capture_view_state())
        except (OSError, TypeError, ValueError) as exc:
            w._show_toast(f'Auto-save failed: {exc}')

    def clear_autosave(self):
        # Only remove our own draft after Save or an explicit discard.
        if self.autosave_path is not None:
            try:
                if str(self.autosave_path) != self.window.current_file_path:
                    self.autosave_path.unlink(missing_ok=True)
            except OSError as exc:
                print(f'Could not clear draft: {exc}')
            self.autosave_path = None

    def check_autosave_recovery(self):
        # Also recognise legacy autosave.sep. Never discard on failure or on No.
        if self.window.is_dirty or self.window.current_file_path or self.window.video_path:
            return
        try:
            drafts = sorted(self.recovery_dir.glob('autosave*.sep'),
                            key=lambda f: f.stat().st_mtime_ns, reverse=True)
        except OSError as exc:
            self.window._show_toast(f'Cannot check recovery: {exc}')
            return
        for draft in drafts:
            reply = QMessageBox.question(
                self.window, 'Auto-Save Recovery', f'Recover unsaved project?\n{draft}',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes or not self.load_project(draft):
                continue
            self.autosave_path = draft
            self.window.current_file_path = None
            self.window.history.saved_snapshot = None
            self.window.is_dirty = True
            self.window.setWindowTitle('Sub Editor - Recovered Project *')
            break

    def import_srt_dialog(self):
        self.window.finish_editing()
        path, _ = QFileDialog.getOpenFileName(self.window, "Import SRT", "", "SRT Files (*.srt)")
        if path:
            try:
                new_subs = SubtitleParser.parse_srt(path)
                self.window.subtitles.extend(new_subs)
                self.window.subtitles.sort(key=lambda s: s.start_time)
                for i, s in enumerate(self.window.subtitles):
                    s.index = i + 1
                self.window.timeline.set_subtitles(self.window.subtitles)
                self.window.list_view.populate(self.window.subtitles)
                self.window.commit_history()
            except Exception as e:
                QMessageBox.critical(self.window, "Error", f"Import failed: {e}")

    def export_final_srt(self):
        self.window.finish_editing()
        # Infer path from video
        video_path = getattr(self.window, 'video_path', None)
        default_name = ""
        if video_path:
             video_dir = os.path.dirname(video_path)
             video_name = os.path.splitext(os.path.basename(video_path))[0]
             default_name = os.path.join(video_dir, f"{video_name}.srt")

        path, _ = QFileDialog.getSaveFileName(self.window, "Export SRT", default_name, "SRT Files (*.srt)")
        if path:
            try:
                content = SubtitleParser.to_srt(self.window.subtitles)
                atomic_write(path, content)
                QMessageBox.information(self.window, "Success", f"SRT exported to:\n{path}")
            except Exception as e:
                QMessageBox.critical(self.window, "Error", f"Export failed: {e}")
    
    def export_txt(self):
        self.window.finish_editing()
         # Similar to export_final_srt
        video_path = getattr(self.window, 'video_path', None)
        default_name = ""
        if video_path:
             video_dir = os.path.dirname(video_path)
             video_name = os.path.splitext(os.path.basename(video_path))[0]
             default_name = os.path.join(video_dir, f"{video_name}.txt")

        path, _ = QFileDialog.getSaveFileName(self.window, "Export Text", default_name, "Text Files (*.txt)")
        if path:
            try:
                content = SubtitleParser.to_txt(self.window.subtitles)
                atomic_write(path, content)
                QMessageBox.information(self.window, "Success", f"Text exported to:\n{path}")
            except Exception as e:
                QMessageBox.critical(self.window, "Error", f"Export failed: {e}")

    def confirm_close_project(self):
        self.window.finish_editing()
        if self.window.is_dirty:
            reply = QMessageBox.question(
                self.window, "Unsaved Changes",
                "You have unsaved changes. Would you like to save them?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save
            )

            if reply == QMessageBox.StandardButton.Save:
                return self.save_file()
            elif reply == QMessageBox.StandardButton.Cancel:
                return False
        return True

    def close_project(self):
        if not self.confirm_close_project():
            return

        self._reset()
        self.window.setWindowTitle('Sub Editor')
        self.window._show_toast('Project Closed')
