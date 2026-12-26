import shlex
import pytest

from unittest.mock import Mock

from core.whatsapp_variant import WhatsAppVariant
from core.adb_manager import ADBManager
from core.backup_manager import BackupManager
from core.backup_errors import ADBError
from core.key_store import KeyStore
from core.media_exporter import MediaExporter
from core.settings_manager import SettingsManager


def test_variant_packages():

    assert WhatsAppVariant.WHATSAPP.package == "com.whatsapp"

    assert WhatsAppVariant.BUSINESS.package == "com.whatsapp.w4b"

    assert WhatsAppVariant.BETA.package == "com.whatsapp"


def test_variant_key_filenames():

    filenames = {
        variant.key_filename
        for variant in WhatsAppVariant
    }

    assert len(filenames) == 3


def test_variant_archive_folders():

    folders = {
        variant.archive_folder
        for variant in WhatsAppVariant
    }

    assert len(folders) == 3


def test_business_package_detection(monkeypatch):

    adb = ADBManager()

    monkeypatch.setattr(
        adb,
        "run_command",
        lambda *args: "package:com.whatsapp.w4b"
    )

    adb.require_package(
        "test_device",
        WhatsAppVariant.BUSINESS
    )


def test_missing_business_package(monkeypatch):

    adb = ADBManager()

    monkeypatch.setattr(
        adb,
        "run_command",
        lambda *args: ""
    )

    with pytest.raises(ADBError):

        adb.require_package(
            "test_device",
            WhatsAppVariant.BUSINESS
        )


@pytest.mark.parametrize(
    "variant",
    list(WhatsAppVariant)
)
def test_variant_database_discovery(variant):

    adb = Mock()

    adb.directory_exists.return_value = True

    adb.run_command.side_effect = [
        "msgstore.db.crypt15",
        "100:200"
    ]

    manager = BackupManager(
        adb,
        "test_device",
        variant=variant
    )

    backup = manager.get_latest_backup()

    expected_path = (
        variant.database_roots[0]
        + "/msgstore.db.crypt15"
    )

    assert backup["remote_path"] == expected_path
    assert backup["size"] == 200


def test_business_database_path_quoting():

    adb = Mock()

    adb.directory_exists.return_value = True

    adb.run_command.side_effect = [
        "msgstore.db.crypt15",
        "100:200"
    ]

    manager = BackupManager(
        adb,
        "test_device",
        variant=WhatsAppVariant.BUSINESS
    )

    manager.get_latest_backup()

    expected_path = (
        WhatsAppVariant.BUSINESS.database_roots[0]
    )

    assert adb.run_command.call_args_list[0].args[-1] == (
        "ls -1 " + shlex.quote(expected_path)
    )


def test_business_media_resolution():

    adb = Mock()

    root = WhatsAppVariant.BUSINESS.media_roots[0]

    relative = (
        "WhatsApp Business Images/test.jpg"
    )

    remote_path = f"{root}/{relative}"

    adb.directory_exists.side_effect = (
        lambda device, path: path == root
    )

    adb.run_command.return_value = remote_path

    exporter = MediaExporter(
        None,
        adb,
        "test_device",
        variant=WhatsAppVariant.BUSINESS
    )

    exporter.scan_phone_media()

    assert remote_path in exporter.remote_files

    assert exporter.resolve_media_path(
        f"Media/{relative}"
    ) == (remote_path, "found")


def test_variant_key_isolation(
    tmp_path,
    monkeypatch
):

    monkeypatch.setenv(
        "LOCALAPPDATA",
        str(tmp_path)
    )

    monkeypatch.setattr(
        KeyStore,
        "_protect",
        staticmethod(lambda data: data[::-1])
    )

    monkeypatch.setattr(
        KeyStore,
        "_unprotect",
        staticmethod(lambda data: data[::-1])
    )

    monkeypatch.setattr(
        KeyStore,
        "_read_legacy",
        lambda self: None
    )

    monkeypatch.setattr(
        KeyStore,
        "_remove_legacy",
        lambda self: None
    )

    keys = {
        WhatsAppVariant.WHATSAPP: "a" * 64,
        WhatsAppVariant.BUSINESS: "b" * 64,
        WhatsAppVariant.BETA: "c" * 64
    }

    for variant, key in keys.items():

        store = KeyStore(variant=variant)

        store.save_key(key)

    for variant, key in keys.items():

        store = KeyStore(variant=variant)

        assert store.load_key() == key

    KeyStore(
        variant=WhatsAppVariant.BUSINESS
    ).forget_key()

    assert KeyStore(
        variant=WhatsAppVariant.BUSINESS
    ).load_key() is None

    assert KeyStore(
        variant=WhatsAppVariant.WHATSAPP
    ).load_key() == "a" * 64

    assert KeyStore(
        variant=WhatsAppVariant.BETA
    ).load_key() == "c" * 64


@pytest.mark.parametrize(
    "variant",
    list(WhatsAppVariant)
)
def test_variant_backup_directories(
    tmp_path,
    variant
):

    manager = SettingsManager()

    root = manager.get_backup_root(
        tmp_path,
        variant
    )

    assert root == (
        tmp_path / variant.archive_folder
    )


def test_variant_settings_isolation(
    tmp_path,
    monkeypatch
):

    manager = SettingsManager()

    monkeypatch.setattr(
        manager,
        "SETTINGS_FILE",
        tmp_path / "settings.json"
    )

    for variant in WhatsAppVariant:

        root = manager.get_backup_root(
            tmp_path,
            variant
        )

        manager.save_settings(
            tmp_path,
            root / "Exported_Chats",
            variant
        )

    settings = manager.load_settings()

    assert len(settings["variant_archives"]) == 3

    assert settings["selected_variant"] == "WhatsApp Beta"