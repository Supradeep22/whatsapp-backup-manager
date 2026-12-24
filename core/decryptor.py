import re
import zlib
import sqlite3

from pathlib import Path
from contextlib import closing
from tempfile import TemporaryDirectory

from wa_crypt_tools import (
    DatabaseFactory,
    KeyFactory,
    IntegrityError
)


class WhatsAppDecryptor:

    def validate_key(self, key):
        key = "".join(key.split()).lower()

        if not re.fullmatch(r"[0-9a-f]{64}", key):
            raise ValueError(
                "Encryption key must contain exactly "
                "64 hexadecimal characters."
            )

        return key

    def verify_database(self, database_path):
        database_path = Path(database_path).resolve()

        with database_path.open("rb") as file:
            header = file.read(16)

        if header != b"SQLite format 3\x00":
            raise RuntimeError("Invalid SQLite database.")

        uri = database_path.as_uri() + "?mode=ro"

        with closing(sqlite3.connect(uri, uri=True)) as conn:
            result = conn.execute(
                "PRAGMA quick_check"
            ).fetchall()

        if result != [("ok",)]:
            raise RuntimeError("Database integrity check failed.")

        return True

    def decrypt(self, encrypted_path, encryption_key):
        encrypted_path = Path(encrypted_path).resolve()


        if not encrypted_path.is_file():
            raise FileNotFoundError("Backup file not found.")

        if encrypted_path.suffix != ".crypt15":
            raise ValueError("Only .crypt15 files are supported.")

        encryption_key = self.validate_key(encryption_key)

        output_path = encrypted_path.with_suffix("")

        if output_path.exists():
            raise FileExistsError(
                "A decrypted database already exists."
            )

        try:
            print("\nDecrypting backup database...")

            key = KeyFactory.new(encryption_key)

            with encrypted_path.open("rb") as file:
                database = DatabaseFactory.from_file(file)

                decrypted = database.decrypt(key, file.read())


            print("Decomprising decrypted data...")

            decompressed = zlib.decompress(decrypted)

            with TemporaryDirectory(
                dir=output_path.parent
            ) as temp_dir:
                temp_path = Path(temp_dir) / output_path.name
                temp_path.write_bytes(decompressed)

                print("Verifying database integrity...")

                self.verify_database(temp_path)

                temp_path.rename(output_path)

            print("Database decrypted successfully!")

            return output_path

        except IntegrityError:
            raise RuntimeError(
                "Authentication failed. Incorrect key"
                "or corrupted backup."
            ) from None


        except zlib.error:
            raise RuntimeError(
                "Unable to decompress backup data."
            ) from None

        except ValueError:
            raise RuntimeError(
                "Unable to decrypt the backup."
            ) from None

        