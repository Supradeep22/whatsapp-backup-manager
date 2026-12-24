import threading
import shutil

import pytest

from core.key_store import KeyStore

from core.backup_errors import (
    BackupCancelled,
    InsufficientSpaceError,
    check_cancelled,
    ensure_free_space,
    get_error_message
)

from core.adb_manager import ADBManager


TEST_KEY = "a" * 64


@pytest.fixture
def key_store(tmp_path, monkeypatch):

    store = KeyStore(
        path=tmp_path / "test_key.dpapi"
    )

    # Mock encryption for isolated unit tests.
    monkeypatch.setattr(
        store,
        "_protect",
        lambda data: b"protected:" + data[::-1]
    )

    monkeypatch.setattr(
        store,
        "_unprotect",
        lambda data: data.removeprefix(
            b"protected:"
        )[::-1]
    )

    monkeypatch.setattr(
        store,
        "_read_legacy",
        lambda: None
    )

    monkeypatch.setattr(
        store,
        "_remove_legacy",
        lambda: None
    )

    return store


def test_secure_key_round_trip(key_store):

    key_store.save_key(TEST_KEY)

    assert key_store.path.exists()
    assert key_store.load_key() == TEST_KEY


def test_legacy_key_loading(
    key_store,
    monkeypatch
):

    monkeypatch.setattr(
        key_store,
        "_read_legacy",
        lambda: TEST_KEY
    )

    assert key_store.load_key() == TEST_KEY


def test_legacy_key_removed_after_save(
    key_store,
    monkeypatch
):

    removed = []

    def remove_legacy():

        assert key_store.path.exists()
        removed.append(True)

    monkeypatch.setattr(
        key_store,
        "_remove_legacy",
        remove_legacy
    )

    key_store.save_key(TEST_KEY)

    assert removed == [True]


def test_failed_key_save_preserves_legacy(
    key_store,
    monkeypatch
):

    removed = []

    def protection_failure(data):
        raise OSError("Protection failed")

    monkeypatch.setattr(
        key_store,
        "_protect",
        protection_failure
    )

    monkeypatch.setattr(
        key_store,
        "_remove_legacy",
        lambda: removed.append(True)
    )

    with pytest.raises(OSError):
        key_store.save_key(TEST_KEY)

    assert removed == []


def test_corrupted_key_file(
    key_store,
    monkeypatch
):

    key_store.path.write_bytes(
        b"invalid protected data"
    )

    monkeypatch.setattr(
        key_store,
        "_read_legacy",
        lambda: TEST_KEY
    )

    assert key_store.load_key() is None


def test_cancellation_not_requested():

    event = threading.Event()

    check_cancelled(event)


def test_cancellation_requested():

    event = threading.Event()
    event.set()

    with pytest.raises(BackupCancelled):
        check_cancelled(event)


def test_sufficient_disk_space(
    tmp_path,
    monkeypatch
):

    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda path: shutil._ntuple_diskusage(
            1000,
            100,
            900
        )
    )

    ensure_free_space(
        tmp_path,
        required_bytes=500,
        reserve_bytes=100
    )


def test_insufficient_disk_space(
    tmp_path,
    monkeypatch
):

    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda path: shutil._ntuple_diskusage(
            1000,
            900,
            100
        )
    )

    with pytest.raises(InsufficientSpaceError):

        ensure_free_space(
            tmp_path,
            required_bytes=500,
            reserve_bytes=100
        )


def test_sensitive_exception_not_exposed():

    secret = "confidential-key-value"

    error = RuntimeError(secret)

    code, message = get_error_message(error)

    assert code == "unexpected_error"
    assert secret not in message


def test_authorized_device(monkeypatch):

    adb = ADBManager()

    monkeypatch.setattr(
        adb,
        "run_command",
        lambda *args: (
            "List of devices attached\n"
            "test-device\tdevice"
        )
    )

    assert adb.require_single_device() == "test-device"


@pytest.mark.parametrize(
    "output, expected_code",
    [
        (
            "List of devices attached\n",
            "device_missing"
        ),
        (
            "List of devices attached\n"
            "test-device\tunauthorized",
            "device_unauthorized"
        ),
        (
            "List of devices attached\n"
            "test-device\toffline",
            "device_offline"
        ),
        (
            "List of devices attached\n"
            "device1\tdevice\n"
            "device2\tdevice",
            "multiple_devices"
        )
    ]
)
def test_invalid_device_states(
    monkeypatch,
    output,
    expected_code
):

    from core.backup_errors import ADBError

    adb = ADBManager()

    monkeypatch.setattr(
        adb,
        "run_command",
        lambda *args: output
    )

    with pytest.raises(ADBError) as error:

        adb.require_single_device()

    assert error.value.code == expected_code