import os
import random
import ctypes
import ctypes.wintypes as wt
from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QPainter, QColor, QFont
from PyQt6.QtWidgets import QWidget
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtMultimediaWidgets import QVideoWidget

user32 = ctypes.windll.user32

SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long)
    ]


def get_workerw():
    """Finds or spawns the Windows WorkerW window behind icons."""
    progman = user32.FindWindowW("Progman", None)
    result = ctypes.c_ulong()
    user32.SendMessageTimeoutW(
        progman, 0x052C, 0, 0, 0x0002, 1000, ctypes.byref(result)
    )

    workerw = 0

    def enum_windows_proc(top_hwnd, lparam):
        nonlocal workerw
        defview = user32.FindWindowExW(top_hwnd, 0, "SHELLDLL_DefView", None)
        if defview:
            workerw = user32.FindWindowExW(0, top_hwnd, "WorkerW", None)
            return False
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(
        ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p
    )
    user32.EnumWindows(WNDENUMPROC(enum_windows_proc), 0)

    return workerw if workerw else progman


def refresh_desktop():
    """Forces Windows Explorer to repaint the desktop surface."""
    user32.SystemParametersInfoW(20, 0, None, 1)


def attach_window_to_screen(hwnd: int, screen):
    """
    Attaches the window to WorkerW and maps it converting global virtual screen
    coordinates to WorkerW client coordinates.
    """
    parent_hwnd = get_workerw()
    
    # 1. Convert WorkerW top-left to screen relative coordinates
    parent_rect = RECT()
    user32.GetWindowRect(parent_hwnd, ctypes.byref(parent_rect))
    
    geo = screen.geometry()
    
    # Calculate offset relative to WorkerW canvas
    rel_x = geo.x() - parent_rect.left
    rel_y = geo.y() - parent_rect.top
    width = geo.width()
    height = geo.height()

    # 2. Set Parent
    user32.SetParent(hwnd, parent_hwnd)

    # 3. Position precisely relative to WorkerW
    user32.SetWindowPos(
        hwnd, 0,
        rel_x, rel_y, width, height,
        SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW
    )


class HackerMatrixWidget(QWidget):
    def __init__(self, screen, parent=None):
        super().__init__(parent)
        self.screen_obj = screen
        geo = screen.geometry()

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.resize(geo.width(), geo.height())

        self.font_size = 14
        self.columns = max(1, geo.width() // self.font_size)
        self.drops = [random.randint(-20, 0) for _ in range(self.columns)]
        self.chars = "0123456789ABCDEFｦｱｳｴｵｶｷｹｺｻｼｽｾｿﾀﾂﾃﾅﾆヌネハヒホマミムメモヤユヨラリレ"

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

    def showEvent(self, event):
        super().showEvent(event)
        attach_window_to_screen(int(self.winId()), self.screen_obj)

    def stop(self):
        self.timer.stop()
        hwnd = int(self.winId())
        user32.SetParent(hwnd, 0)
        self.hide()
        self.close()
        self.deleteLater()
        refresh_desktop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 40))
        painter.setFont(QFont("Consolas", self.font_size, QFont.Weight.Bold))

        for i in range(len(self.drops)):
            char = random.choice(self.chars)
            x = i * self.font_size
            y = self.drops[i] * self.font_size

            painter.setPen(QColor(255, 255, 255))
            painter.drawText(x, y, char)

            painter.setPen(QColor(0, 255, 70))
            painter.drawText(x, y - self.font_size, random.choice(self.chars))

            if y > self.height() and random.random() > 0.975:
                self.drops[i] = 0
            self.drops[i] += 1


class VideoWallpaperWidget(QWidget):
    def __init__(self, screen, video_path, parent=None):
        super().__init__(parent)
        self.screen_obj = screen
        geo = screen.geometry()

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.resize(geo.width(), geo.height())

        self.video_widget = QVideoWidget(self)
        self.video_widget.resize(geo.width(), geo.height())
        self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.IgnoreAspectRatio)

        self.media_player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(0)

        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_widget)
        self.media_player.setSource(QUrl.fromLocalFile(video_path))
        self.media_player.setLoops(QMediaPlayer.Loops.Infinite)

    def start(self):
        self.show()
        attach_window_to_screen(int(self.winId()), self.screen_obj)
        self.media_player.play()

    def stop(self):
        self.media_player.stop()
        hwnd = int(self.winId())
        user32.SetParent(hwnd, 0)
        self.hide()
        self.close()
        self.deleteLater()
        refresh_desktop()

    
    def close_all_live_wallpapers():
        #   تمام پنجره‌های والپیپر زنده متصل به WorkerW را می‌بندد.
        parent_hwnd = get_workerw()
        if not parent_hwnd:
            return

        current_pid = os.getpid()

    def enum_child_proc(hwnd, lparam):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == current_pid:
            user32.SendMessageW(hwnd, 0x0010, 0, 0)  # ارسال دستور WM_CLOSE
        return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        user32.EnumChildWindows(parent_hwnd, WNDENUMPROC(enum_child_proc), 0)
        refresh_desktop()