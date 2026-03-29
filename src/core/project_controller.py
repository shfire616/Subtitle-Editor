import os
import json
from PyQt6.QtWidgets import QFileDialog, QMessageBox
from core.subtitle_parser import SubtitleParser, Subtitle
from core.workers import AudioExtractionWorker

class ProjectController:
    def __init__(self, main_window):
        self.window = main_window
        self.settings = main_window.settings

    def handle_file_open(self, file_path):
        file_path = str(file_path) # Ensure it's string (dragging drops QUrl sometimes converted)
        if not file_path:
            return
        ext = os.path.splitext(file_path)[1].lower()
        if file_path.endswith('.sep'):
            self.load_project(file_path)
        elif ext in ['.mp4', '.mkv', '.avi', '.mov', '.mp3', '.wav', '.flac', '.aac', '.m4a', '.ogg']:
            self.load_video_new_project(file_path)
        elif ext == '.srt':
            self.load_subtitles(file_path, is_import=True)
        else:
            QMessageBox.warning(self.window, "Unsupported File", f"File type '{ext}' is not supported.")
            return
        self.window.menu_manager.add_recent_file(file_path)

    def load_project(self, path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            video_path = data.get('video_path', '')
            if not os.path.exists(video_path):
                rel = os.path.join(os.path.dirname(path), os.path.basename(video_path))
                if os.path.exists(rel):
                    video_path = rel
                else:
                    QMessageBox.warning(self.window, "Error", f"Video file not found:\n{video_path}")
                    return

            self.load_video_new_project(video_path, reset=True)
            self.window.current_file_path = path
            
            subs = []
            for s in data.get('subtitles', []):
                subs.append(Subtitle(s['index'], s['start_time'], s['end_time'], s['text']))
            self.window.subtitles = subs
            self.window.timeline.set_subtitles(self.window.subtitles)
            self.window.list_view.populate(self.window.subtitles)
            self.window.history.clear()
            self.window.history.set_initial_state(self.window.subtitles)
            self.window.is_dirty = False
            
            if 'playhead_time' in data:
                self.window.player.seek(data['playhead_time'])
            if 'timeline_zoom' in data:
                 self.window.timeline.set_zoom_level(data['timeline_zoom'])
            
            self.window.update_window_title()
            
        except Exception as e:
            QMessageBox.critical(self.window, "Error", f"Failed to load project: {e}")

    def load_video_new_project(self, video_path, reset=True):
        if reset:
            self.window.player.reset()
            self.window.subtitles = []
            self.window.timeline.set_subtitles([])
            self.window.list_view.populate([])
            self.window.history.clear()
            self.window.current_file_path = None
            self.window.is_dirty = False
            self.window.update_window_title()
            
        self.window.video_path = video_path
        self.window.player.load_video(video_path)
        
        # We need to keep a reference to the worker so it doesn't get GC'd
        self.window.audio_worker = AudioExtractionWorker(video_path)
        self.window.audio_worker.finished.connect(self.window.on_waveform_ready)
        self.window.audio_worker.start()

    def load_subtitles(self, srt_path, is_import=True):
        try:
            subs = SubtitleParser.parse_srt(srt_path)
            self.window.subtitles = subs
            self.window.timeline.set_subtitles(self.window.subtitles)
            self.window.list_view.populate(self.window.subtitles)
            self.window.history.set_initial_state(self.window.subtitles)
            
            if is_import:
                self.window.current_file_path = None
                self.window.is_dirty = True
                self.window.setWindowTitle(f"Sub Editor - Untitled (Imported from {os.path.basename(srt_path)}) *")
            else:
                self.window.current_file_path = srt_path
                self.window.is_dirty = False
                self.window.update_window_title()
        except Exception as e:
            QMessageBox.critical(self.window, "Error", f"Failed to load subtitles: {e}")

    def save_file(self):
        if self.window.current_file_path and self.window.current_file_path.endswith('.sep'):
            self._write_project(self.window.current_file_path)
        else:
            # First time save: Try to auto-name based on video
            if hasattr(self.window, 'video_path') and self.window.video_path:
                video_dir = os.path.dirname(self.window.video_path)
                video_name = os.path.splitext(os.path.basename(self.window.video_path))[0]
                auto_path = os.path.join(video_dir, f"{video_name}.sep")
                
                if os.path.exists(auto_path):
                     self._write_project(auto_path)
                else:
                    self._write_project(auto_path)
            else:
                self.save_file_as()

    def save_file_as(self):
        path, _ = QFileDialog.getSaveFileName(self.window, "Save Project", "", "Sub Editor Project (*.sep)")
        if path:
            if not path.endswith('.sep'):
                path += '.sep'
            self._write_project(path)

    def _write_project(self, file_path):
        try:
            vid_path = self.window.video_path if hasattr(self.window, 'video_path') else None
            playhead_time, timeline_zoom = self.window._capture_view_state()
            
            SubtitleParser.save_project(
                file_path,
                vid_path,
                self.window.subtitles,
                playhead_time=playhead_time,
                timeline_zoom=timeline_zoom,
            )
            
            self.window.current_file_path = file_path
            self.window.menu_manager.add_recent_file(file_path)
            self.window.is_dirty = False
            self.window.update_window_title()
            self.window._show_toast("Saved")
        except Exception as e:
            QMessageBox.critical(self.window, "Error", f"Could not save project:\n{e}")

    def perform_autosave(self):
        if self.window.is_dirty and self.window.subtitles:
            try:
                temp_dir = os.path.join(os.path.expanduser("~"), ".subeditor_autosave")
                os.makedirs(temp_dir, exist_ok=True)
                autosave_path = os.path.join(temp_dir, "autosave.sep")
                vid_path = self.window.video_path if hasattr(self.window, 'video_path') else None
                playhead_time, timeline_zoom = self.window._capture_view_state()
                SubtitleParser.save_project(
                    autosave_path,
                    vid_path,
                    self.window.subtitles,
                    playhead_time=playhead_time,
                    timeline_zoom=timeline_zoom,
                )
            except Exception as e:
                print(f"Auto-save failed: {e}")

    def check_autosave_recovery(self):
        temp_dir = os.path.join(os.path.expanduser("~"), ".subeditor_autosave")
        autosave_path = os.path.join(temp_dir, "autosave.sep")
        
        if os.path.exists(autosave_path):
            reply = QMessageBox.question(
                self.window, "Auto-Save Recovery",
                "The application was not closed properly. Would you like to recover your unsaved work?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                self.load_project(autosave_path)
                self.window.current_file_path = None
                self.window.is_dirty = True
                self.window.setWindowTitle("Sub Editor - Recovered Project *")
            
            try:
                os.remove(autosave_path)
            except Exception:
                pass

    def import_srt_dialog(self):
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
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                QMessageBox.information(self.window, "Success", f"SRT exported to:\n{path}")
            except Exception as e:
                QMessageBox.critical(self.window, "Error", f"Export failed: {e}")
    
    def export_txt(self):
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
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(content)
                QMessageBox.information(self.window, "Success", f"Text exported to:\n{path}")
            except Exception as e:
                QMessageBox.critical(self.window, "Error", f"Export failed: {e}")

    def confirm_close_project(self):
        if self.window.is_dirty and self.window.subtitles:
            reply = QMessageBox.question(
                self.window, "Unsaved Changes",
                "You have unsaved changes. Would you like to save them?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save
            )

            if reply == QMessageBox.StandardButton.Save:
                self.save_file()
                if self.window.is_dirty: # Save failed or cancelled
                    return False
            elif reply == QMessageBox.StandardButton.Cancel:
                return False
        return True

    def close_project(self):
        if not self.confirm_close_project():
            return

        self.window.player.reset()
        if self.window.audio_only_enabled:
            self.window.btn_audio_only.setChecked(False)
            self.window.audio_only_enabled = False
        
        self.window.subtitles = []
        self.window.history.clear() # Reset history
        self.window.current_file_path = None
        self.window.video_path = None
        self.window.is_dirty = False
        
        self.window.timeline.set_waveform_data(0, [], 0)
        self.window.timeline.set_subtitles([])
        self.window.list_view.populate([])
        self.window.edit_field.clear()
        
        self.window.setWindowTitle("Sub Editor")
        self.window._show_toast("Project Closed")
