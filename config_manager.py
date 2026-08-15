import json
import os

CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".multi_wallpaper_config.json")


def save_config(data: list):
    """Saves current monitor wallpaper configurations."""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving config: {e}")


def load_config() -> list:
    """Loads saved monitor wallpaper configurations."""
    if not os.path.exists(CONFIG_FILE):
        return []
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading config: {e}")
        return []