from __future__ import annotations

import json
import logging
import os
import secrets as random_secrets
import tempfile
from pathlib import Path
from typing import Any

from .config import DATA_DIR, SECRET_SETTING_KEYS, ensure_dirs

logger = logging.getLogger("examsaver.secrets")

SERVICE_NAME = "examsaver"
PROBE_KEY = "__examsaver_probe__"

try:
    import keyring
    from keyring.errors import KeyringError
except Exception:  # pragma: no cover - keyring is an optional runtime capability
    keyring = None
    KeyringError = Exception  # type: ignore[assignment,misc]


class SecretError(RuntimeError):
    pass


class SecretStore:
    name = "unknown"

    def get_all(self) -> dict[str, str]:
        raise NotImplementedError

    def set(self, key: str, value: str) -> None:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError


class KeyringStore(SecretStore):
    name = "keychain"

    def __init__(self) -> None:
        if keyring is None:
            raise SecretError("keyring is not installed")
        probe = random_secrets.token_urlsafe(12)
        keyring.set_password(SERVICE_NAME, PROBE_KEY, probe)
        if keyring.get_password(SERVICE_NAME, PROBE_KEY) != probe:
            raise SecretError("keyring probe failed")
        try:
            keyring.delete_password(SERVICE_NAME, PROBE_KEY)
        except Exception:
            pass

    def get_all(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for key in SECRET_SETTING_KEYS:
            try:
                value = keyring.get_password(SERVICE_NAME, key)
            except KeyringError as exc:
                logger.warning("keyring read failed for %s: %s", key, exc)
                continue
            if value:
                result[key] = value
        return result

    def set(self, key: str, value: str) -> None:
        keyring.set_password(SERVICE_NAME, key, value)

    def delete(self, key: str) -> None:
        try:
            keyring.delete_password(SERVICE_NAME, key)
        except Exception:
            pass


class EncryptedFileStore(SecretStore):
    """Fernet-encrypted fallback for machines without a usable keychain."""

    name = "encrypted_file"

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir or DATA_DIR)
        self.key_file = self.data_dir / ".secrets.key"
        self.store_file = self.data_dir / "secrets.enc"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._fernet = self._load_fernet()

    def _load_fernet(self):
        from cryptography.fernet import Fernet

        if self.key_file.is_file():
            key = self.key_file.read_bytes().strip()
        else:
            key = Fernet.generate_key()
            self.key_file.write_bytes(key)
            _chmod_600(self.key_file)
        try:
            return Fernet(key)
        except Exception as exc:
            raise SecretError("本地密钥文件损坏，无法解密 API Key 存储") from exc

    def _load(self) -> dict[str, str]:
        if not self.store_file.is_file():
            return {}
        try:
            token = self.store_file.read_bytes()
            payload = self._fernet.decrypt(token)
            data = json.loads(payload.decode("utf-8"))
            if not isinstance(data, dict):
                return {}
            return {
                str(key): str(value)
                for key, value in data.items()
                if isinstance(value, str)
            }
        except Exception as exc:
            logger.warning("encrypted secret store could not be read: %s", exc)
            backup = self.store_file.with_suffix(".corrupt")
            try:
                self.store_file.replace(backup)
            except OSError:
                pass
            return {}

    def _save(self, data: dict[str, str]) -> None:
        token = self._fernet.encrypt(
            json.dumps(data, ensure_ascii=False).encode("utf-8")
        )
        self.data_dir.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=".secrets-", suffix=".tmp", dir=self.data_dir
        )
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(token)
            os.chmod(temp_name, 0o600)
            os.replace(temp_name, self.store_file)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def get_all(self) -> dict[str, str]:
        return self._load()

    def set(self, key: str, value: str) -> None:
        data = self._load()
        data[key] = value
        self._save(data)

    def delete(self, key: str) -> None:
        data = self._load()
        if key in data:
            data.pop(key, None)
            self._save(data)


def _chmod_600(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


_store: SecretStore | None = None


def get_store() -> SecretStore:
    global _store
    if _store is not None:
        return _store
    ensure_dirs()
    requested = os.environ.get("EXAMSAVER_SECRET_BACKEND", "").strip().lower()
    if requested == "file":
        _store = EncryptedFileStore(DATA_DIR)
        return _store
    if requested != "keyring":
        try:
            _store = KeyringStore()
            logger.info("API keys use the system keychain")
            return _store
        except Exception as exc:
            logger.info("system keychain unavailable, using encrypted local file: %s", exc)
    _store = EncryptedFileStore(DATA_DIR)
    return _store


def get_backend_name() -> str:
    try:
        return get_store().name
    except Exception:
        return "unavailable"


def get_all_secrets() -> dict[str, str]:
    try:
        return get_store().get_all()
    except Exception as exc:
        logger.warning("could not read secret store: %s", exc)
        return {}


def set_secret(key: str, value: str) -> None:
    if key not in SECRET_SETTING_KEYS:
        raise SecretError(f"unknown secret key: {key}")
    get_store().set(key, value)


def delete_secret(key: str) -> None:
    if key not in SECRET_SETTING_KEYS:
        raise SecretError(f"unknown secret key: {key}")
    get_store().delete(key)


def reset_store_for_tests() -> None:
    global _store
    _store = None
