import os
import re
import tempfile
from pathlib import Path
from core.whatsapp_variant import WhatsAppVariant

class KeyStore:

    VARIABLE_NAME = "WHATSAPP_BACKUP_KEY"

    def __init__(self, path=None, variant=WhatsAppVariant.WHATSAPP):

        self.variant = variant
        self.path = (
            Path(path)
            if path is not None
            else Path(os.environ["LOCALAPPDATA"])
            / "WhatsAppBackupManager"
            / variant.key_filename
        )

    @staticmethod
    def normalize_key(key):

        normalized = "".join(key.split()).lower()

        if not re.fullmatch(r"[0-9a-f]{64}", normalized):
            raise ValueError(
                "Encryption key must contain 64 hexadecimal characters."
            )

        return normalized

    @staticmethod
    def _protect(data):

        import win32crypt

        return win32crypt.CryptProtectData(
            data,
            "WhatsApp Backup Manager",
            None,
            None,
            None,
            1
        )

    @staticmethod
    def _unprotect(data):

        import win32crypt

        _, decrypted = win32crypt.CryptUnprotectData(
            data,
            None,
            None,
            None,
            1
        )

        return decrypted

    def _read_legacy(self):

        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                "Environment"
            ) as registry_key:

                value, _ = winreg.QueryValueEx(
                    registry_key,
                    self.VARIABLE_NAME
                )

                return value

        except FileNotFoundError:
            return os.environ.get(self.VARIABLE_NAME)

    def _remove_legacy(self):

        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                "Environment",
                0,
                winreg.KEY_SET_VALUE
            ) as registry_key:

                winreg.DeleteValue(
                    registry_key,
                    self.VARIABLE_NAME
                )

        except FileNotFoundError:
            pass

        os.environ.pop(self.VARIABLE_NAME, None)

    def load_key(self):

        try:
            try:
                encrypted = self.path.read_bytes()

            except FileNotFoundError:

                legacy_key = (
                    self._read_legacy()
                    if self.variant is WhatsAppVariant.WHATSAPP
                    else None
                )

                if legacy_key:
                    return self.normalize_key(legacy_key)

                return None

            decrypted = self._unprotect(encrypted)

            return self.normalize_key(
                decrypted.decode("utf-8")
            )

        except Exception:
            return None

    def save_key(self, key):

        normalized = self.normalize_key(key)
        temporary_path = None

        try:

            encrypted = self._protect(
                normalized.encode("utf-8")
            )

            # Verify that the protected key is recoverable.
            if self._unprotect(encrypted) != normalized.encode("utf-8"):
                raise OSError("Credential verification failed.")

            self.path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            with tempfile.NamedTemporaryFile(
                dir=self.path.parent,
                delete=False
            ) as temporary_file:

                temporary_path = Path(temporary_file.name)

                temporary_file.write(encrypted)
                temporary_file.flush()

                os.fsync(temporary_file.fileno())

            os.replace(temporary_path, self.path)

            # Remove the old plaintext key only after
            # secure storage succeeds.
            if self.variant is WhatsAppVariant.WHATSAPP:
                self._remove_legacy()

        except Exception:
            raise OSError(
                "Secure credential storage or migration failed."
            ) from None

        finally:

            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def forget_key(self):

        if self.variant is WhatsAppVariant.WHATSAPP:

            self._remove_legacy()

        self.path.unlink(missing_ok=True)
        