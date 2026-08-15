import os
import uuid
import tempfile
import subprocess
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPainter, QColor, QImageReader, QTransform


def load_image_with_exif_rotation(image_path: str) -> QImage:
    """Reads image file taking EXIF orientation metadata into account."""
    reader = QImageReader(image_path)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        image = QImage(image_path)
    return image


def process_image_fitting(image_path: str, target_width: int, target_height: int, mode: str, rotation_angle: int = 0) -> str:
    """Scales, crops, rotates, and positions the image on the display surface."""
    image = load_image_with_exif_rotation(image_path)
    if image.isNull():
        return ""  # Return empty string if file is not a valid image

    if rotation_angle != 0:
        transform = QTransform().rotate(rotation_angle)
        image = image.transformed(transform, Qt.TransformationMode.SmoothTransformation)

    canvas = QImage(target_width, target_height, QImage.Format.Format_ARGB32)
    canvas.fill(QColor(0, 0, 0))

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    if mode == "Stretch":
        scaled = image.scaled(target_width, target_height, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(0, 0, scaled)
    elif mode == "Fit":
        scaled = image.scaled(target_width, target_height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        x = (target_width - scaled.width()) // 2
        y = (target_height - scaled.height()) // 2
        painter.drawImage(x, y, scaled)
    elif mode == "Center":
        x = (target_width - image.width()) // 2
        y = (target_height - image.height()) // 2
        painter.drawImage(x, y, image)
    else:  # Cover / Fill
        scaled = image.scaled(target_width, target_height, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        x = (target_width - scaled.width()) // 2
        y = (target_height - scaled.height()) // 2
        painter.drawImage(x, y, scaled)

    painter.end()

    temp_path = os.path.join(tempfile.gettempdir(), f"wp_crop_{uuid.uuid4().hex}.png")
    canvas.save(temp_path, "PNG")
    return temp_path




def apply_static_wallpapers_via_powershell(monitor_data: list) -> tuple[bool, str]:
    """Calls Windows IDesktopWallpaper COM API via PowerShell STA thread."""
    monitor_calls = []
    temp_files = []

    for item in monitor_data:
        path = item["path"]
        geo = item["screen"].geometry()
        mode = item["mode"]
        rotation = item.get("rotation", 0)

        if not path or not os.path.exists(path):
            continue

        processed_path = process_image_fitting(path, geo.width(), geo.height(), mode, rotation)
        if not processed_path:
            continue

        temp_files.append(processed_path)

        escaped_path = processed_path.replace("'", "''")
        monitor_calls.append(f"""
        if (r.Left == {geo.x()} && r.Top == {geo.y()}) {{
            dw.SetWallpaper(id, @"{escaped_path}");
        }}""")

    if not monitor_calls:
        return False, "No valid image files selected."

        

    monitor_calls_code = "".join(monitor_calls)

    ps_code = f"""
$code = @"
using System;
using System.Runtime.InteropServices;
using System.Threading;

[StructLayout(LayoutKind.Sequential)]
public struct RECT {{ public int Left, Top, Right, Bottom; }}

public enum DesktopWallpaperPosition {{ Center = 0, Tile = 1, Stretch = 2, Fit = 3, Fill = 4, Span = 5 }}

[ComImport]
[Guid("B92B56A9-8B55-4E14-9A89-0199BBB6F93B")]
[InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IDesktopWallpaper {{
    void SetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorID, [MarshalAs(UnmanagedType.LPWStr)] string wallpaper);
    [return: MarshalAs(UnmanagedType.LPWStr)] string GetWallpaper([MarshalAs(UnmanagedType.LPWStr)] string monitorID);
    [return: MarshalAs(UnmanagedType.LPWStr)] string GetMonitorDevicePathAt(uint monitorIndex);
    uint GetMonitorDevicePathCount();
    RECT GetMonitorRECT([MarshalAs(UnmanagedType.LPWStr)] string monitorID);
    void SetPosition(DesktopWallpaperPosition position);
}}

[ComImport]
[Guid("C2CF3110-460E-4fc1-B9D0-8A1C0C9CC4BD")]
public class DesktopWallpaperClass {{ }}

public class Wallpaper {{
    static bool success = true;
    static string errorMessage = "";

    static void ApplyOnStaThread() {{
        try {{
            IDesktopWallpaper dw = (IDesktopWallpaper)new DesktopWallpaperClass();
            dw.SetPosition(DesktopWallpaperPosition.Fill);
            uint count = dw.GetMonitorDevicePathCount();
            for (uint idx = 0; idx < count; idx++) {{
                string id = dw.GetMonitorDevicePathAt(idx);
                RECT r = dw.GetMonitorRECT(id);
{monitor_calls_code}
            }}
        }} catch (Exception ex) {{
            success = false;
            errorMessage = ex.Message;
        }}
    }}

    public static void Apply() {{
        Thread th = new Thread(ApplyOnStaThread);
        th.SetApartmentState(ApartmentState.STA);
        th.Start();
        th.Join();
        if (!success) throw new Exception(errorMessage);
    }}
}}
"@
Add-Type -TypeDefinition $code
[Wallpaper]::Apply()
"""

    script_path = os.path.join(tempfile.gettempdir(), f"apply_wp_{uuid.uuid4().hex}.ps1")
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(ps_code)

    cmd = ["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", script_path]
    process = subprocess.run(cmd, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)

    if os.path.exists(script_path):
        os.remove(script_path)

    if process.returncode == 0:
        return True, "Wallpapers applied successfully!"
    return False, process.stderr