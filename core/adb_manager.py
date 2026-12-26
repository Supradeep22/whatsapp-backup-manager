import subprocess
import os
import shlex
import time
import sys
from pathlib import Path
from core.backup_errors import ADBError


class ADBManager:

    def __init__(self, cancel_check=None):

        self.cancel_check = cancel_check or (lambda: None)

    def run_command(self, *args, timeout=30):

        self.cancel_check()

        safe_environment = {
            name: value
            for name, value in os.environ.items()
            if name.upper() != "WHATSAPP_BACKUP_KEY"
        }

        try:

            process = subprocess.Popen(
                [self.get_adb_path(), *args],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=safe_environment,
                creationflags=getattr(
                    subprocess,
                    "CREATE_NO_WINDOW",
                    0
                )
            )

        except FileNotFoundError:
            raise ADBError(
                "adb_missing",
                "ADB was not found. Install Android platform tools "
                "and add them to PATH."
            ) from None

        deadline = time.monotonic() + timeout

        try:

            while True:

                self.cancel_check()

                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    raise ADBError(
                        "adb_timeout",
                        "An ADB command timed out. "
                        "Check your USB connection."
                    )

                try:

                    stdout, stderr = process.communicate(
                        timeout=min(0.25, remaining)
                    )

                    break

                except subprocess.TimeoutExpired:
                    continue

            self.cancel_check()

            if process.returncode != 0:

                error_text = (stdout + "\n" + stderr).lower()

                if "unauthorized" in error_text:

                    raise ADBError(
                        "device_unauthorized",
                        "Unlock your phone and authorize USB debugging."
                    )

                if (
                    "device offline" in error_text
                    or "device not found" in error_text
                    or "no devices" in error_text
                    or "disconnected" in error_text
                ):

                    raise ADBError(
                        "device_disconnected",
                        "The phone is disconnected or offline."
                    )

                if "permission denied" in error_text:

                    raise ADBError(
                        "adb_permission",
                        "ADB does not have permission to access the file."
                    )

                raise ADBError(
                    "adb_command_failed",
                    "An ADB command failed."
                )

            return stdout.strip()

        finally:

            if process.poll() is None:
                process.kill()
                process.communicate()


    def get_connected_devices(self):
        output = self.run_command("devices")
        devices = []

        for line in output.splitlines()[1:]:
            parts = line.split()

            if len(parts) == 2 and parts[1] == "device":
                devices.append(parts[0])

        return devices

    def require_package(self, device_id, varient):

        output = self.run_command(
            "-s", device_id,
            "shell",  "pm", "list", "packages",
            varient.package
        )

        if f"package:{varient.package}" not in output.splitlines():

            raise ADBError(
                "app_missing",
                f"{varient.label} is not installed "
                "on the connected phone."
            )

    def directory_exists(self, device_id, remote_path):

        command = (
            f"if test -d {shlex.quote(remote_path)};"
            "then echo present; fi"
        )

        output = self.run_command(
            "-s", device_id,
            "shell", command
        )

        return output == "present"
    
    def get_device_model(self, device_id):
        return self.run_command(
            "-s", device_id,
            "shell", "getprop",
            "ro.product.model"
        )

    def get_android_version(self, device_id):
        return self.run_command(
            "-s", device_id,
            "shell", "getprop",
            "ro.build.version.release"
        )

    def pull_file(self, device_id, remote_path, local_path):
        return self.run_command(
            "-s", device_id,
            "pull", remote_path, str(local_path),
            timeout=1800
        )


    def require_single_device(self):

        output = self.run_command("devices")

        devices = []

        for line in output.splitlines()[1:]:

            fields = line.split()

            if len(fields) >= 2:

                devices.append(
                    (fields[0], fields[1])
                )

        if not devices:

            raise ADBError(
                "device_missing",
                "No Android device is connected."
            )

        if len(devices) > 1:

            raise ADBError(
                "multiple_devices",
                "Multiple Android devices detected. "
                "Connect only the WhatsApp backup device."
            )

        device_id, status = devices[0]

        if status == "unauthorized":

            raise ADBError(
                "device_unauthorized",
                "Unlock your phone and authorize USB debugging."
            )

        if status != "device":

            raise ADBError(
                "device_offline",
                "The connected Android device is not ready."
            )

        return device_id

    def get_remote_file_size(
        self,
        device_id,
        remote_path
    ):

        command = (
            f"stat -c %s {shlex.quote(str(remote_path))}"
        )

        output = self.run_command(
            "-s",
            device_id,
            "shell",
            command
        )

        try:

            size = int(output.strip())

            if size < 0:
                raise ValueError

            return size

        except ValueError:

            raise ADBError(
                "invalid_file_size",
                "Unable to determine the remote file size."
            ) from None

    def get_adb_path(self):

        if getattr(sys, "frozen", False):

            adb_path = (
                Path(sys._MEIPASS)
                / "platform-tools"
                / "adb.exe"
            )

            if not adb_path.is_file():

                raise ADBError(
                    "adb_missing",
                    "Bundled ADB executable was not found."
                )

            return str(adb_path)

        return "adb"