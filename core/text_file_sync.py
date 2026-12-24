import os
import shutil

from pathlib import Path
from tempfile import (
    SpooledTemporaryFile,
    NamedTemporaryFile
)


class TextFileSync:

    BUFFER_SIZE = 4 * 1024 * 1024

    CHUNK_SIZE = 1024 * 1024

    @classmethod
    def contents_match(cls, buffer, file_path):

        if not file_path.is_file():

            return False

        buffer.seek(0, os.SEEK_END)

        generated_size = buffer.tell()

        if file_path.stat().st_size != generated_size:

            return False

        buffer.seek(0)

        with file_path.open("rb") as existing:

            while chunk := buffer.read(cls.CHUNK_SIZE):

                if existing.read(len(chunk)) != chunk:

                    return False

            return existing.read(1) == b""

    @classmethod
    def write_if_changed(
        cls, 
        file_path, text_chunks, 
        transaction=None
    ):

        file_path = Path(file_path)

        if transaction is None:

            file_path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

        workspace = (
            transaction.work_dir
            if transaction
            else file_path.parent
        )

        already_exists = file_path.is_file()

        with SpooledTemporaryFile(
            max_size=cls.BUFFER_SIZE,
            mode="w+b",
            dir=workspace
        ) as buffer:

            for text in text_chunks:

                # Preserve our existing platform newline format.
                content = text.replace(
                    "\n",
                    os.linesep
                ).encode("utf-8")

                buffer.write(content)

            if (
                already_exists
                and cls.contents_match(buffer, file_path)
            ):

                return "unchanged"

            buffer.seek(0)

            temp_path = None

            try:

                with NamedTemporaryFile(
                    mode="wb",
                    dir=workspace,
                    prefix=".chat_",
                    suffix=".part",
                    delete=False
                ) as temp_file:

                    temp_path = Path(temp_file.name)

                    shutil.copyfileobj(
                        buffer,
                        temp_file,
                        length=cls.CHUNK_SIZE
                    )

                if transaction:
                    transaction.stage_replace(
                        temp_path,
                        file_path
                    )

                else:
                    temp_path.replace(file_path)

            finally:

                if temp_path is not None:

                    temp_path.unlink(missing_ok=True)

        return (
            "updated"
            if already_exists
            else "created"
        )