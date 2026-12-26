import re
import shlex
from pathlib import Path
from tempfile import mkdtemp
from datetime import datetime
from core.whatsapp_variant import WhatsAppVariant
from core.backup_errors import ADBError


class BackupManager:

    BACKUP_DIR = WhatsAppVariant.WHATSAPP.database_roots[0]

    BACKUP_PATTERN = re.compile(
        r"msgstore(?:-\d{4}-\d{2}-\d{2}\.\d+)?"
        r"\.db\.crypt15"
    )

    def __init__(self, adb_manager, device_id, variant = WhatsAppVariant.WHATSAPP):
        self.adb = adb_manager
        self.device_id = device_id
        self.variant = variant


    def get_file_info(self, remote_path):

        output = self.adb.run_command(
            "-s", self.device_id,
            "shell",
            f"stat -c %Y:%s {shlex.quote(remote_path)}"
        )

        timestamp, size = output.split(":")

        return {
            "timestamp": int(timestamp),
            "size": int(size)
        }

    def find_backups(self):
        backup_dir = None

        for root in self.variant.database_roots:

            if self.adb.directory_exists(self.device_id, root):

                backup_dir = root
                break

        if backup_dir is None:

            raise ADBError(
                "backup_missing",
                f"No backup directory found for "
                f"{self.variant.label}."
                "Create a local backup on your phone first."
            )

        output = self.adb.run_command(
            "-s", self.device_id,
            "shell",
            f"ls -1 {shlex.quote(backup_dir)}"
        )

        backups = []

        for filename in output.splitlines():

            if not  self.BACKUP_PATTERN.fullmatch(filename):
                continue

            remote_path = f"{backup_dir}/{filename}"

            info = self.get_file_info(remote_path)

            if info["size"] == 0:
                continue

            backups.append({
                "filename": filename,
                "remote_path": remote_path,
                "timestamp": info["timestamp"],
                "size": info["size"]
            })

        return backups

    def get_latest_backup(self):

        backups = self.find_backups()

        if not backups:

            raise ADBError(
                "backup_missing",
                f"No full .crypt15 backup files found "
                f"for {self.variant.label}."
            )

        return max(
            backups,
            key=lambda backup: (
                backup["timestamp"],
                backup["filename"] == "msgstore.db.crypt15"
            )
        )

    def download_backup(self, backup, destination):
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)

        backup_folder = Path(
            mkdtemp(prefix="backup_", dir=destination)
        )

        local_path = backup_folder / backup["filename"]

        temp_path = backup_folder / "download.part"

        try:
            print("\nDownloading backup...")
            print(f"File: {backup['filename']}")
            print(f"Size: {backup["size"] / (1024 ** 2):.2f} MB")

            self.adb.pull_file(
                self.device_id,
                backup["remote_path"],
                temp_path
            )

            current_info = self.get_file_info(
                backup["remote_path"]
            )

            if(
                current_info["timestamp"] != backup["timestamp"]
                or current_info["size"] != backup["size"]
            ):
                raise RuntimeError(
                    "Source backup changed during transfer."
                )

            if temp_path.stat().st_size != backup["size"]:
                raise RuntimeError(
                    "Downloaded file size does not match."
                )

            temp_path.rename(local_path)

            print("Backup downloaded successfully!")

            return local_path


        except:
            temp_path.unlink(missing_ok=True)
            backup_folder.rmdir()
            raise


    def display_backup_info(self, backup):
        modified = datetime.fromtimestamp(
            backup["timestamp"]
        )

        print("\nLatest backup found:")
        print("Filename:", backup["filename"])
        print("Size:", f"{backup['size'] / (1024 ** 2):.2f} MB")
        print("Latest modified:", modified)
