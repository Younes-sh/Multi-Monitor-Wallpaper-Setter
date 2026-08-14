import os


class LicenseManager:
    """Manages application licensing and Microsoft Store Pro feature entitlement."""

    _is_pro: bool = True  # برای تست روی True یا False تنظیم کنید

    @classmethod
    def is_pro(cls) -> bool:
        # در آینده این بخش به Microsoft Store Windows.Services.Store API متصل می‌شود
        return cls._is_pro

    @classmethod
    def set_pro_status(cls, status: bool):
        cls._is_pro = status

    @classmethod
    def check_feature_access(cls, feature_name: str) -> bool:
        if feature_name in ["live_video", "custom_effects"]:
            return cls.is_pro()
        return True