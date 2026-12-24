import os
import json
import uuid
import shutil

from pathlib import Path
from contextlib import contextmanager

from filelock import FileLock, Timeout


class ArchiveBusyError(RuntimeError):
    pass


class TransactionError(RuntimeError):
    pass


@contextmanager
def archive_lock(backup_root):

    root = Path(backup_root).resolve()

    root.mkdir(parents=True, exist_ok=True)

    lock = FileLock(
        str(root / ".whatsapp_backup.lock")
    )

    try:

        lock.acquire(timeout=0)

    except Timeout:

        raise ArchiveBusyError(
            "Another backup is already running "
            "for this directory."
        ) from None

    try:

        yield

    finally:

        lock.release()


class ArchiveTransaction:

    DIRECTORY_NAME = ".whatsapp_backup_transaction"

    def __init__(self, backup_root):

        self.root = Path(backup_root).resolve()

        self.directory = (
            self.root / self.DIRECTORY_NAME
        )

        self.new_dir = self.directory / "new"

        self.old_dir = self.directory / "old"

        self.work_dir = self.directory / "work"

        self.journal_path = (
            self.directory / "journal.json"
        )

        self.operations = []

        self.targets = set()

    def __enter__(self):

        return self.begin()

    def __exit__(self, exc_type, exc_value, traceback):

        if self.directory.exists():

            self.recover(self.root)

        return False

    def begin(self):

        self.root.mkdir(
            parents=True,
            exist_ok=True
        )

        self.directory.mkdir(exist_ok=False)

        self.write_journal("staging", [])

        self.new_dir.mkdir()

        self.old_dir.mkdir()

        self.work_dir.mkdir()

        return self

    def new_temp_path(self):

        return self.work_dir / (
            uuid.uuid4().hex + ".part"
        )

    def get_target(self, relative_path):

        relative = Path(relative_path)

        if (
            relative.is_absolute()
            or relative.drive
            or relative.root
            or not relative.parts
            or ".." in relative.parts
        ):

            raise TransactionError(
                "Invalid transaction destination."
            )

        target = self.root / relative

        resolved = target.resolve()

        if (
            resolved != target
            or not resolved.is_relative_to(self.root)
            or resolved == self.root
            or resolved.is_relative_to(self.directory)
            or resolved == self.root / ".whatsapp_backup.lock"
        ):

            raise TransactionError(
                "Unsafe transaction destination."
            )

        return target

    def relative_target(self, destination):

        destination = Path(destination).absolute()

        try:

            relative = destination.relative_to(
                self.root
            )

        except ValueError:

            raise TransactionError(
                "Destination is outside the backup directory."
            ) from None

        relative = relative.as_posix()

        self.get_target(relative)

        return relative

    def register_operation(self, action, destination):

        relative = self.relative_target(destination)

        normalized = os.path.normcase(relative)

        if normalized in self.targets:

            raise TransactionError(
                "Duplicate transaction destination."
            )

        index = len(self.operations)

        operation = {
            "action": action,
            "target": relative,
            "index": index
        }

        return normalized, operation

    def stage_replace(self, source, destination):

        normalized, operation = (
            self.register_operation(
                "replace",
                destination
            )
        )

        source = Path(source).resolve()

        target = self.get_target(
            operation["target"]
        )

        if (
            not source.is_file()
            or source == target
            or not source.is_relative_to(self.root)
        ):

            raise TransactionError(
                "Invalid staged source file."
            )

        staged_path = (
            self.new_dir
            / str(operation["index"])
        )

        # Flush file contents before staging.
        with source.open("r+b") as file:

            os.fsync(file.fileno())

        source.replace(staged_path)

        self.operations.append(operation)

        self.targets.add(normalized)

    def stage_delete(self, destination):

        normalized, operation = (
            self.register_operation(
                "delete",
                destination
            )
        )

        self.operations.append(operation)

        self.targets.add(normalized)

    def write_journal(self, phase, operations):

        journal = {
            "version": 1,
            "phase": phase,
            "operations": operations
        }

        temp_path = (
            self.directory / "journal.part"
        )

        with temp_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(journal, file)

            file.flush()

            os.fsync(file.fileno())

        temp_path.replace(self.journal_path)

    def prepare_commit(self):

        for operation in self.operations:

            target = self.get_target(
                operation["target"]
            )

            if target.exists() and not target.is_file():

                raise TransactionError(
                    "Transaction target is not a file."
                )

            operation["had_original"] = (
                target.is_file()
            )

            if operation["action"] == "replace":

                staged = (
                    self.new_dir
                    / str(operation["index"])
                )

                if not staged.is_file():

                    raise TransactionError(
                        "Staged file is missing."
                    )

        # Journal must be saved before modifying
        # any original archive files.
        self.write_journal(
            "applying",
            self.operations
        )

    def apply_operation(self, operation):

        index = str(operation["index"])

        target = self.get_target(
            operation["target"]
        )

        original = self.old_dir / index

        staged = self.new_dir / index

        if (
            target.is_file()
            != operation["had_original"]
        ):

            raise TransactionError(
                "Archive changed during transaction."
            )

        if operation["had_original"]:

            target.replace(original)

        if operation["action"] == "replace":

            target.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            staged.replace(target)

    def commit(self):

        self.prepare_commit()

        for operation in self.operations:

            self.apply_operation(operation)

        self.write_journal(
            "committed",
            self.operations
        )

        self.cleanup()

    def rollback(self, operations):

        for operation in reversed(operations):

            target = self.get_target(
                operation["target"]
            )

            index = str(operation["index"])

            original = self.old_dir / index

            staged = self.new_dir / index

            if operation["had_original"]:

                if original.is_file():

                    target.parent.mkdir(
                        parents=True,
                        exist_ok=True
                    )

                    original.replace(target)

                elif not target.is_file():

                    raise TransactionError(
                        "Original file cannot be recovered."
                    )

            elif operation["action"] == "replace":

                # A missing staged file indicates that
                # it may already have been published.
                if not staged.exists():

                    target.unlink(missing_ok=True)

        self.write_journal(
            "rolled_back",
            operations
        )

    def cleanup(self):

        for path in [
            self.new_dir,
            self.old_dir,
            self.work_dir
        ]:

            if path.exists():

                shutil.rmtree(path)

        (
            self.directory / "journal.part"
        ).unlink(missing_ok=True)

        # Remove the journal only after other cleanup.
        self.journal_path.unlink(missing_ok=True)

        self.directory.rmdir()

    @classmethod
    def recover(cls, backup_root):

        transaction = cls(backup_root)

        if not transaction.directory.exists():

            return False

        if not transaction.journal_path.is_file():

            remaining = {
                path.name
                for path in transaction.directory.iterdir()
            }

            if remaining <= {"journal.part"}:

                transaction.cleanup()

                return True

            raise TransactionError(
                "Incomplete transaction journal. "
                "Manual recovery is required."
            )

        try:

            with transaction.journal_path.open(
                "r",
                encoding="utf-8"
            ) as file:

                journal = json.load(file)

            if journal["version"] != 1:

                raise ValueError(
                    "Unsupported journal version."
                )

            phase = journal["phase"]

            operations = journal["operations"]

            if not isinstance(operations, list):

                raise ValueError("Invalid operations.")

        except (OSError, ValueError, KeyError, TypeError):

            raise TransactionError(
                "Transaction journal is corrupted. "
                "Recovery files have been preserved."
            ) from None

        if phase == "applying":

            for index, operation in enumerate(operations):

                if (
                    operation.get("index") != index
                    or operation.get("action")
                        not in ("replace", "delete")
                    or not isinstance(
                        operation.get("had_original"),
                        bool
                    )
                ):

                    raise TransactionError(
                        "Invalid transaction operation."
                    )

                transaction.get_target(
                    operation["target"]
                )

            transaction.rollback(operations)

        elif phase not in (
            "staging",
            "committed",
            "rolled_back"
        ):

            raise TransactionError(
                "Unknown transaction state."
            )

        transaction.cleanup()

        return True