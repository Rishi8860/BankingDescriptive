from __future__ import annotations

import os

import keyring
from keyring.errors import KeyringError

from rbi_descriptive_coach.config import KEYRING_SERVICE, KEYRING_USERNAME


class ApiKeyStore:
    """Stores the Gemini key in the operating-system credential manager."""

    def save(self, api_key: str) -> None:
        api_key = api_key.strip()
        if not api_key:
            raise ValueError("API key cannot be empty.")
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, api_key)

    def get(self) -> str | None:
        try:
            stored = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
            if stored:
                return stored
        except KeyringError:
            pass
        return os.environ.get("GEMINI_API_KEY")

    def delete(self) -> None:
        try:
            keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
        except KeyringError:
            pass

    def exists(self) -> bool:
        return bool(self.get())


def import_pending_installer_key(store: ApiKeyStore) -> bool:
    """Import a verified API key written by the installer into the OS credential manager.

    The Inno Setup installer verifies the user's Gemini key during setup and stores it
    in HKCU\Software\BankingDescriptiveCoach\PendingApiKey. On first launch the app
    moves it into the OS keyring and deletes the registry value. No-op off Windows.
    """
    if os.name != "nt":
        return False
    try:
        import winreg
    except ImportError:
        return False
    value = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\BankingDescriptiveCoach") as key:
            value, _ = winreg.QueryValueEx(key, "PendingApiKey")
    except (FileNotFoundError, OSError):
        return False
    if not value or not value.strip():
        return False
    store.save(value.strip())
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\BankingDescriptiveCoach", 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, "PendingApiKey")
    except OSError:
        pass
    return True
