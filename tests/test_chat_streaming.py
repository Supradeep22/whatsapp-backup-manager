import sqlite3

import pytest

from contextlib import closing

from core.database_manager import DatabaseManager
from core.chat_extractor import ChatExtractor
from core.chat_exporter import ChatExporter


@pytest.fixture
def database(tmp_path):

    database_path = tmp_path / "test.db"

    with closing(
        sqlite3.connect(database_path)
    ) as conn:

        conn.executescript("""
            CREATE TABLE jid (
                _id INTEGER PRIMARY KEY,
                raw_string TEXT,
                server TEXT
            );

            CREATE TABLE chat (
                _id INTEGER PRIMARY KEY,
                jid_row_id INTEGER,
                subject TEXT,
                archived INTEGER,
                hidden INTEGER
            );

            CREATE TABLE message (
                _id INTEGER PRIMARY KEY,
                chat_row_id INTEGER,
                key_id TEXT,
                timestamp INTEGER,
                from_me INTEGER,
                message_type INTEGER,
                text_data TEXT,
                sender_jid_row_id INTEGER
            );

            CREATE TABLE message_media (
                message_row_id INTEGER PRIMARY KEY,
                mime_type TEXT,
                media_caption TEXT
            );

            CREATE TABLE message_quoted (
                message_row_id INTEGER PRIMARY KEY,
                text_data TEXT
            );

            INSERT INTO jid VALUES
                (1, 'test1@s.whatsapp.net', 's.whatsapp.net'),
                (2, 'test2@g.us', 'g.us');

            INSERT INTO chat VALUES
                (101, 1, NULL, 0, 0),
                (102, 2, 'Test Group', 0, 0);

            INSERT INTO message VALUES
                (1, 101, 'key-1', 200, 1, 0, 'Second', 1),
                (2, 101, 'key-2', 100, 0, 0, 'First', 1),
                (3, 102, 'key-3', 100, 1, 0, 'Group Message', 1),
                (4, 999, 'key-4', 100, 0, 0, 'Unlinked', 1);
        """)

        conn.commit()

    db = DatabaseManager(database_path)

    db.connect()

    try:

        yield db

    finally:

        db.disconnect()


def test_message_stream_order(database):

    extractor = ChatExtractor(database)

    messages = list(
        extractor.iter_linked_messages()
    )

    ids = [
        message["message_id"]
        for message in messages
    ]

    assert ids == [2, 1, 3]

    assert messages[:2] == extractor.get_messages(101)


def test_unlinked_records(database):

    extractor = ChatExtractor(database)

    messages = list(
        extractor.iter_messages()
    )

    assert len(messages) == 1

    assert messages[0]["message_id"] == 4


def test_full_export_twice(database, tmp_path):

    extractor = ChatExtractor(database)

    exporter = ChatExporter(extractor)

    archive = tmp_path / "archive"

    _, first = exporter.export_all_chats(
        archive
    )

    assert first["created_chats"] == 2

    assert first["total_exported_messages"] == 4

    _, second = exporter.export_all_chats(
        archive
    )

    assert second["created_chats"] == 0

    assert second["updated_chats"] == 0

    assert second["unchanged_chats"] == 2

    assert second["total_exported_messages"] == 4


def test_only_changed_conversation_updated(
    database,
    tmp_path
):

    extractor = ChatExtractor(database)

    exporter = ChatExporter(extractor)

    archive = tmp_path / "archive"

    exporter.export_all_chats(archive)

    database.disconnect()

    with closing(
        sqlite3.connect(database.database_path)
    ) as conn:

        conn.execute("""
            UPDATE message

            SET text_data = 'Edited message'

            WHERE _id = 1
        """)

        conn.commit()

    database.connect()

    _, summary = exporter.export_all_chats(
        archive
    )

    assert summary["created_chats"] == 0

    assert summary["updated_chats"] == 1

    assert summary["unchanged_chats"] == 1

    assert summary["total_exported_messages"] == 4