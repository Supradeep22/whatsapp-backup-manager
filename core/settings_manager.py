import os
import json

from pathlib import Path

class SettingsManager:

    SETTINGS_FILE = (
        Path(os.environ.get("LOCALAPPDATA", Path.home()))
        / "WhatsAppBackupManager"
        / "settings.json"
    )

    CHAT_FOLDERS = [
        "Individual_Chats",
        "Group_Chats",
        "Broadcasts",
        "Channels",
        "Other_Chats"
    ]

    def load_settings(self):

        try:

            with self.SETTINGS_FILE.open(
                "r", encoding="utf-8"
            ) as file:

                return json.load(file)

        except (OSError, ValueError):

            return {}


    def save_settings(self, parent, archive):

        settings = {
            "parent_directory": str(parent),
            "archive_directory": str(archive)
        }

        self.SETTINGS_FILE.parent.mkdir(
            parents = True,
            exist_ok = True
        )

        temp_file = self.SETTINGS_FILE.with_suffix(".part")

        with temp_file.open(
            "w", encoding="utf-8"
        ) as file:

            json.dump(settings, file, indent=4)

        temp_file.replace(self.SETTINGS_FILE)


    def get_backup_root(self, parent):

        parent = Path(parent).expanduser().resolve()

        if parent.name.lower() == "whatsapp_backups":
            return parent

        return parent / "WhatsApp_Backups"


    def is_existing_archive(self, path):

        return (
            (path / "export_summary.txt").is_file()

            or any(
                (path /  folder).is_dir()
                for folder in self.CHAT_FOLDERS
            )
        )

    def find_existing_archives(self, backup_root):

        base = Path(backup_root) / "Exported_Chats"

        archives = []

        if not base.is_dir():
            return archives

        if self.is_existing_archive(base):
            archives.append(base)

        for folder in base.glob("WhatsApp_Export_*"):

            if(
                folder.is_dir()
                and self.is_existing_archive(folder)
            ):
                archives.append(folder)

        return archives