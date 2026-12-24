import re
import json
import sqlite3
import hashlib

from pathlib import Path
from contextlib import closing
from collections import defaultdict


class ArchiveValidationError(RuntimeError):
    pass


class ArchiveGuard:

    CHAT_FOLDERS = [
        "Individual_Chats",
        "Group_Chats",
        "Broadcasts",
        "Channels",
        "Other_Chats"
    ]

    def __init__(self, archive_directory):

        self.archive_directory = Path(archive_directory)

        self.state_path = (
            self.archive_directory / ".archive_state.json"
        )

        self.state = None

    @staticmethod
    def fingerprint(*values):

        data = json.dumps(
            values,
            ensure_ascii=False,
            separators=(",", ":")
        )

        return hashlib.sha256(
            data.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def hash_file(file_path):

        checksum = hashlib.sha256()

        with Path(file_path).open("rb") as file:

            while chunk := file.read(1024 * 1024):

                checksum.update(chunk)

        return checksum.hexdigest()

    def load_state(self):

        if not self.state_path.exists():
            return None

        try:

            with self.state_path.open(
                "r",
                encoding="utf-8"
            ) as file:

                state = json.load(file)

            if state.get("version") != 1:

                raise ArchiveValidationError(
                    "Unsupported archive state version."
                )

            return state

        except (OSError, ValueError, AttributeError):

            raise ArchiveValidationError(
                "Archive state is invalid or corrupted."
            ) from None

    def save_state(self, transaction=None):

        if transaction:

            temp_path = transaction.new_temp_path()

        else:

            self.archive_directory.mkdir(
                parents=True,
                exist_ok=True
            )

            temp_path = self.state_path.with_suffix(
                ".part"
            )

        try:

            with temp_path.open(
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(
                    self.state,
                    file,
                    separators=(",", ":")
                )

            if transaction:

                transaction.stage_replace(
                    temp_path,
                    self.state_path
                )

            else:

                temp_path.replace(self.state_path)

        finally:

            temp_path.unlink(missing_ok=True)


    def read_database_identities(self, database_path):

        database_path = Path(database_path).resolve()

        uri = database_path.as_uri() + "?mode=ro"

        chats = {}
        media = {}

        with closing(sqlite3.connect(uri, uri=True)) as conn:

            chat_query = """
                SELECT
                    c._id,
                    j.raw_string

                FROM chat c

                LEFT JOIN jid j
                    ON c.jid_row_id = j._id

                JOIN (
                    SELECT DISTINCT chat_row_id
                    FROM message
                ) active
                    ON active.chat_row_id = c._id
            """

            for chat_id, jid in conn.execute(chat_query):

                chats[str(chat_id)] = (
                    self.fingerprint(jid.strip())
                    if jid and jid.strip()
                    else None
                )

            media_query = """
                SELECT
                    m._id,
                    m.chat_row_id,
                    m.key_id,
                    m.from_me

                FROM message_media mm

                JOIN message m
                    ON mm.message_row_id = m._id

                JOIN chat c
                    ON m.chat_row_id = c._id

                JOIN jid j
                    ON c.jid_row_id = j._id

                WHERE j.server IN (
                    'g.us',
                    's.whatsapp.net',
                    'lid',
                    'c.us'
                )
            """

            for message_id, chat_id, key, from_me in (
                conn.execute(media_query)
            ):

                media[str(message_id)] = (
                    self.fingerprint(
                        chat_id,
                        key,
                        from_me
                    )
                    if key
                    else None
                )

        return {
            "chats": chats,
            "media": media
        }

    def read_existing_chat_headers(self):

        identities = {}

        for folder_name in self.CHAT_FOLDERS:

            folder = self.archive_directory / folder_name

            if not folder.is_dir():
                continue

            for file_path in folder.glob("*.txt"):

                match = re.match(
                    r"^(\d+)_",
                    file_path.stem
                )

                if not match:
                    continue

                chat_id = match.group(1)

                if chat_id in identities:

                    raise ArchiveValidationError(
                        f"Duplicate chat ID: {chat_id}"
                    )

                jid = None

                with file_path.open(
                    "r",
                    encoding="utf-8"
                ) as file:

                    for _ in range(15):

                        line = file.readline()

                        if not line:
                            break

                        if line.startswith("===="):
                            break

                        if line.startswith("Chat JID:"):

                            jid = line.split(":", 1)[1].strip()
                            break

                identities[chat_id] = (
                    self.fingerprint(jid)
                    if jid and jid != "None"
                    else None
                )

        return identities

    @staticmethod
    def validate_identity(
        old,
        current,
        identity_type,
        require_overlap=False
    ):

        common_ids = old.keys() & current.keys()

        matched = 0

        for row_id in common_ids:

            if old[row_id] != current[row_id]:

                raise ArchiveValidationError(
                    f"{identity_type} identity conflict "
                    f"for row ID {row_id}."
                )

            if old[row_id] is not None:

                matched += 1

        if require_overlap and old and matched == 0:

            raise ArchiveValidationError(
                "No verified identity overlap with "
                "the existing archive."
            )

        # Check whether a known identity has moved
        # to a different numeric row ID.
        old_reverse = defaultdict(set)
        new_reverse = defaultdict(set)

        for row_id, identity in old.items():

            if identity is not None:
                old_reverse[identity].add(row_id)

        for row_id, identity in current.items():

            if identity is not None:
                new_reverse[identity].add(row_id)

        for identity in old_reverse.keys() & new_reverse.keys():

            old_ids = old_reverse[identity]
            new_ids = new_reverse[identity]

            if (
                len(old_ids) == 1
                and len(new_ids) == 1
                and old_ids != new_ids
            ):

                raise ArchiveValidationError(
                    f"{identity_type} row IDs have changed. "
                    "Use a separate archive or investigate "
                    "the database lineage."
                )

        return matched

    @staticmethod
    def validate_freshness(
        old_timestamp,
        old_hash,
        new_timestamp,
        new_hash
    ):

        if old_timestamp is None:
            return

        if new_hash == old_hash:
            return

        if new_timestamp <= old_timestamp:

            raise ArchiveValidationError(
                "This backup is older than, or conflicts "
                "with, the last completed backup."
            )

    def prepare(
        self,
        device_id,
        backup_timestamp,
        encrypted_path,
        database_path,
        previous_database,
        transaction=None
    ):

        device_fingerprint = self.fingerprint(device_id)

        backup_hash = self.hash_file(encrypted_path)

        current = self.read_database_identities(database_path)

        state = self.load_state()

        if state is None:

            # First run after introducing archive validation.
            headers = self.read_existing_chat_headers()

            baseline = {
                "chats": {},
                "media": {}
            }

            if headers:

                if not Path(previous_database).is_file():

                    raise ArchiveValidationError(
                        "Existing archive found, but its "
                        "previous database is unavailable."
                    )

                baseline = self.read_database_identities(
                    previous_database
                )

                known_headers = {
                    row_id: identity
                    for row_id, identity in headers.items()
                    if identity is not None
                }

                if not known_headers:

                    raise ArchiveValidationError(
                        "Existing archive headers cannot "
                        "be verified automatically."
                    )

                self.validate_identity(
                    known_headers,
                    baseline["chats"],
                    "Chat",
                    require_overlap=True
                )

                baseline["chats"].update(
                    known_headers
                )

            state = {
                "version": 1,
                "device": device_fingerprint,
                "last_timestamp": None,
                "last_hash": None,
                "chats": baseline["chats"],
                "media": baseline["media"]
            }

        if state["device"] != device_fingerprint:

            raise ArchiveValidationError(
                "This archive belongs to a different device."
            )

        self.validate_freshness(
            state["last_timestamp"],
            state["last_hash"],
            backup_timestamp,
            backup_hash
        )

        chat_matches = self.validate_identity(
            state["chats"],
            current["chats"],
            "Chat",
            require_overlap=bool(state["chats"])
        )

        media_matches = self.validate_identity(
            state["media"],
            current["media"],
            "Media"
        )

        # Preserve previously observed identities.
        state["chats"].update(current["chats"])
        state["media"].update(current["media"])

        self.state = state

        # Reserve validated identities before writing files.
        if transaction is None:
            self.save_state()

        return {
            "backup_timestamp": backup_timestamp,
            "backup_hash": backup_hash,
            "verified_chats": chat_matches,
            "verified_media": media_matches
        }

    def mark_completed(self, validation, transaction=None):

        previous_timestamp = (
            self.state["last_timestamp"] or 0
        )

        self.state["last_timestamp"] = max(
            previous_timestamp,
            validation["backup_timestamp"]
        )

        self.state["last_hash"] = validation["backup_hash"]

        self.save_state(transaction=transaction)
        