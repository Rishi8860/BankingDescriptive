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
