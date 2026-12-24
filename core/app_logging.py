import logging
import os

from logging.handlers import RotatingFileHandler
from pathlib import Path


LOGGER_NAME = "whatsapp_backup"


ALLOWED_EVENTS = {
    "backup_started",
    "backup_completed",
    "backup_failed",
    "backup_cancelled",
    "key_storage_failed",
    "key_rejected"
}


ALLOWED_ERROR_CODES = {
    "disk_space",
    "disk_full",
    "permission_denied",
    "database_error",
    "archive_busy",
    "invalid_archive",
    "transaction_error",
    "invalid_key",
    "unexpected_error",
    "adb_missing",
    "adb_timeout",
    "adb_permission",
    "adb_command_failed",
    "device_disconnected",
    "device_unauthorized",
    "device_missing",
    "device_offline",
    "multiple_devices",
    "invalid_file_size"
}


def get_logger():

    logger = logging.getLogger(LOGGER_NAME)

    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    logger.propagate = False

    try:

        log_directory = (
            Path(os.environ["LOCALAPPDATA"])
            / "WhatsAppBackupManager"
            / "Logs"
        )

        log_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        handler = RotatingFileHandler(
            log_directory / "application.log",
            maxBytes=1024 * 1024,
            backupCount=3,
            encoding="utf-8"
        )

        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )

        handler.setFormatter(formatter)

        logger.addHandler(handler)

    except (OSError, KeyError):

        logger.addHandler(logging.NullHandler())

    return logger


def log_event(event, error_code=None):

    if event not in ALLOWED_EVENTS:
        raise ValueError("Unsupported log event.")

    logger = get_logger()

    try:

        if error_code is not None:

            if error_code not in ALLOWED_ERROR_CODES:
                error_code = "unexpected_error"

            logger.error(
                "%s | code=%s",
                event,
                error_code
            )

        else:

            logger.info(event)

    except OSError:

        # Logging should never prevent a backup.
        pass