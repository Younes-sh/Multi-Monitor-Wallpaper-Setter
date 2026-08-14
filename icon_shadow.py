import ctypes
import ctypes.wintypes as wt
from PyQt6.QtCore import Qt, QTimer, QRect
from PyQt6.QtGui import QPainter, QColor, QPainterPath, QGuiApplication
from PyQt6.QtWidgets import QWidget

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

LVM_FIRST = 0x1000
LVM_GETITEMCOUNT = LVM_FIRST + 4
LVM_GETITEMRECT = LVM_FIRST + 14
LVIR_BOUNDS = 0

PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04

HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _find_listview():
    result = [0]

    def enum_worker(hwnd, lparam):
        defview = user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None)
        if defview:
            lv = user32.FindWindowExW(defview, 0, "SysListView32", "FolderView")
            if lv:
                result[0] = lv
                return False
        return True

    wndenumproc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user32.EnumWindows(wndenumproc(enum_worker), 0)

    if not result[0]:
        progman = user32.FindWindowW("Progman", None)
        if progman:
            defview = user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None)
            if defview:
                result[0] = user32.FindWindowExW(defview, 0, "SysListView32", "FolderView")

    return result[0]


def get_icon_rects():
    hwnd_lv = _find_listview()
    if not hwnd_lv:
        return []

    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd_lv, ctypes.byref(pid))
    h_process = kernel32.OpenProcess(
        PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION,
        False, pid.value
    )
    if not h_process:
        return []

    rects = []
    try:
        count = user32.SendMessageW(hwnd_lv, LVM_GETITEMCOUNT, 0, 0)
        remote_rect = kernel32.VirtualAllocEx(
            h_process, None, ctypes.sizeof(RECT), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE
        )
        if remote_rect:
            local_rect = RECT()
            for i in range(count):
                local_rect.left = LVIR_BOUNDS
                kernel32.WriteProcessMemory(
                    h_process, remote_rect, ctypes.byref(local_rect), ctypes.sizeof(RECT), None
                )
                user32.SendMessageW(hwnd_lv, LVM_GETITEMRECT, i, remote_rect)
                kernel32.ReadProcessMemory(
                    h_process, remote_rect, ctypes.byref(local_rect), ctypes.sizeof(RECT), None
                )
                rects.append(QRect(
                    local_rect.left, local_rect.top,
                    local_rect.right - local_rect.left,
                    local_rect.bottom - local_rect.top
                ))
            kernel32.VirtualFreeEx(h_process, remote_rect, 0, MEM_RELEASE)

        origin = wt.POINT(0, 0)
        user32.ClientToScreen(hwnd_lv, ctypes.byref(origin))
        rects = [r.translated(origin.x, origin.y) for r in rects]
    finally:
        kernel32.CloseHandle(h_process)

    return rects


class IconShadowOverlay(QWidget):
    def __init__(self, opacity=140, radius=10, padding=4, refresh_ms=1500, parent=None):
        super().__init__(parent)
        self.opacity = opacity
        self.radius = radius
        self.padding = padding
        self.icon_rects = []

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnBottomHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.setGeometry(self._virtual_geometry())

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.setInterval(refresh_ms)

    @staticmethod
    def _virtual_geometry():
        geo = QGuiApplication.primaryScreen().virtualGeometry()
        return geo

    def _apply_native_styles(self):
        hwnd = int(self.winId())
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ex_style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)

        progman = user32.FindWindowW("Progman", None)
        if progman:
            user32.SetParent(hwnd, progman)

        user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)

    def start(self):
        self.setGeometry(self._virtual_geometry())
        self.show()
        self._apply_native_styles()
        self.refresh()
        self.timer.start()

    def stop(self):
        self.timer.stop()
        self.hide()

    def refresh(self):
        self.icon_rects = get_icon_rects()
        self._apply_native_styles()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        origin_x, origin_y = self.x(), self.y()
        for rect in self.icon_rects:
            local_rect = QRect(
                rect.x() - origin_x - self.padding,
                rect.y() - origin_y - self.padding,
                rect.width() + self.padding * 2,
                rect.height() + self.padding * 2
            )
            path = QPainterPath()
            path.addRoundedRect(local_rect.toRectF(), self.radius, self.radius)
            painter.fillPath(path, QColor(0, 0, 0, self.opacity))