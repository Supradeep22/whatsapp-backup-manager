import pytest

from core.archive_transaction import (
    ArchiveTransaction,
    ArchiveBusyError,
    TransactionError,
    archive_lock
)


def stage_content(transaction, destination, content):

    source = transaction.new_temp_path()

    source.write_bytes(content)

    transaction.stage_replace(
        source,
        destination
    )


def test_transaction_commit(tmp_path):

    existing = tmp_path / "existing.txt"

    existing.write_bytes(b"Original")

    new_file = tmp_path / "new.txt"

    deleted_file = tmp_path / "deleted.txt"

    deleted_file.write_bytes(b"Delete me")

    with ArchiveTransaction(tmp_path) as transaction:

        stage_content(
            transaction,
            existing,
            b"Updated"
        )

        stage_content(
            transaction,
            new_file,
            b"New file"
        )

        transaction.stage_delete(deleted_file)

        # Originals must remain untouched before commit.
        assert existing.read_bytes() == b"Original"

        assert not new_file.exists()

        assert deleted_file.exists()

        transaction.commit()

    assert existing.read_bytes() == b"Updated"

    assert new_file.read_bytes() == b"New file"

    assert not deleted_file.exists()


def test_staging_failure_preserves_original(tmp_path):

    existing = tmp_path / "existing.txt"

    existing.write_bytes(b"Original")

    with pytest.raises(RuntimeError):

        with ArchiveTransaction(tmp_path) as transaction:

            stage_content(
                transaction,
                existing,
                b"Updated"
            )

            raise RuntimeError("Simulated failure")

    assert existing.read_bytes() == b"Original"

    assert not (
        tmp_path / ArchiveTransaction.DIRECTORY_NAME
    ).exists()


def test_commit_failure_rolls_back(
    tmp_path,
    monkeypatch
):

    first = tmp_path / "first.txt"

    second = tmp_path / "second.txt"

    first.write_bytes(b"Original first")

    second.write_bytes(b"Original second")

    with pytest.raises(RuntimeError):

        with ArchiveTransaction(tmp_path) as transaction:

            stage_content(
                transaction,
                first,
                b"Updated first"
            )

            stage_content(
                transaction,
                second,
                b"Updated second"
            )

            original_apply = transaction.apply_operation

            def failing_apply(operation):

                if operation["index"] == 1:

                    raise RuntimeError(
                        "Simulated commit interruption"
                    )

                original_apply(operation)

            monkeypatch.setattr(
                transaction,
                "apply_operation",
                failing_apply
            )

            transaction.commit()

    assert first.read_bytes() == b"Original first"

    assert second.read_bytes() == b"Original second"


def test_recovery_interrupted_commit(tmp_path):

    existing = tmp_path / "existing.txt"

    existing.write_bytes(b"Original")

    transaction = ArchiveTransaction(tmp_path)

    transaction.begin()

    stage_content(
        transaction,
        existing,
        b"Updated"
    )

    transaction.prepare_commit()

    transaction.apply_operation(
        transaction.operations[0]
    )

    assert existing.read_bytes() == b"Updated"

    # Simulate restarting after an interrupted commit.
    recovered = ArchiveTransaction.recover(tmp_path)

    assert recovered is True

    assert existing.read_bytes() == b"Original"


def test_recovery_after_original_moved(tmp_path):

    existing = tmp_path / "existing.txt"

    existing.write_bytes(b"Original")

    transaction = ArchiveTransaction(tmp_path)

    transaction.begin()

    stage_content(
        transaction,
        existing,
        b"Updated"
    )

    transaction.prepare_commit()

    # Simulate interruption between moving
    # the original and publishing the replacement.
    existing.replace(
        transaction.old_dir / "0"
    )

    assert not existing.exists()

    ArchiveTransaction.recover(tmp_path)

    assert existing.read_bytes() == b"Original"


def test_recovery_removes_new_file(tmp_path):

    new_file = tmp_path / "new.txt"

    transaction = ArchiveTransaction(tmp_path)

    transaction.begin()

    stage_content(
        transaction,
        new_file,
        b"New content"
    )

    transaction.prepare_commit()

    transaction.apply_operation(
        transaction.operations[0]
    )

    assert new_file.exists()

    ArchiveTransaction.recover(tmp_path)

    assert not new_file.exists()


def test_duplicate_transaction_target(tmp_path):

    destination = tmp_path / "chat.txt"

    with ArchiveTransaction(tmp_path) as transaction:

        stage_content(
            transaction,
            destination,
            b"First"
        )

        with pytest.raises(TransactionError):

            stage_content(
                transaction,
                destination,
                b"Second"
            )


def test_destination_outside_archive(tmp_path):

    root = tmp_path / "archive"

    outside = tmp_path / "outside.txt"

    with ArchiveTransaction(root) as transaction:

        source = transaction.new_temp_path()

        source.write_bytes(b"Test")

        with pytest.raises(TransactionError):

            transaction.stage_replace(
                source,
                outside
            )


def test_exclusive_archive_lock(tmp_path):

    with archive_lock(tmp_path):

        with pytest.raises(ArchiveBusyError):

            with archive_lock(tmp_path):

                pass


def test_corrupted_journal_preserved(tmp_path):

    transaction = ArchiveTransaction(tmp_path)

    transaction.begin()

    transaction.journal_path.write_text(
        "Invalid JSON",
        encoding="utf-8"
    )

    with pytest.raises(TransactionError):

        ArchiveTransaction.recover(tmp_path)

    assert transaction.directory.exists()