import errno
import shutil
import sqlite3
import traceback


class BackupCancelled(Exception):
    pass


class InsufficientSpaceError(Exception):
    pass


class ADBError(RuntimeError):

    def __init__(self, code, message):

        self.code = code
        super().__init__(message)


def check_cancelled(cancel_event):

    if cancel_event is not None and cancel_event.is_set():
        raise BackupCancelled("Backup cancelled.")


def ensure_free_space(
    path,
    required_bytes=0,
    reserve_bytes=128 * 1024 * 1024
):

    free_bytes = shutil.disk_usage(path).free

    if free_bytes < required_bytes + reserve_bytes:

        required_mb = (
            required_bytes + reserve_bytes
        ) / (1024 ** 2)

        available_mb = free_bytes / (1024 ** 2)

        raise InsufficientSpaceError(
            f"Insufficient disk space.\n"
            f"Required: {required_mb:,.2f} MB\n"
            f"Available: {available_mb:,.2f} MB"
        )


def get_error_message(error):

    print("Exception type:", type(error).__name__)
    print("Exception message:", str(error))
    traceback.print_exception(type(error), error, error.__traceback__)

    if isinstance(error, BackupCancelled):
        return "cancelled", "The backup was cancelled."

    if isinstance(error, BackupCancelled):
        return "cancelled", "The backup was cancelled."

    if isinstance(error, InsufficientSpaceError):
        return "disk_space", str(error)

    if isinstance(error, ADBError):
        return error.code, str(error)

    if isinstance(error, PermissionError):
        return (
            "permission_denied",
            "Permission denied. Check the backup directory permissions."
        )

    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return (
            "disk_full",
            "The backup drive has insufficient free space."
        )

    if isinstance(error, sqlite3.Error):
        return (
            "database_error",
            "Unable to read or verify the WhatsApp database."
        )

    project_errors = {
        "ArchiveBusyError": (
            "archive_busy",
            "Another backup is already running for this directory."
        ),
        "ArchiveValidationError": (
            "invalid_archive",
            "Archive identity verification failed. "
            "Use the correct WhatsApp backup archive."
        ),
        "TransactionError": (
            "transaction_error",
            "The archive transaction failed. "
            "Do not manually remove the recovery journal."
        ),
        "KeyRejectedError": (
            "invalid_key",
            "The encryption key could not decrypt this backup."
        )
    }

    return project_errors.get(
        type(error).__name__,
        (
            "unexpected_error",
            "An unexpected backup error occurred. "
            "Check the application log."
        )
    )