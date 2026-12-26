from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtGui import QAction
import os
from utils.version import VERSION
from ui.dialogs.max_chars_dialog import MaxCharsDialog
from ui.dialogs.font_settings_dialog import FontSettingsDialog
from ui.dialogs.advanced_settings_dialog import AdvancedSettingsDialog

class MenuManager:
    def __init__(self, main_window):
        self.window = main_window
        self.settings = main_window.settings
        self.recent_menu = None
        self.action_merge_space = None
        # Versions
        self.VERSION = VERSION
        self.COPYRIGHT = "Copyright © 2025 William Tam"

    def create_menu_bar(self):
        menubar = self.window.menuBar()
        
        # --- File Menu ---
        file_menu = menubar.addMenu("File")
        
        open_action = QAction("Open Project...", self.window)
        open_action.setShortcut("Ctrl+O")
        # Connect to window wrapper or controller directly?
        # Controller is safer if window wrapper doesn't exist.
        open_action.triggered.connect(self.window.open_file_dialog)
        file_menu.addAction(open_action)
        
        self.recent_menu = file_menu.addMenu("Open Recent")
        self.update_recent_files_menu()
        
        file_menu.addSeparator()
        
        save_action = QAction("Save Project", self.window)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.window.project_controller.save_file)
        file_menu.addAction(save_action)
        
        save_as_action = QAction("Save Project As...", self.window)
        save_as_action.setShortcut("Ctrl+Shift+S")
        save_as_action.triggered.connect(self.window.project_controller.save_file_as)
        file_menu.addAction(save_as_action)
        
        file_menu.addSeparator()
        
        import_srt_action = QAction("Import SRT...", self.window)
        import_srt_action.triggered.connect(self.window.project_controller.import_srt_dialog)
        file_menu.addAction(import_srt_action)
        
        export_action = QAction("Export SRT...", self.window)
        export_action.setShortcut("Ctrl+E")
        export_action.triggered.connect(self.window.project_controller.export_final_srt)
        file_menu.addAction(export_action)
        
        export_txt_action = QAction("Export Text...", self.window)
        export_txt_action.triggered.connect(self.window.project_controller.export_txt)
        file_menu.addAction(export_txt_action)
        
        file_menu.addSeparator()
        
        close_action = QAction("Close Project", self.window)
        close_action.triggered.connect(self.window.project_controller.close_project)
        file_menu.addAction(close_action)

        # --- Options Menu ---
        options_menu = menubar.addMenu("Options")
        
        self.action_merge_space = QAction("Add Space when Merging", self.window)
        self.action_merge_space.setCheckable(True)
        self.action_merge_space.setChecked(self.window.merge_with_space)
        self.action_merge_space.triggered.connect(self.window.toggle_merge_space)
        options_menu.addAction(self.action_merge_space)
        
        options_menu.addSeparator()
        
        chars_action = QAction("Set Character Limits...", self.window)
        chars_action.triggered.connect(self.show_max_chars_settings)
        options_menu.addAction(chars_action)
        
        fonts_action = QAction("Set Font Sizes...", self.window)
        fonts_action.triggered.connect(self.show_font_settings)
        options_menu.addAction(fonts_action)
        
        adv_action = QAction("Advanced Settings...", self.window)
        adv_action.triggered.connect(self.show_advanced_settings)
        options_menu.addAction(adv_action)

        # --- Help Menu ---
        help_menu = menubar.addMenu("Help")
        
        about_action = QAction("About Sub Editor", self.window)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
        
        help_action = QAction("Shortcuts & Controls", self.window)
        help_action.triggered.connect(self.show_help)
        help_menu.addAction(help_action)

        selection_menu = menubar.addMenu("Selection")
        
        select_all_action = QAction("Select All", self.window)
        select_all_action.setShortcut("Ctrl+A")
        select_all_action.triggered.connect(self.window.shortcut_manager._select_all)
        selection_menu.addAction(select_all_action)
        
        selection_menu.addSeparator()
        
        select_after_action = QAction("Select All After Playhead", self.window)
        select_after_action.setShortcut("Ctrl+Shift+A")
        select_after_action.triggered.connect(self.window.timeline.select_blocks_after_playhead)
        selection_menu.addAction(select_after_action)
        
        select_before_action = QAction("Select All Before Playhead", self.window)
        select_before_action.setShortcut("Ctrl+Shift+B")
        select_before_action.triggered.connect(self.window.timeline.select_blocks_before_playhead)
        selection_menu.addAction(select_before_action)

    def update_recent_files_menu(self):
        if not self.recent_menu: return
        self.recent_menu.clear()
        files = self.settings.value("recent_files", [], type=list)
        for f in files:
            a = QAction(os.path.basename(f), self.window)
            a.triggered.connect(lambda checked, p=f: self.window.open_recent_file(p))
            self.recent_menu.addAction(a)
        self.recent_menu.addSeparator()
        clear_a = QAction("Clear Recent", self.window)
        clear_a.triggered.connect(self.clear_recent_files)
        self.recent_menu.addAction(clear_a)

    def clear_recent_files(self):
        self.settings.remove("recent_files")
        self.update_recent_files_menu()

    def add_recent_file(self, path):
        files = self.settings.value("recent_files", [], type=list)
        if path in files: files.remove(path)
        files.insert(0, path)
        self.settings.setValue("recent_files", files[:10])
        self.update_recent_files_menu()

    # --- Dialog Logic Moved Here ---

    def show_max_chars_settings(self):
        dialog = MaxCharsDialog(self.window.max_chars_cjk, self.window.max_chars_latin, self.window)
        if dialog.exec():
            cjk_val, latin_val = dialog.get_values()
            if cjk_val is not None and latin_val is not None:
                self.window.max_chars_cjk = cjk_val
                self.window.max_chars_latin = latin_val
                self.settings.setValue("max_chars_cjk", cjk_val)
                self.settings.setValue("max_chars_latin", latin_val)
                self.window.list_view.set_max_chars_limits(latin_val, cjk_val)

    def show_font_settings(self):
        dialog = FontSettingsDialog(self.window.ui_font_size, self.window.list_font_size, self.window.timeline_font_size, self.window)
        if dialog.exec():
            ui_val, list_val, timeline_val = dialog.get_values()
            if ui_val is not None:
                self.window.ui_font_size = ui_val
                self.window.list_font_size = list_val
                self.window.timeline_font_size = timeline_val

                self.settings.setValue("ui_font_size", ui_val)
                self.settings.setValue("list_font_size", list_val)
                self.settings.setValue("timeline_font_size", timeline_val)

                self.window.apply_ui_font()
                self.window.list_view.set_font_size(list_val)
                # Need to update timeline items
                from ui.widgets.subtitle_item import SubtitleItem
                for item in self.window.timeline.scene.items():
                    if isinstance(item, SubtitleItem):
                        item.set_font_size(timeline_val)

    def show_advanced_settings(self):
        dialog = AdvancedSettingsDialog(
            self.window.pre_roll_ms,
            self.window.pre_roll_timeout_ms,
            self.window.audio_only_sample_rate,
            self.window.audio_only_compression_level,
            self.window,
        )
        if dialog.exec():
            pre_roll_ms, pre_roll_timeout_ms, sample_rate, flac_compression = dialog.get_values()
            if None in (pre_roll_ms, pre_roll_timeout_ms, sample_rate, flac_compression):
                QMessageBox.warning(self.window, "Advanced Settings", "Please enter valid integer values.")
                return
            if pre_roll_ms < 0 or pre_roll_timeout_ms < 0 or sample_rate <= 0:
                QMessageBox.warning(self.window, "Advanced Settings", "Values must be non-negative, and sample rate must be positive.")
                return
            flac_compression = max(0, min(12, flac_compression))
            
            self.window.pre_roll_ms = pre_roll_ms
            self.window.pre_roll_timeout_ms = pre_roll_timeout_ms
            self.window.audio_only_sample_rate = sample_rate
            self.window.audio_only_compression_level = flac_compression
            
            self.settings.setValue("pre_roll_ms", pre_roll_ms)
            self.settings.setValue("pre_roll_timeout_ms", pre_roll_timeout_ms)
            self.settings.setValue("audio_only_sample_rate", sample_rate)
            self.settings.setValue("audio_only_compression_level", flac_compression)
            
            self.window.player.set_pre_roll_settings(pre_roll_ms, pre_roll_timeout_ms)

    def show_about(self):
        msg = (
            f"Sub Editor  v{self.VERSION}\n"
            f"{self.COPYRIGHT}\n\n"
            "A fast, visual subtitle editor with waveform timeline.\n"
            "Built by a real subtitle editor — for people who care about timing.\n\n"
            "github.com/shfire616/Subtitle-Editor"
        )
        QMessageBox.about(self.window, "About Sub Editor", msg)

    def show_help(self):
        msg = ("Shortcuts:\nSpace: Play/Pause\nS: Split\nD: Add Blank\n"
               "Ctrl+M: Merge\nCtrl+F: Find/Replace\nCtrl+E: Export SRT\n"
               "Ctrl+Z/Y: Undo/Redo\nCtrl+A: Select All\n"
               "T: Toggle List\nK/L: Speed -/+\nDel: Delete")
        QMessageBox.information(self.window, "Controls", msg)
