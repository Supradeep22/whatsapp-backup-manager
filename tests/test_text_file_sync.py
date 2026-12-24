import os

import pytest

from core.text_file_sync import TextFileSync


def test_new_text_file(tmp_path):

    file_path = tmp_path / "chat.txt"

    status = TextFileSync.write_if_changed(
        file_path,
        ["Hello\n", "World\n"]
    )

    assert status == "created"

    assert file_path.read_text(
        encoding="utf-8"
    ) == "Hello\nWorld\n"


def test_unchanged_text_file(tmp_path):

    file_path = tmp_path / "chat.txt"

    TextFileSync.write_if_changed(
        file_path,
        ["Hello"]
    )

    original_time = file_path.stat().st_mtime_ns

    status = TextFileSync.write_if_changed(
        file_path,
        ["Hello"]
    )

    assert status == "unchanged"

    assert (
        file_path.stat().st_mtime_ns
        == original_time
    )


def test_changed_text_file(tmp_path):

    file_path = tmp_path / "chat.txt"

    TextFileSync.write_if_changed(
        file_path,
        ["Original"]
    )

    status = TextFileSync.write_if_changed(
        file_path,
        ["Modified"]
    )

    assert status == "updated"

    assert file_path.read_text(
        encoding="utf-8"
    ) == "Modified"


def test_failed_generator_preserves_file(tmp_path):

    file_path = tmp_path / "chat.txt"

    TextFileSync.write_if_changed(
        file_path,
        ["Original content"]
    )

    def failing_generator():

        yield "Incomplete new content"

        raise RuntimeError("Message extraction failed")

    with pytest.raises(RuntimeError):

        TextFileSync.write_if_changed(
            file_path,
            failing_generator()
        )

    assert file_path.read_text(
        encoding="utf-8"
    ) == "Original content"


def test_unicode_and_multiline(tmp_path):

    file_path = tmp_path / "chat.txt"

    content = "Hello 😊\nతెలుగు\nहिन्दी\n"

    TextFileSync.write_if_changed(
        file_path,
        [content]
    )

    expected = content.replace(
        "\n",
        os.linesep
    ).encode("utf-8")

    assert file_path.read_bytes() == expected