import sys
import os
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QAction
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QMessageBox, QScrollArea,
    QCheckBox, QComboBox, QGroupBox, QSystemTrayIcon, QMenu
)

from icon_shadow import IconShadowOverlay
from license_manager import LicenseManager
from live_wallpapers import HackerMatrixWidget, VideoWallpaperWidget
from wallpaper_engine import apply_static_wallpapers_via_powershell


def resource_path(relative_path):
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


class MonitorRow(QGroupBox):
    def __init__(self, index, screen, parent=None):
        super().__init__(f"Monitor {index + 1}: {screen.name()}", parent)
        self.index = index
        self.screen = screen
        self.file_path = ""
        self.active_live_widget = None

        geo = screen.geometry()
        layout = QVBoxLayout()

        # Resolution Label
        info_label = QLabel(f"Resolution: {geo.width()}x{geo.height()} at ({geo.x()},{geo.y()})")
        layout.addWidget(info_label)

        # Mode Selector
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("Type:"))
        self.combo_type = QComboBox()
        self.combo_type.addItems(["Static Image", "Video Background (Pro)", "Matrix Hacker Code (Pro)"])
        self.combo_type.currentIndexChanged.connect(self.on_type_changed)
        h_layout.addWidget(self.combo_type)

        h_layout.addWidget(QLabel("Fit Mode:"))
        self.combo_fit = QComboBox()
        self.combo_fit.addItems(["Cover / Fill", "Fit / Contain", "Stretch", "Center"])
        h_layout.addWidget(self.combo_fit)
        layout.addLayout(h_layout)

        # File Chooser
        file_layout = QHBoxLayout()
        self.btn_select = QPushButton("Select File")
        self.btn_select.clicked.connect(self.select_file)
        self.file_label = QLabel("No file selected")

        file_layout.addWidget(self.btn_select)
        file_layout.addWidget(self.file_label)
        layout.addLayout(file_layout)

        self.setLayout(layout)

    def on_type_changed(self, index):
        if index in [1, 2]:  # Video or Matrix
            if not LicenseManager.check_feature_access("live_video"):
                QMessageBox.information(
                    self, "Pro Feature",
                    "Live Video & Hacker Matrix wallpapers are available in the Pro Version!\n\nUpgrade in Microsoft Store to unlock."
                )
                self.combo_type.setCurrentIndex(0)
                return
        self.combo_fit.setEnabled(index == 0)

    def select_file(self):
        is_video = self.combo_type.currentIndex() == 1
        filter_str = "Videos (*.mp4 *.webm)" if is_video else "Images (*.jpg *.jpeg *.png *.bmp)"

        file_path, _ = QFileDialog.getOpenFileName(
            self, f"Select File for Monitor {self.index + 1}", "", filter_str
        )
        if file_path:
            self.file_path = os.path.normpath(file_path)
            self.file_label.setText(os.path.basename(file_path))


