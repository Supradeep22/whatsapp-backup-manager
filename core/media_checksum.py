import re
import shlex
import hashlib

from pathlib import Path


class MediaIntegrityError(RuntimeError):
    pass


class MediaChecksum:

    BATCH_SIZE = 64
    MAX_ARGUMENT_LENGTH = 8000

    HASH_PATTERN = re.compile(r"[0-9a-fA-F]{64}")

    def __init__(self, adb_manager, device_id):

        self.adb = adb_manager
        self.device_id = device_id

    @staticmethod
    def hash_local_file(file_path):

        checksum = hashlib.sha256()

        with Path(file_path).open("rb") as file:

            while chunk := file.read(1024 * 1024):

                checksum.update(chunk)

        return checksum.hexdigest()

    def check_remote_support(self):

        try:

            self.adb.run_command(
                "-s", self.device_id,
                "shell", "command -v sha256sum"
            )

        except RuntimeError:

            raise RuntimeError(
                "SHA-256 utility is unavailable "
                "on the connected Android device."
            ) from None

    def create_batches(self, paths):

        batch = []
        length = 0

        for path in paths:

            argument_length = (
                len(shlex.quote(path)) + 1
            )

            if batch and (
                len(batch) >= self.BATCH_SIZE
                or length + argument_length
                    > self.MAX_ARGUMENT_LENGTH
            ):

                yield batch

                batch = []
                length = 0

            batch.append(path)

            length += argument_length

        if batch:

            yield batch

    @staticmethod
    def build_command(paths):

        arguments = " ".join(
            shlex.quote(path)
            for path in paths
        )

        return (
            f"for f in {arguments}; do "
            'if h=$(sha256sum 2>/dev/null < "$f"); then '
            'printf "%s\\n" "${h%% *}"; '
            'else printf "%s\\n" ERROR; '
            "fi; done"
        )

    def hash_remote_batch(self, paths):

        command = self.build_command(paths)

        output = self.adb.run_command(
            "-s", self.device_id,
            "shell", command,
            timeout=600
        )

        lines = output.splitlines()

        if len(lines) != len(paths):

            raise RuntimeError(
                "Unexpected remote checksum output."
            )

        results = {}

        for path, line in zip(paths, lines):

            line = line.strip()

            if line == "ERROR":

                results[path] = None

            elif self.HASH_PATTERN.fullmatch(line):

                results[path] = line.lower()

            else:

                raise RuntimeError(
                    "Invalid remote checksum received."
                )

        return results

    def hash_remote_files(
        self,
        paths,
        progress_callback=None
    ):

        # Do not hash the same remote path twice.
        paths = list(dict.fromkeys(paths))

        if not paths:
            return {}

        self.check_remote_support()

        results = {}

        total = len(paths)
        processed = 0

        print(
            f"\nCalculating checksums for "
            f"{total:,} unique media files..."
        )

        for batch in self.create_batches(paths):

            batch_results = self.hash_remote_batch(
                batch
            )

            results.update(batch_results)

            processed += len(batch)

            print(
                f"Checksums: [{processed}/{total}] "
                f"{processed / total * 100:.2f}%"
            )

            if progress_callback:

                progress_callback(processed, total)

        return results