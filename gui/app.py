import queue
import threading
from core.whatsapp_variant import WhatsAppVariant

from core.backup_errors import (
    BackupCancelled,
    get_error_message
)
from core.app_logging import log_event

from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.key_store import KeyStore
from core.settings_manager import SettingsManager
from core.backup_service import (
    BackupService,
    KeyRejectedError
)


ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("green")


class WhatsAppBackupApp(ctk.CTk):

    def __init__(self):

        super().__init__()

        self.title("WhatsApp Backup Manager")
        self.geometry("760x820")
        self.minsize(650, 760)

        self.settings_manager = SettingsManager()
        self.settings = self.settings_manager.load_settings()

        try:
            self.variant = WhatsAppVariant.from_label(
                self.settings.get(
                    "selected_variant",
                    "WhatsApp"
                )
            )

        except ValueError:

            self.variant = WhatsAppVariant.WHATSAPP

        self.key_store = KeyStore(variant=self.variant)

        self.events = queue.Queue()

        self.running = False
        self.rejected_variants = set()

        self.create_widgets()

        self.after(100, self.process_events)

        self.protocol(
            "WM_DELETE_WINDOW",
            self.on_close
        )

        self.cancel_event = threading.Event()


    def create_widgets(self):

        title = ctk.CTkLabel(
            self,
            text="WhatsApp Backup Manager",
            font=("Segoe UI", 28, "bold")
        )

        title.pack(pady=(25, 5))

        subtitle = ctk.CTkLabel(
            self,
            text="Secure local chat and media archive",
            text_color="gray"
        )

        subtitle.pack(pady=(0, 20))

        self.container = ctk.CTkFrame(
            self,
            corner_radius=14
        )

        self.container.pack(
            fill="both",
            expand=True,
            padx=25,
            pady=(0, 25)
        )

        ctk.CTkLabel(
            self.container,
            text="WhatsApp Application",
            font=("Segoe UI", 15, "bold")
        ).pack(
            anchor="w",
            padx=20,
            pady=(20,8)
        )

        self.variant_selector = ctk.CTkOptionMenu(
            self.container,
            values=[
                variant.label
                for variant in WhatsAppVariant
            ],
            command=self.on_variant_changed,
            height=38
        )

        self.variant_selector.set(
            self.variant.label
        )

        self.variant_selector.pack(
            fill="x",
            padx=20
        )

        ctk.CTkLabel(
            self.container,
            text="Parent Directory",
            font=("Segoe UI", 15, "bold")
        ).pack(
            anchor="w",
            padx=20,
            pady=(20, 8)
        )

        path_frame = ctk.CTkFrame(
            self.container,
            fg_color="transparent"
        )

        path_frame.pack(
            fill="x",
            padx=20
        )

        self.path_entry = ctk.CTkEntry(
            path_frame,
            height=38,
            placeholder_text="Select backup parent directory"
        )

        self.path_entry.pack(
            side="left",
            fill="x",
            expand=True,
            padx=(0, 10)
        )

        previous_path = self.settings.get(
            "parent_directory", ""
        )

        if previous_path:
            self.path_entry.insert(0, previous_path)

        self.browse_button = ctk.CTkButton(
            path_frame,
            text="Browse",
            width=90,
            height=38,
            command=self.browse_directory
        )

        self.browse_button.pack(side="right")

        self.location_label = ctk.CTkLabel(
            self.container,
            text="WhatsApp_Backups will be located here.",
            text_color="gray",
            wraplength=600,
            justify="left"
        )

        self.location_label.pack(
            anchor="w",
            padx=20,
            pady=(8, 15)
        )

        ctk.CTkLabel(
            self.container,
            text="Encryption Key",
            font=("Segoe UI", 15, "bold")
        ).pack(
            anchor="w",
            padx=20,
            pady=(5, 8)
        )

        self.key_entry = ctk.CTkEntry(
            self.container,
            height=38,
            show="●",
            placeholder_text="Enter 64-character key"
        )

        self.key_entry.pack(
            fill="x",
            padx=20
        )

        self.key_status = ctk.CTkLabel(
            self.container,
            text="",
            wraplength=600
        )

        self.key_status.pack(
            anchor="w",
            padx=20,
            pady=(5, 15)
        )

        self.update_key_status()

        self.start_button = ctk.CTkButton(
            self.container,
            text="Start Backup",
            height=44,
            font=("Segoe UI", 16, "bold"),
            command=self.start_backup
        )
        self.cancel_button = ctk.CTkButton(
            self,
            text="Cancel Backup",
            command=self.request_cancel,
            state="disabled",
            fg_color="#B91C1C",
            hover_color="#991B1B"
        )

        self.start_button.pack(
            fill="x",
            padx=20,
            pady=10
        )

        self.status_label = ctk.CTkLabel(
            self.container,
            text="Ready to start backup."
        )

        self.status_label.pack(
            anchor="w",
            padx=20,
            pady=(15, 5)
        )

        self.progress_bar = ctk.CTkProgressBar(
            self.container,
            height=12
        )

        self.progress_bar.pack(
            fill="x",
            padx=20,
            pady=5
        )

        self.progress_bar.set(0)

        self.percentage_label = ctk.CTkLabel(
            self.container,
            text="0%"
        )

        self.percentage_label.pack()

        self.logs = ctk.CTkTextbox(
            self.container,
            height=150,
            corner_radius=10
        )

        self.logs.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=(5, 20)
        )

        self.logs.configure(state="disabled")

        self.update_location()

    def on_variant_changed(self, label):

        if self.running:
            return

        self.variant = WhatsAppVariant.from_label(label)

        self.key_store = KeyStore(
            variant=self.variant
        )

        self.key_entry.delete(0, "end")

        self.update_key_status()

        self.update_location()

    def browse_directory(self):

        selected = filedialog.askdirectory(
            title="Select backup parent directory"
        )

        if selected:

            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, selected)

            self.update_location()

    def update_location(self):

        parent = self.path_entry.get().strip()

        if not parent:
            self.location_label.configure(
                text=(
                    f"{self.variant.archive_folder} "
                    "will be located here."
                )
            )
            return

        root = self.settings_manager.get_backup_root(parent, self.variant)

        self.location_label.configure(text=f"Backup location: {root}")

    def update_key_status(self):

        if self.variant in self.rejected_variants:

            self.key_status.configure(
                text=(
                    f"Enter the current "
                    f"{self.variant.label} encryption key."
                ),
                text_color = "#fbbf24"
            )

            return

        saved_key = self.key_store.load_key()

        if saved_key:

            self.key_status.configure(
                text=(
                    f"{self.variant.label} key securely stored. "
                    "Leave empty to reuse it."
                ),
                text_color = "#4ade80"
            )

        else:

            self.key_status.configure(
                text=(
                    f"No saved {self.variant.label} key found. "
                    "Enter the encryption key."
                ),
                text_color = "#fbbf24"
            )


    def select_archive(self, backup_root):

        candidates = (
            self.settings_manager.find_existing_archives(
                backup_root
            )
        )

        variant_archives = self.settings.get(
            "variant_archives",
            {}
        )

        previous = (
            variant_archives.get(self.variant.name)
            if isinstance(variant_archives, dict)
            else None
        )

        if not previous and self.variant is WhatsAppVariant.WHATSAPP:
            previous = self.settings.get(
                "archive_directory"
            )

        if previous:

            previous = Path(previous).resolve()

            if previous in candidates:
                return previous

        if len(candidates) == 1:

            return candidates[0]

        if len(candidates) > 1:

            messagebox.showinfo(
                "Existing backups",
                "Multiple existing archives were found. "
                "Select the one you want to update."
            )

            selected = filedialog.askdirectory(
                initialdir=str(
                    backup_root / "Exported_Chats"
                ),
                title="Select permanent archive"
            )

            if not selected:
                return None

            selected = Path(selected).resolve()

            if selected not in candidates:

                raise ValueError(
                    "Select one of the existing archives."
                )

            return selected

        return backup_root / "Exported_Chats"

    def set_controls(self, enabled):

        state = "normal" if enabled else "disabled"

        self.start_button.configure(state=state)
        self.browse_button.configure(state=state)
        self.path_entry.configure(state=state)
        self.key_entry.configure(state=state)
        self.variant_selector.configure(state=state)

    def append_log(self, message):

        self.logs.configure(state="normal")

        self.logs.insert("end", message + "\n")
        self.logs.see("end")

        self.logs.configure(state="disabled")

    def start_backup(self):

        if self.running:
            return

        parent = self.path_entry.get().strip()

        if not parent:

            messagebox.showwarning(
                "Missing directory",
                "Please select a parent directory."
            )

            return

        entered_key = self.key_entry.get().strip()

        encryption_key = entered_key

        if (not encryption_key and self.variant not in self.rejected_variants):

            encryption_key = self.key_store.load_key()

        if not encryption_key:

            self.key_entry.focus_set()

            messagebox.showwarning(
                "Missing encryption key",
                f"Please enter your {self.variant.label} encryption key."
            )

            return

        try:

            encryption_key = self.key_store.normalize_key(
                encryption_key
            )

            backup_root = (
                self.settings_manager.get_backup_root(
                    parent,
                    self.variant
                )
            )

            if "onedrive" in str(backup_root).lower():

                confirmed = messagebox.askyesno(
                    "Cloud-synchronized directory",
                    "This location appears to be in OneDrive. "
                    "Your private chats may be synchronized "
                    "to cloud storage. Continue?"
                )

                if not confirmed:
                    return

            archive_directory = self.select_archive(
                backup_root
            )

            if archive_directory is None:
                return

            self.settings_manager.save_settings(
                parent,
                archive_directory,
                self.variant
            )

            self.settings = (
                self.settings_manager.load_settings()
            )

        except (ValueError, OSError) as error:

            messagebox.showerror(
                "Configuration error",
                str(error)
            )

            return

        self.update_location()

        self.key_entry.delete(0, "end")

        self.running = True
        self.set_controls(False)

        self.progress_bar.set(0)
        self.percentage_label.configure(text="0%")

        self.logs.configure(state="normal")
        self.logs.delete("1.0", "end")
        self.logs.configure(state="disabled")

        # Reset cancellation state for the new backup
        self.cancel_event.clear()

        self.cancel_button.configure(
            state="normal",
            text="Cancel Backup"
        )

        worker = threading.Thread(
            target=self.backup_worker,
            args=(
                backup_root,
                archive_directory,
                encryption_key,
                self.variant
            ),
            daemon=True
        )

        worker.start()


    def backup_worker(
        self,
        backup_root,
        archive_directory,
        encryption_key,
        variant
    ):

        def progress(value, message):

            self.events.put(
                ("progress", value, message)
            )

        log_event("backup_started")

        try:

            service = BackupService()

            result = service.run_backup(
                backup_root,
                archive_directory,
                encryption_key,
                progress,
                cancel_event=self.cancel_event,
                variant=variant
            )

            if not result.get("key_saved", True):

                log_event("key_storage_failed")

            log_event("backup_completed")

            self.events.put(
                ("success", result)
            )

        except BackupCancelled:

            log_event("backup_cancelled")

            self.events.put(
                ("cancelled",)
            )

        except KeyRejectedError:

            log_event(
                "key_rejected",
                "invalid_key"
            )

            self.events.put(
                (
                    "key_error",
                    "The encryption key was rejected. "
                    "Please enter the correct key."
                )
            )

        except Exception as error:

            code, message = get_error_message(error)

            log_event(
                "backup_failed",
                code
            )

            self.events.put(
                ("error", message)
            )

    def finish_backup(self):

        self.running = False
        self.set_controls(True)

        self.cancel_button.configure(state="disabled", text="Cancel Backup")

    def on_backup_success(self, result):

        self.finish_backup()

        self.rejected_variants.discard(self.variant)

        self.update_key_status()

        self.progress_bar.set(1)

        self.percentage_label.configure(
            text="100%"
        )

        chat_summary = result["chat_summary"]
        media_summary = result["media_summary"]

        media_created = media_summary.get("created", 0)

        media_updated = media_summary.get("updated", 0)

        media_unchanged = media_summary.get("unchanged", 0)

        media_missing = media_summary.get("not_on_phone", 0)

        total_transfers = media_created + media_updated

        message = (
            "Backup process completed!\n\n"

            f"Chats created: "
            f"{chat_summary['created_chats']:,}\n"

            f"Chats updated: "
            f"{chat_summary['updated_chats']:,}\n"

            f"Chats unchanged: "
            f"{chat_summary.get('unchanged_chats', 0):,}\n"

            f"Messages exported: "
            f"{chat_summary['total_exported_messages']:,}\n\n"

            "MEDIA SUMMARY\n"

            f"New media: {media_created:,}\n"

            f"Updated media: {media_updated:,}\n"

            f"Unchanged media: {media_unchanged:,}\n"

            f"Not available on phone: {media_missing:,}\n"

            f"Total USB transfers: {total_transfers:,}\n\n"

            f"Location:\n"
            f"{result['archive_directory']}"
        )
        

        self.append_log(message)

        failed = (
            media_summary.get("transfer_failed", 0)
            + media_summary.get("checksum_mismatch", 0)
            + media_summary.get("checksum_unavailable", 0)
        )

        if failed:

            messagebox.showwarning(
                "Backup completed with warnings",
                message + f"\n\nFailed media transfers: {failed}"
            )

        else:

            messagebox.showinfo(
                "Backup Completed",
                message
            )

        if not result["key_saved"]:

            messagebox.showwarning(
                "Key storage warning",
                "The backup succeeded, but Windows did not "
                "allow the encryption key to be saved."
            )

    def on_close(self):

        if self.running:

            messagebox.showwarning(
                "Backup running",
                "Please wait until the backup finishes."
            )

            return

        self.destroy()

    def request_cancel(self):

        if not self.running:
            return

        self.cancel_event.set()

        self.cancel_button.configure(
            state="disabled",
            text="Cancelling..."
        )

    def process_events(self):

        try:

            while True:

                event = self.events.get_nowait()

                event_type = event[0]

                if event_type == "progress":

                    value, message = event[1:]

                    self.progress_bar.set(value)

                    self.percentage_label.configure(
                        text=f"{value * 100:.0f}%"
                    )

                    self.status_label.configure(
                        text=message
                    )

                    self.append_log(message)

                    if value >= 0.99:
                        self.cancel_button.configure(state="disabled",text="Finalizing...")

                elif event_type == "success":

                    self.on_backup_success(event[1])

                elif event_type == "cancelled":
                    self.finish_backup()

                    messagebox.showinfo(
                        "Backup Cancelled",
                        "The backup was cancelled successfully.\n\n"
                        "The previous archive has been preserved."
                    )

                elif event_type == "key_error":

                    self.rejected_variants.add(self.variant)

                    self.finish_backup()

                    self.update_key_status()

                    self.status_label.configure(text="Encryption authentication failed.")

                    messagebox.showerror("Encryption key error", event[1])

                elif event_type == "error":

                    self.finish_backup()

                    self.status_label.configure(
                        text="Backup failed."
                    )

                    self.append_log(event[1])

                    messagebox.showerror(
                        "Backup failed",
                        event[1]
                    )

        except queue.Empty:

            pass

        self.after(100, self.process_events)
