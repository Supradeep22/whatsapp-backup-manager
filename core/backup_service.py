from pathlib import Path
from tempfile import TemporaryDirectory

from core.adb_manager import ADBManager
from core.archive_guard import ArchiveGuard
from core.backup_manager import BackupManager
from core.decryptor import WhatsAppDecryptor
from core.database_manager import DatabaseManager
from core.chat_extractor import ChatExtractor
from core.chat_exporter import ChatExporter
from core.whatsapp_variant import WhatsAppVariant
from core.media_exporter import MediaExporter
from core.key_store import KeyStore
from core.backup_errors import ensure_free_space
from core.archive_transaction import (
    ArchiveTransaction,
    archive_lock
)
from core.backup_errors import (
    check_cancelled,
    ensure_free_space
)


class KeyRejectedError(RuntimeError):
    pass


class BackupService:

    def _run_backup_unlocked(
        self,
        backup_root,
        archive_directory,
        encryption_key,
        progress,
        transaction,
        cancel_check,
        variant=WhatsAppVariant.WHATSAPP
    ):

        adb = ADBManager(cancel_check=cancel_check)
        decryptor = WhatsAppDecryptor()

        encryption_key = decryptor.validate_key(
            encryption_key
        )

        progress(0.03, "Detecting Android device...")

        device_id = adb.require_single_device()

        adb.require_package(device_id, variant)

        model = adb.get_device_model(device_id)

        progress(0.08, f"Device connected: {model}")

        backup_root = Path(backup_root)
        archive_directory = Path(archive_directory)

        backup_root.mkdir(
            parents=True,
            exist_ok=True
        )

        database_directory = backup_root / "Database"

        database_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        with TemporaryDirectory(
            prefix="backup_work_",
            dir=transaction.work_dir
        ) as temp_directory:

            progress(0.10, f"Finding latest {variant.label} backup...")

            backup_manager = BackupManager(
                adb,
                device_id,
                variant=variant
            )

            latest_backup = (
                backup_manager.get_latest_backup()
            )

            estimated_required_space = int(
                latest_backup["size"]
            ) * 4

            ensure_free_space(
                backup_root,
                estimated_required_space
            )

            progress(0.15, "Transferring encrypted backup...")

            encrypted_path = (
                backup_manager.download_backup(
                    latest_backup,
                    temp_directory
                )
            )

            progress(0.25, "Decrypting database...")

            try:

                database_path = decryptor.decrypt(
                    encrypted_path,
                    encryption_key
                )

            except RuntimeError as error:

                if "Authentication failed" in str(error):

                    raise KeyRejectedError(
                        "Encryption authentication failed. "
                        "Please check the encryption key "
                        "and backup file."
                    ) from None

                raise

            key_saved = True

            try:

                KeyStore(variant=variant).save_key(encryption_key)

            except OSError:

                key_saved = False

            del encryption_key

            progress(0.32, "Validating archive identity...")

            guard = ArchiveGuard(archive_directory)

            validation = guard.prepare(
                device_id=device_id,
                backup_timestamp=latest_backup["timestamp"],
                encrypted_path=encrypted_path,
                database_path=database_path,
                previous_database=(
                    database_directory / "msgstore.db"
                ),
                transaction=transaction
            )

            print("\nArchive valiation passed.")

            print(
                "Verified chat identities:",
                validation["verified_chats"]
            )

            print(
                "Verified media identites:",
                validation["verified_media"]
            )

            progress(0.35, "Processing chat messages...")

            db = DatabaseManager(database_path)

            try:

                db.connect()

                extractor = ChatExtractor(db)

                chat_exporter = ChatExporter(extractor, transaction=transaction, cancel_check=cancel_check)

                def chat_progress(current, total):

                    value = 0.35 + (
                        current / total * 0.25
                    )

                    progress(
                        value,
                        f"Synchronizing chats: {current:,}/{total:,}"
                    )

                output_directory, chat_summary = (
                    chat_exporter.export_all_chats(
                        archive_directory,
                        progress_callback=chat_progress
                    )
                )

                # Phase 9B: Optimized media synchronization

                progress(0.60, "Scanning phone media...")

                media_exporter = MediaExporter(
                    db,
                    adb,
                    device_id,
                    transaction=transaction,
                    cancel_check=cancel_check,
                    variant=variant
                )

                def hash_progress(current, total):

                    value = 0.60 + (
                        current / total * 0.15
                    )

                    progress(
                        value,
                        f"Checking media: {current:,}/{total:,}"
                    )

                def media_progress(current, total):

                    value = 0.75 + (
                        current / total * 0.22
                    )

                    progress(
                        value,
                        f"Synchronizing media: {current:,}/{total:,}"
                    )

                media_directory, media_summary = (
                    media_exporter.export_all_media(
                        output_directory,
                        progress_callback=media_progress,
                        hash_progress_callback=hash_progress,
                        chat_files=chat_exporter.existing_chat_files
                    )
                )

                failed_transfers = (
                    media_summary.get("transfer_failed", 0)
                    + media_summary.get("checksum_mismatch", 0)
                    + media_summary.get("checksum_unavailable", 0)
                )

                if failed_transfers:

                    raise RuntimeError(
                        f"{failed_transfers} media operations failed. "
                        "The previous archive has been preserved."
                    )

            finally:

                db.disconnect()

            progress(0.98, "Saving database files...")

            transaction.stage_replace(
                encrypted_path,
                database_directory / "msgstore.db.crypt15"
            )

            transaction.stage_replace(
                database_path,
                database_directory / "msgstore.db"
            )

            guard.mark_completed(
                validation,
                transaction=transaction
            )

        return {
            "device": model,
            "archive_directory": str(output_directory),
            "chat_summary": chat_summary,
            "media_summary": media_summary,
            "key_saved": key_saved
        }

    def run_backup(
        self,
        backup_root,
        archive_directory,
        encryption_key,
        progress,
        cancel_event=None,
        variant=WhatsAppVariant.WHATSAPP
    ):

        backup_root = Path(backup_root).resolve()
        archive_directory = Path(archive_directory).resolve()

        if not archive_directory.is_relative_to(backup_root):
            raise ValueError(
                "Archive directory must be inside the backup root."
            )

        def cancel_check():
            check_cancelled(cancel_event)

        def checked_progress(value, message):

            cancel_check()
            progress(value, message)

        cancel_check()

        with archive_lock(backup_root):

            # Recover unfinished transactions first.
            ArchiveTransaction.recover(backup_root)

            cancel_check()

            with ArchiveTransaction(backup_root) as transaction:

                result = self._run_backup_unlocked(
                    backup_root,
                    archive_directory,
                    encryption_key,
                    checked_progress,
                    transaction,
                    cancel_check,
                    variant=variant
                )

                cancel_check()

                # Cancellation is disabled after this point.
                progress(
                    0.99,
                    "Committing archive changes..."
                )

                transaction.commit()

            progress(1.0, "Backup completed successfully!")

            return result