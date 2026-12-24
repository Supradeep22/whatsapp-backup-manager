import re

from pathlib import Path
from datetime import datetime, timezone, timedelta
from itertools import groupby
from contextlib import closing

from core.text_file_sync import TextFileSync

class ChatExporter:

    FOLDER_MAPPING = {
        "Individual": "Individual_Chats",
        "Group": "Group_Chats",
        "Broadcast": "Broadcasts",
        "Channel": "Channels",
        "Other": "Other_Chats"
    }

    TIMEZONE = timezone(timedelta(hours=5, minutes=30))

    def __init__(self, chat_extractor, transaction=None, cancel_check = None):
        self.extractor = chat_extractor
        self.existing_chat_files = {}
        self.transaction = transaction
        self.cancel_check = cancel_check or (lambda: None)
        

    def sanitize_filename(self, filename):
        filename = re.sub(
            r'[<>:"/\\|?*\x00-\x1f]',
            "_",
            str(filename)
        )

        filename = filename.strip(" .")
        filename = filename[:80].rstrip(" .")

        return filename or "Unknown"

    def format_timestamp(self, timestamp):
        if not timestamp or timestamp < 0:
            return "Unknown time"

        try:
            # Convert milliseconds to seconds

            if timestamp >= 100_000_000_000:
                timestamp = timestamp / 1000


            date = datetime.fromtimestamp(
                timestamp,
                tz=self.TIMEZONE
            )

            return date.strftime("%d/%m/%Y, %I:%M:%S %p")


        except (ValueError, OverflowError, OSError):
            return "Unknown time"


    def format_message(self, message):
        timestamp = self.format_timestamp(
            message["timestamp"]
        )

        sender = message["sender"] or "Unknown"

        text = message["message"]
        caption = message["media_caption"]
        mime_type = message["mime_type"]
        quoted = message["quoted_message"]

        parts = []

        if quoted:
            parts.append(f"[Quoted: {quoted}]")

        if mime_type:
            parts.append(f"[Media: {mime_type}]")

        if text:
            parts.append(text)

        if caption and caption != text:
            parts.append(caption)

        if not text and not caption and not mime_type:
            parts.append(
                f"[Non-text message: type "
                f"{message['message_type']}]"
            )

        content = "\n".join(parts)

        return f"[{timestamp}] {sender}: {content}"

    def export_chat(self, chat, output_directory, messages):

        chat_id = chat["chat_id"]

        existing_file = self.existing_chat_files.get(chat_id)

        if existing_file:

            file_path = existing_file

        else:

            folder_name = self.FOLDER_MAPPING.get(
                chat["chat_type"],
                "Other_Chats"
            )

            folder = Path(output_directory) / folder_name

            folder.mkdir(parents=True, exist_ok=True)

            safe_name = self.sanitize_filename(
                chat["chat_name"]
            )

            filename = f"{chat_id}_{safe_name}.txt"

            file_path = folder / filename

        status = TextFileSync.write_if_changed(
            file_path,
            self.generate_chat_content(chat, messages),
            transaction=self.transaction
        )

        self.existing_chat_files[chat_id] = file_path

        return chat["total_messages"], status

    def export_unlinked_messages(self, output_directory):

        expected_count = (
            self.extractor.get_orphan_message_count()
        )

        file_path = (
            Path(output_directory)
            / "Unlinked_Messages.txt"
        )

        def generate_content(messages):

            yield "Unlinked WhatsApp Message Records\n"

            yield f"Total Messages: {expected_count}\n"

            yield "=" * 60 + "\n\n"

            actual_count = 0

            for message in messages:

                actual_count += 1

                yield (
                    f"[Message ID: {message['message_id']}, "
                    f"Chat ID: {message['chat_id']}]"
                )

                yield self.format_message(message) + "\n"

            if actual_count != expected_count:

                raise RuntimeError(
                    "Unlinked message count mismatch."
                )

        with closing(
            self.extractor.iter_messages()
        ) as messages:

            TextFileSync.write_if_changed(
                file_path,
                generate_content(messages),
                transaction=self.transaction
            )

        return expected_count

    def export_all_chats(
        self,
        destination,
        progress_callback=None
    ):

        output_directory = Path(destination).resolve()

        output_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        self.existing_chat_files = (
            self.load_existing_chat_files(
                output_directory
            )
        )

        chats = self.extractor.get_all_chats()

        chat_mapping = {
            chat["chat_id"]: chat
            for chat in chats
        }

        total_chats = len(chats)

        created_chats = 0
        updated_chats = 0
        unchanged_chats = 0

        exported_messages = 0

        processed_chats = set()

        print(
            f"\nProcessing {total_chats:,} "
            "conversations using SQL streaming...\n"
        )

        with closing(
            self.extractor.iter_linked_messages()
        ) as message_stream:

            grouped_messages = groupby(
                message_stream,
                key=lambda message: message["chat_id"]
            )

            for index, (chat_id, messages) in enumerate(
                grouped_messages,
                start=1
            ):
                self.cancel_check()

                chat = chat_mapping.get(chat_id)

                if chat is None:

                    raise RuntimeError(
                        f"Unexpected chat ID: {chat_id}"
                    )

                if chat_id in processed_chats:

                    raise RuntimeError(
                        f"Duplicate chat group: {chat_id}"
                    )

                message_count, status = self.export_chat(
                    chat,
                    output_directory,
                    messages
                )

                processed_chats.add(chat_id)

                exported_messages += message_count

                if status == "created":

                    created_chats += 1

                elif status == "updated":

                    updated_chats += 1

                elif status == "unchanged":

                    unchanged_chats += 1

                if index % 100 == 0 or index == total_chats:

                    progress = index / total_chats * 100

                    print(
                        f"[{index}/{total_chats}] "
                        f"{progress:.2f}% completed"
                    )

                    if progress_callback:

                        progress_callback(
                            index,
                            total_chats
                        )

        if processed_chats != set(chat_mapping):

            raise RuntimeError(
                "Not all expected chats were processed."
            )

        unlinked_messages = (
            self.export_unlinked_messages(
                output_directory
            )
        )

        total_exported = (
            exported_messages + unlinked_messages
        )

        expected_total = self.extractor.db.get_row_count(
            "message"
        )

        if total_exported != expected_total:

            raise RuntimeError(
                "Message export verification failed."
            )

        summary = {
            "total_processed_chats": total_chats,
            "created_chats": created_chats,
            "updated_chats": updated_chats,
            "unchanged_chats": unchanged_chats,
            "linked_messages": exported_messages,
            "unlinked_messages": unlinked_messages,
            "total_exported_messages": total_exported,
            "verification": "PASSED"
        }

        summary_path = (
            output_directory / "export_summary.txt"
        )

        TextFileSync.write_if_changed(
            summary_path,
            (
                f"{key}: {value}\n"
                for key, value in summary.items()
            ),
            transaction=self.transaction
        )

        return output_directory, summary
    
    def load_existing_chat_files(self, output_directory):

        output_directory = Path(output_directory)

        existing_files = {}

        for folder_name in self.FOLDER_MAPPING.values():

            folder = output_directory / folder_name

            if not folder.is_dir():
                continue

            for file in folder.glob("*.txt"):

                match = re.match(r"^(\d+)_", file.stem)

                if not match:
                    continue

                chat_id = int(match.group(1))

                if chat_id in existing_files:

                    raise RuntimeError(
                        f"Duplicate chat files found for ID {chat_id}"
                    )

                existing_files[chat_id] = file

        return existing_files

    def generate_chat_content(self, chat, messages):

        expected_count = chat["total_messages"]

        yield f"Chat: {chat['chat_name']}\n"

        yield f"Chat ID: {chat['chat_id']}\n"

        yield f"Chat JID: {chat['chat_jid']}\n"

        yield f"Chat Type: {chat['chat_type']}\n"

        yield f"Total Messages: {expected_count}\n"

        yield "Timezone: IST (UTC+05:30)\n"

        yield "=" * 60 + "\n\n"

        actual_count = 0

        for message in messages:

            yield self.format_message(message) + "\n"

            actual_count += 1

        if actual_count != expected_count:

            raise RuntimeError(
                f"Message count mismatch for chat "
                f"{chat['chat_id']}: expected "
                f"{expected_count}, got {actual_count}"
            )