class WallpaperApp(QWidget):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.icon_shadow_overlay = None
        self.live_widgets = []
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Multi-Monitor Wallpaper Setter (Pro Ready)")
        self.setWindowIcon(QIcon(resource_path("icon.ico")))
        self.setMinimumWidth(680)

        main_layout = QVBoxLayout()

        # Header Pro Status
        header_layout = QHBoxLayout()
        title_label = QLabel("<b>Desktop Background Manager</b>")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        self.btn_pro = QPushButton("Unlock Pro" if not LicenseManager.is_pro() else "Pro Activated ✓")
        self.btn_pro.setStyleSheet("background-color: #28a745; color: white; font-weight: bold;" if LicenseManager.is_pro() else "background-color: #ffc107; font-weight: bold;")
        self.btn_pro.clicked.connect(self.toggle_pro_demo)
        header_layout.addWidget(self.btn_pro)
        main_layout.addLayout(header_layout)

        # Monitors Scroll Area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        rows_layout = QVBoxLayout()

        screens = QApplication.screens()
        for i, screen in enumerate(screens):
            row = MonitorRow(i, screen)
            self.rows.append(row)
            rows_layout.addWidget(row)

        container.setLayout(rows_layout)
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        # Action Buttons
        self.btn_apply = QPushButton("Apply Wallpapers / Effects")
        self.btn_apply.setStyleSheet("font-weight: bold; background-color: #0078D4; color: white; padding: 10px; font-size: 14px;")
        self.btn_apply.clicked.connect(self.apply_wallpapers)
        main_layout.addWidget(self.btn_apply)

        self.chk_icon_shadow = QCheckBox("Enable icon background / shadow overlay")
        self.chk_icon_shadow.toggled.connect(self.toggle_icon_shadow)
        main_layout.addWidget(self.chk_icon_shadow)

        self.footer_label = QLabel("Developed by UP — ultrapixel.app")
        self.footer_label.setStyleSheet("color: gray; font-size: 11px;")
        self.footer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(self.footer_label)

        self.setLayout(main_layout)

        # System Tray Integration
        self.setup_system_tray()

    def setup_system_tray(self):
        """Configures the system tray icon and context menu."""
        self.tray_icon = QSystemTrayIcon(QIcon(resource_path("icon.ico")), self)
        tray_menu = QMenu()

        open_action = QAction("Open Control Panel", self)
        open_action.triggered.connect(self.restore_window)
        tray_menu.addAction(open_action)

        tray_menu.addSeparator()

        exit_action = QAction("Exit Completely", self)
        exit_action.triggered.connect(self.completely_exit)
        tray_menu.addAction(exit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.on_tray_icon_activated)
        self.tray_icon.show()

    def restore_window(self):
        self.showNormal()
        self.activateWindow()

    def on_tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.restore_window()

    def toggle_pro_demo(self):
        current = LicenseManager.is_pro()
        LicenseManager.set_pro_status(not current)
        self.btn_pro.setText("Pro Activated ✓" if LicenseManager.is_pro() else "Unlock Pro")
        self.btn_pro.setStyleSheet("background-color: #28a745; color: white; font-weight: bold;" if LicenseManager.is_pro() else "background-color: #ffc107; font-weight: bold;")

    def toggle_icon_shadow(self, checked):
        if checked:
            if self.icon_shadow_overlay is None:
                self.icon_shadow_overlay = IconShadowOverlay()
            self.icon_shadow_overlay.start()
        else:
            if self.icon_shadow_overlay is not None:
                self.icon_shadow_overlay.stop()

    def clear_live_widgets(self):
        for w in self.live_widgets:
            if hasattr(w, "stop"):
                w.stop()
            else:
                w.close()
        self.live_widgets.clear()

    def closeEvent(self, event):
        """Hides window to tray if live wallpapers/shadows are active, instead of closing."""
        if self.live_widgets or (self.icon_shadow_overlay and self.icon_shadow_overlay.isVisible()):
            event.ignore()
            self.hide()
            self.tray_icon.showMessage(
                "Multi-Monitor Wallpaper Setter",
                "App is running in the background to maintain live effects.",
                QSystemTrayIcon.MessageIcon.Information,
                2000
            )
        else:
            self.completely_exit()

    def completely_exit(self):
        """Stops all overlays/wallpapers and terminates the application cleanly."""
        self.clear_live_widgets()
        if self.icon_shadow_overlay is not None:
            self.icon_shadow_overlay.stop()
        QApplication.quit()

    def apply_wallpapers(self):
        self.clear_live_widgets()
        static_data = []

        for row in self.rows:
            mode_type = row.combo_type.currentIndex()

            if mode_type == 0:  # Static Image
                if row.file_path:
                    static_data.append({
                        "screen": row.screen,
                        "path": row.file_path,
                        "mode": row.combo_fit.currentText().split(" / ")[0]
                    })
            elif mode_type == 1:  # Live Video
                if row.file_path and os.path.exists(row.file_path):
                    v_widget = VideoWallpaperWidget(row.screen, row.file_path)
                    v_widget.start()
                    self.live_widgets.append(v_widget)
            elif mode_type == 2:  # Matrix Code
                m_widget = HackerMatrixWidget(row.screen)
                m_widget.show()
                self.live_widgets.append(m_widget)

        if static_data:
            success, msg = apply_static_wallpapers_via_powershell(static_data)
            if not success:
                QMessageBox.critical(self, "Error", f"Failed applying static wallpapers:\n{msg}")
                return

        QMessageBox.information(self, "Success", "Wallpapers and live effects applied successfully!")

if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        myappid = "UP.UltraPixel.DualMonitorWallpaperSetter.1"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource_path("icon.ico")))
    window = WallpaperApp()
    window.show()
    sys.exit(app.exec())