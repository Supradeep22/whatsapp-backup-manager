import hashlib

import pytest

from core.archive_guard import (
    ArchiveGuard,
    ArchiveValidationError
)


def test_identical_fingerprints():

    first = ArchiveGuard.fingerprint("test-user")

    second = ArchiveGuard.fingerprint("test-user")

    assert first == second


def test_different_fingerprints():

    first = ArchiveGuard.fingerprint("user-a")

    second = ArchiveGuard.fingerprint("user-b")

    assert first != second


def test_file_checksum(tmp_path):

    file_path = tmp_path / "sample.txt"

    content = b"Example backup content"

    file_path.write_bytes(content)

    expected = hashlib.sha256(content).hexdigest()

    assert ArchiveGuard.hash_file(file_path) == expected


def test_same_chat_identity():

    old = {"105": "identity-a"}

    current = {"105": "identity-a"}

    matched = ArchiveGuard.validate_identity(
        old,
        current,
        "Chat"
    )

    assert matched == 1


def test_new_chat_is_allowed():

    old = {"105": "identity-a"}

    current = {
        "105": "identity-a",
        "106": "identity-b"
    }

    matched = ArchiveGuard.validate_identity(
        old,
        current,
        "Chat"
    )

    assert matched == 1


def test_chat_id_conflict():

    old = {"105": "identity-a"}

    current = {"105": "identity-b"}

    with pytest.raises(ArchiveValidationError):

        ArchiveGuard.validate_identity(
            old,
            current,
            "Chat"
        )


def test_message_id_conflict():

    old = {"5001": "message-a"}

    current = {"5001": "message-b"}

    with pytest.raises(ArchiveValidationError):

        ArchiveGuard.validate_identity(
            old,
            current,
            "Media"
        )


def test_identity_moved_to_new_row_id():

    old = {"105": "identity-a"}

    current = {"999": "identity-a"}

    with pytest.raises(ArchiveValidationError):

        ArchiveGuard.validate_identity(
            old,
            current,
            "Chat"
        )


def test_no_identity_overlap():

    old = {"105": "identity-a"}

    current = {"500": "identity-b"}

    with pytest.raises(ArchiveValidationError):

        ArchiveGuard.validate_identity(
            old,
            current,
            "Chat",
            require_overlap=True
        )


def test_newer_backup_allowed():

    ArchiveGuard.validate_freshness(
        old_timestamp=1000,
        old_hash="hash-a",
        new_timestamp=2000,
        new_hash="hash-b"
    )


def test_same_backup_allowed():

    ArchiveGuard.validate_freshness(
        old_timestamp=1000,
        old_hash="hash-a",
        new_timestamp=1000,
        new_hash="hash-a"
    )


def test_older_backup_rejected():

    with pytest.raises(ArchiveValidationError):

        ArchiveGuard.validate_freshness(
            old_timestamp=2000,
            old_hash="hash-a",
            new_timestamp=1000,
            new_hash="hash-b"
        )


def test_same_timestamp_different_backup_rejected():

    with pytest.raises(ArchiveValidationError):

        ArchiveGuard.validate_freshness(
            old_timestamp=1000,
            old_hash="hash-a",
            new_timestamp=1000,
            new_hash="hash-b"
        )


def test_state_persistence(tmp_path):

    guard = ArchiveGuard(tmp_path)

    guard.state = {
        "version": 1,
        "device": "test-device",
        "last_timestamp": 1000,
        "last_hash": "test-hash",
        "chats": {"1": "identity-a"},
        "media": {}
    }

    guard.save_state()

    loaded_state = ArchiveGuard(tmp_path).load_state()

    assert loaded_state == guard.state