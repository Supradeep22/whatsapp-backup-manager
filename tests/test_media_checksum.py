import hashlib
import shlex

import pytest

from pathlib import Path

from core.media_checksum import (
    MediaChecksum,
    MediaIntegrityError
)

from core.media_exporter import MediaExporter


class FakeADB:

    def __init__(self, responses=None, content=b""):

        self.responses = list(responses or [])

        self.content = content

        self.pulls = 0
        self.commands = []

    def run_command(self, *args, timeout=30):

        self.commands.append(args)

        if args[-1] == "command -v sha256sum":

            return "/system/bin/sha256sum"

        return self.responses.pop(0)

    def pull_file(self, device_id, remote_path, local_path):

        self.pulls += 1

        Path(local_path).write_bytes(self.content)


def test_local_file_checksum(tmp_path):

    content = b"Test media content"

    file_path = tmp_path / "media.jpg"

    file_path.write_bytes(content)

    expected = hashlib.sha256(content).hexdigest()

    assert (
        MediaChecksum.hash_local_file(file_path)
        == expected
    )


def test_modified_file_checksum(tmp_path):

    file_path = tmp_path / "media.jpg"

    file_path.write_bytes(b"Original")

    first_hash = MediaChecksum.hash_local_file(file_path)

    file_path.write_bytes(b"Modified")

    second_hash = MediaChecksum.hash_local_file(file_path)

    assert first_hash != second_hash


def test_create_batches():

    checksum = MediaChecksum(FakeADB(), "device-1")

    paths = [
        f"/sdcard/Media/file{i}.jpg"
        for i in range(130)
    ]

    batches = list(checksum.create_batches(paths))

    assert [len(batch) for batch in batches] == [
        64, 64, 2
    ]


def test_shell_path_quoting():

    path = "/sdcard/Media/John's photo.jpg"

    command = MediaChecksum.build_command([path])

    assert shlex.quote(path) in command


def test_remote_checksum_parsing():

    expected = hashlib.sha256(b"test").hexdigest()

    adb = FakeADB(responses=[expected])

    checksum = MediaChecksum(adb, "device-1")

    results = checksum.hash_remote_files([
        "/sdcard/Media/a.jpg"
    ])

    assert results["/sdcard/Media/a.jpg"] == expected


def test_duplicate_paths_hashed_once():

    expected = hashlib.sha256(b"test").hexdigest()

    adb = FakeADB(responses=[expected])

    checksum = MediaChecksum(adb, "device-1")

    results = checksum.hash_remote_files([
        "/sdcard/Media/a.jpg",
        "/sdcard/Media/a.jpg"
    ])

    assert len(results) == 1

    # One support check and one checksum command.
    assert len(adb.commands) == 2


def test_unavailable_remote_checksum():

    adb = FakeADB(responses=["ERROR"])

    checksum = MediaChecksum(adb, "device-1")

    results = checksum.hash_remote_files([
        "/sdcard/Media/missing.jpg"
    ])

    assert results["/sdcard/Media/missing.jpg"] is None


def test_invalid_checksum_response():

    adb = FakeADB(responses=["invalid-checksum"])

    checksum = MediaChecksum(adb, "device-1")

    with pytest.raises(RuntimeError):

        checksum.hash_remote_files([
            "/sdcard/Media/a.jpg"
        ])


def test_unchanged_media_not_transferred(tmp_path):

    content = b"Existing media"

    file_path = tmp_path / "media.jpg"

    file_path.write_bytes(content)

    expected = hashlib.sha256(content).hexdigest()

    adb = FakeADB()

    exporter = MediaExporter(
        None,
        adb,
        "device-1"
    )

    status = exporter.synchronize_media(
        "/sdcard/Media/media.jpg",
        file_path,
        file_path,
        expected
    )

    assert status == "unchanged"

    assert adb.pulls == 0


def test_new_media_downloaded(tmp_path):

    content = b"New media"

    file_path = tmp_path / "media.jpg"

    expected = hashlib.sha256(content).hexdigest()

    adb = FakeADB(content=content)

    exporter = MediaExporter(
        None,
        adb,
        "device-1"
    )

    status = exporter.synchronize_media(
        "/sdcard/Media/media.jpg",
        file_path,
        None,
        expected
    )

    assert status == "created"

    assert adb.pulls == 1

    assert file_path.read_bytes() == content


def test_changed_media_replaced(tmp_path):

    file_path = tmp_path / "media.jpg"

    file_path.write_bytes(b"Old media")

    content = b"Updated media"

    expected = hashlib.sha256(content).hexdigest()

    adb = FakeADB(content=content)

    exporter = MediaExporter(
        None,
        adb,
        "device-1"
    )

    status = exporter.synchronize_media(
        "/sdcard/Media/media.jpg",
        file_path,
        file_path,
        expected
    )

    assert status == "updated"

    assert adb.pulls == 1

    assert file_path.read_bytes() == content


def test_checksum_failure_preserves_original(tmp_path):

    file_path = tmp_path / "media.jpg"

    file_path.write_bytes(b"Original media")

    expected = hashlib.sha256(
        b"Correct new media"
    ).hexdigest()

    adb = FakeADB(content=b"Corrupted download")

    exporter = MediaExporter(
        None,
        adb,
        "device-1"
    )

    with pytest.raises(MediaIntegrityError):

        exporter.synchronize_media(
            "/sdcard/Media/media.jpg",
            file_path,
            file_path,
            expected
        )

    assert file_path.read_bytes() == b"Original media"

    assert not (
        tmp_path / "media.jpg.part"
    ).exists()