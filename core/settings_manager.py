import os
import json

from pathlib import Path
from core.whatsapp_variant import WhatsAppVariant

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


    def save_settings(self, parent, archive,variant=WhatsAppVariant.WHATSAPP):

        settings = self.load_settings()

        if not isinstance(settings, dict):

            settings = {}

        archives = settings.get("variant_archives", {})

        if not isinstance(archives, dict):
            archives = {}

        # Preserve the existing regular WhatsApp archive

        if (
            "archive_directory" in settings
            and WhatsAppVariant.WHATSAPP.name not in archives
        ):
            archives[WhatsAppVariant.WHATSAPP.name] = (
                settings["archive_directory"]
            )

        # Remember archive for the selected variant
        archives[variant.name] = str(archive)

        settings.update(
            parent_directory=str(parent),
            variant_archives=archives,
            selected_variant=variant.label
        )

        # Maintain backward compatibility
        if variant is WhatsAppVariant.WHATSAPP:

            settings["archive_directory"] = str(archive)

        self.SETTINGS_FILE.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temp_file = self.SETTINGS_FILE.with_suffix(".part")

        with temp_file.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(settings, file, indent=4)

        temp_file.replace(self.SETTINGS_FILE)


    def get_backup_root(self, parent, variant=WhatsAppVariant.WHATSAPP):

        parent = Path(parent).expanduser().resolve()

        if parent.name.lower() == variant.archive_folder.lower():

            return parent

        if parent.name.lower() in {
            item.archive_folder.lower()
            for item in WhatsAppVariant
        }:
            parent = parent.parent

        return parent / variant.archive_folder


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