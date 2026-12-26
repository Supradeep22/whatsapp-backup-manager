import csv
import re
import shlex
from core.whatsapp_variant import WhatsAppVariant
from pathlib import Path, PurePosixPath
from collections import defaultdict, Counter
from core.backup_errors import (
    BackupCancelled,
    InsufficientSpaceError,
    ensure_free_space
)
from core.media_checksum import (
    MediaChecksum,
    MediaIntegrityError
)

class MediaExporter:

    MEDIA_ROOTS = list(WhatsAppVariant.WHATSAPP.media_roots)

    def __init__(self, database_manager, adb_manager, device_id, transaction=None, cancel_check=None, variant=WhatsAppVariant.WHATSAPP):

        self.db = database_manager
        self.adb = adb_manager
        self.device_id = device_id
        self.variant = variant
        self.media_roots = variant.media_roots
        self.transaction=transaction
        self.remote_files = set()
        self.relative_paths = defaultdict(set)

        self.checksum = MediaChecksum(
            adb_manager,
            device_id
        )

        self.cancel_check = cancel_check or (lambda: None)

    def get_media_records(self):

        query = """
            SELECT
                mm.message_row_id AS message_id,
                m.chat_row_id AS chat_id,
                mm.file_path,
                mm.mime_type,
                mm.file_size,
                mm.media_name,
                m.from_me

            FROM message_media mm

            LEFT JOIN message m
                ON mm.message_row_id = m._id

            ORDER BY m.chat_row_id, mm.message_row_id
        """

        return self.db.execute_query(query)

    def scan_phone_media(self):

        self.remote_files.clear()
        self.relative_paths.clear()

        print(f"\nScanning {self.variant.label} media directory...")

        available_roots = 0

        for root in self.media_roots:

            if not self.adb.directory_exists(
                self.device_id,
                root
            ):
                continue

            available_roots += 1

            output = self.adb.run_command(
                "-s", self.device_id,
                "shell",
                f"find {shlex.quote(root)} -type f",
                timeout=300
            )

            for path in output.splitlines():

                if not path.startswith(root + "/"):
                    continue

                self.remote_files.add(path)

                relative = path[len(root) + 1:]

                self.relative_paths[relative].add(path)

            if available_roots == 0:

                raise RuntimeError(
                    f"{self.variant.label} media directory "
                    "not accessible."
                )

            print(
                f"Found {len(self.remote_files):,} "
                "files on the phone."
            )

    def resolve_media_path(self, file_path):

        if not file_path:
            return None, "missing_path"

        path = str(file_path).replace("\\", "/")

        if ".." in PurePosixPath(path).parts:
            return None, "unsupported_path"

        # Normalize equivalent Android storage paths
        storage_prefixes = [
            "/storage/emulated/0/",
            "/storage/self/primary/",
            "/mnt/sdcard/"
        ]

        for prefix in storage_prefixes:

            if path.startswith(prefix):

                path = "/sdcard/" + path[len(prefix):]
                break

        # First check whether the exact path exists
        if path in self.remote_files:
            return path, "found"

        relative = None

        known_prefixes = [
            *self.media_roots,
            *(
                root.removeprefix("/sdcard/")
                for root in self.media_roots
            ),
            *(
                "/".join(PurePosixPath(root).parts[-2:])
                for root in self.media_roots
            ),
            "Media"
        ]

        for prefix in known_prefixes:

            if path.startswith(prefix + "/"):

                relative = path[len(prefix) + 1:]
                break

        # Example: WhatsApp Images/Sent/IMG-001.jpg
        if relative is None and path.startswith("WhatsApp "):
            relative = path

        if relative is None:
            return None, "unsupported_path"

        matches = self.relative_paths.get(
            relative,
            set()
        )

        if len(matches) == 1:
            return next(iter(matches)), "found"

        if len(matches) > 1:
            return None, "ambiguous_path"

        return None, "not_on_phone"

    def load_chat_folders(self, export_directory):

        export_directory = Path(export_directory)

        chat_folders = {}

        for category in [
            "Individual_Chats",
            "Group_Chats"
        ]:

            text_folder = export_directory / category

            if not text_folder.is_dir():
                continue

            for file in text_folder.glob("*.txt"):

                match = re.match(r"^(\d+)_", file.stem)

                if not match:
                    continue

                chat_id = int(match.group(1))

                if chat_id in chat_folders:
                    raise RuntimeError(
                        f"Duplicate chat ID: {chat_id}"
                    )

                chat_folders[chat_id] = {
                    "category": category,
                    "folder_name": file.stem
                }

        return chat_folders

    def sanitize_filename(self, filename):

        filename = re.sub(
            r'[<>:"/\\|?*\x00-\x1f]',
            "_",
            filename
        )

        filename = filename.strip(" .")

        path = Path(filename)

        # Preserve the extension while limiting filename length
        extension = path.suffix[:15]
        stem = path.stem[:90].rstrip(" .")

        return (stem or "media") + extension
    def transfer_media(
        self,
        remote_path,
        destination,
        expected_checksum
    ):

        destination = Path(destination)

        if self.transaction:

            temp_path = (
                self.transaction.new_temp_path()
            )

        else:

            destination.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            temp_path = destination.with_name(
                destination.name + ".part"
            )

        try:
            if self.transaction is not None:
                remote_size = self.adb.get_remote_file_size(
                    self.device_id,
                    remote_path
                )

                ensure_free_space(
                    self.transaction.work_dir,
                    remote_size
                )

            self.adb.pull_file(
                self.device_id,
                remote_path,
                temp_path
            )

            if not temp_path.is_file():

                raise RuntimeError(
                    "Media transfer produced no file."
                )

            downloaded_checksum = (
                self.checksum.hash_local_file(temp_path)
            )

            if downloaded_checksum != expected_checksum:

                raise MediaIntegrityError(
                    "Downloaded file checksum mismatch."
                )

            if self.transaction:

                self.transaction.stage_replace(
                    temp_path,
                    destination
                )

            else:

                temp_path.replace(destination)

        finally:

            temp_path.unlink(missing_ok=True)

    def export_all_media(
        self,
        export_directory,
        progress_callback=None,
        hash_progress_callback=None,
        chat_files=None
    ):

        export_directory = Path(
            export_directory
        ).resolve()

        if chat_files is None:
            chat_folders = self.load_chat_folders(
                export_directory
            )

        else:
            chat_folders = {}

            for chat_id, file_path in chat_files.items():
                file_path = Path(file_path)

                category = file_path.parent.name

                if category in (
                    "Individual_Chats",
                    "Group_Chats"
                ):
                    chat_folders[chat_id] = {
                        "category": category,
                        "folder_name": file_path.stem
                    }

        if not chat_folders:

            raise RuntimeError(
                "No exported individual or group chats found."
            )

        self.scan_phone_media()

        records = self.get_media_records()

        media_root = export_directory / "Media"

        if self.transaction is None:

            media_root.mkdir(
                parents=True,
                exist_ok=True
            )

        existing_folders, existing_files = (
            self.load_existing_media(media_root)
        )

        print(
            f"Existing media files: "
            f"{len(existing_files):,}"
        )

        # Resolve all eligible media paths first.
        resolved_paths = {}

        remote_paths = []

        for record in records:

            chat_id = record["chat_id"]
            message_id = record["message_id"]

            if chat_id not in chat_folders:

                resolved_paths[message_id] = (
                    None,
                    "skipped_chat"
                )

                continue

            remote_path, status = self.resolve_media_path(
                record["file_path"]
            )

            resolved_paths[message_id] = (
                remote_path,
                status
            )

            if remote_path:

                remote_paths.append(remote_path)

        # Calculate remote checksums in batches.
        remote_checksums = (
            self.checksum.hash_remote_files(
                remote_paths,
                progress_callback=hash_progress_callback
            )
        )

        statistics = Counter()

        report_path = (
            media_root / "media_export_report.csv"
        )

        if self.transaction:

            report_temp = (
                self.transaction.new_temp_path()
            )

        else:
            report_temp = report_path.with_suffix(".part")

        print(f"\nMedia records: {len(records):,}")

        print("Starting optimized media export...\n")

        try:

            with report_temp.open(
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as report:

                writer = csv.writer(report)

                writer.writerow([
                    "message_id",
                    "chat_id",
                    "original_path",
                    "remote_path",
                    "exported_path",
                    "sha256",
                    "status"
                ])

                for index, record in enumerate(
                    records,
                    start=1
                ):

                    self.cancel_check()

                    chat_id = record["chat_id"]

                    message_id = record["message_id"]

                    chat = chat_folders.get(chat_id)

                    remote_path, status = (
                        resolved_paths[message_id]
                    )

                    expected_checksum = None

                    exported_path = ""

                    if remote_path and chat:

                        expected_checksum = (
                            remote_checksums.get(remote_path)
                        )

                        if expected_checksum is None:

                            status = "checksum_unavailable"

                        else:

                            original_name = (
                                PurePosixPath(
                                    remote_path
                                ).name
                            )

                            filename = self.sanitize_filename(
                                original_name
                            )

                            filename = (
                                f"{message_id}_{filename}"
                            )

                            key = (chat_id, message_id)

                            existing_file = (
                                existing_files.get(key)
                            )

                            chat_folder = (
                                existing_folders.get(chat_id)
                            )

                            if chat_folder is None:

                                chat_folder = (
                                    media_root
                                    / chat["category"]
                                    / chat["folder_name"]
                                )

                                existing_folders[chat_id] = (
                                    chat_folder
                                )

                            if (
                                existing_file
                                and existing_file.suffix.lower()
                                    == Path(filename).suffix.lower()
                            ):

                                destination = existing_file

                            else:

                                destination = (
                                    chat_folder / filename
                                )

                            try:

                                status = self.synchronize_media(
                                    remote_path,
                                    destination,
                                    existing_file,
                                    expected_checksum
                                )

                                existing_files[key] = destination

                                exported_path = str(
                                    destination.relative_to(
                                        export_directory
                                    )
                                )

                            except (BackupCancelled, InsufficientSpaceError):
                                raise

                            except MediaIntegrityError:

                                status = "checksum_mismatch"

                            except OSError:
                                # Preserve the original behavior for filesystem
                                # errors, including ENOSPC: abort the backup.
                                raise

                            except RuntimeError:

                                status = "transfer_failed"

                                if self.device_id not in (
                                    self.adb.get_connected_devices()
                                ):

                                    raise RuntimeError(
                                        "Phone disconnected."
                                    )

                    statistics[status] += 1

                    writer.writerow([
                        message_id,
                        chat_id,
                        record["file_path"],
                        remote_path or "",
                        exported_path,
                        expected_checksum or "",
                        status
                    ])

                    if (
                        index % 100 == 0
                        or index == len(records)
                    ):

                        print(
                            f"[{index}/{len(records)}] "
                            f"{index / len(records) * 100:.2f}% "
                            "completed"
                        )

                        report.flush()

                        if progress_callback:

                            progress_callback(
                                index,
                                len(records)
                            )

            if self.transaction:

                self.transaction.stage_replace(
                    report_temp,
                    report_path
                )

            else:
                report_temp.replace(report_path)

        finally:

            report_temp.unlink(missing_ok=True)

        return media_root, dict(statistics)

    def load_existing_media(self, media_root):

        media_root = Path(media_root)

        existing_folders = {}
        existing_files = {}

        for category in [
            "Individual_Chats",
            "Group_Chats"
        ]:

            category_folder = media_root / category

            if not category_folder.is_dir():
                continue

            for chat_folder in category_folder.iterdir():

                if not chat_folder.is_dir():
                    continue

                match = re.match(
                    r"^(\d+)_",
                    chat_folder.name
                )

                if not match:
                    continue

                chat_id = int(match.group(1))

                if chat_id in existing_folders:

                    raise RuntimeError(
                        f"Duplicate media folders for chat {chat_id}"
                    )

                existing_folders[chat_id] = chat_folder

                for media_file in chat_folder.iterdir():

                    if not media_file.is_file():
                        continue

                    if media_file.suffix == ".part":
                        continue

                    match = re.match(
                        r"^(\d+)_",
                        media_file.name
                    )

                    if not match:
                        continue

                    message_id = int(match.group(1))

                    key = (chat_id, message_id)

                    if key in existing_files:

                        raise RuntimeError(
                            f"Duplicate media files for {key}"
                        )

                    existing_files[key] = media_file

        return existing_folders, existing_files


    def synchronize_media(
        self,
        remote_path,
        destination,
        existing_file,
        expected_checksum
    ):

        destination = Path(destination)

        if existing_file:

            existing_file = Path(existing_file)

            if existing_file.is_file():

                local_checksum = (
                    self.checksum.hash_local_file(
                        existing_file
                    )
                )

                if (
                    local_checksum == expected_checksum
                    and existing_file == destination
                ):

                    return "unchanged"

        self.transfer_media(
            remote_path,
            destination,
            expected_checksum
        )

        if existing_file and existing_file != destination:

            if self.transaction:

                self.transaction.stage_delete(
                    existing_file
                )
            else:
                existing_file.unlink(missing_ok=True)

        if existing_file:

            return "updated"

        return "created"