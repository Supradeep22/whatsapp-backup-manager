
# WhatsApp Backup Manager

A Python-based desktop application that automates the local backup
of WhatsApp conversations and media files from Android devices
to Windows computers.

The application supports WhatsApp, WhatsApp Business, and
WhatsApp Beta through a unified backup pipeline with
variant-specific database discovery, media synchronization,
secure encryption key storage, and independent backup archives.

Encrypted WhatsApp backup databases are retrieved through
Android Debug Bridge (ADB), decrypted using a user-provided
encryption key, and exported into an organized local directory.

## Features

- Android device connectivity through USB and ADB
- WhatsApp CRYPT15 backup retrieval and decryption
- Automatic individual and group chat export
- Media file backup and organization
- Incremental backup synchronization
- Duplicate file prevention
- SHA-256 checksum-based media synchronization
- Transaction-based archive updates
- Archive identity verification
- Secure encryption key storage using Windows DPAPI
- Interactive desktop GUI
- Backup progress tracking and cancellation
- Automatic transaction recovery
- Disk space verification
- Privacy-conscious application logging
- Automated testing using pytest
- Support for WhatsApp, WhatsApp Business, and WhatsApp Beta
- Application selection through an interactive GUI
- Variant-specific Android package detection
- Dynamic database and media directory discovery
- Independent encryption key storage for each WhatsApp variant
- Separate permanent backup archives for each variant
- Automatic reuse of previously saved encryption keys
- Persistent application selection and archive preferences
- Backward compatibility with existing WhatsApp backups


## Supported WhatsApp Variants

| Application | Android Package | Local Backup Directory |
|---|---|---|
| WhatsApp | `com.whatsapp` | `WhatsApp_Backups` |
| WhatsApp Business | `com.whatsapp.w4b` | `WhatsApp_Business_Backups` |
| WhatsApp Beta | `com.whatsapp` | `WhatsApp_Beta_Backups` |

Each variant maintains independent encryption key storage,
backup archives, and archive preferences.

WhatsApp Beta is a testing release of regular WhatsApp and
shares its Android package and storage locations. Users must
manually select the appropriate release channel in the application.


## Technologies Used

- Python
- CustomTkinter
- SQLite
- Android Debug Bridge (ADB)
- PyCryptodomeX
- Windows Data Protection API (DPAPI)
- Pytest

## System Requirements

- Windows 11
- Android smartphone
- Python 3.14 (development environment)
- USB data cable
- Android SDK Platform Tools (ADB)
- USB debugging enabled on the Android device
- A compatible local WhatsApp CRYPT15 backup
- The corresponding 64-character hexadecimal encryption key

## Installation

### 1. Download the project

Open the GitHub repository, click the green Code button, and select Download ZIP.

Extract the downloaded ZIP file and open the extracted project directory.

Alternatively, clone the repository using Git.

### 2. Install Python

Download Python from:

https://www.python.org/downloads/

Install the appropriate Windows version of Python.

Verify the installation:

```powershell
python --version
```

### 3. Create a virtual environment

Open PowerShell inside the extracted project directory.

```powershell
python -m venv venv
```

Activate the environment:

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install project dependencies

```powershell
python -m pip install -r requirements.txt
```

### 5. Install Android Platform Tools

Download SDK Platform Tools for Windows from:

https://developer.android.com/tools/releases/platform-tools

Extract the downloaded folder to a permanent location, such as:

```text
C:\platform-tools
```

Add the extracted platform-tools directory to your Windows PATH environment variable.

Restart PowerShell and verify the installation:

```powershell
adb version
```

### 6. Configure the Android device

1. Open Android Settings.
2. Enable Developer Options by tapping the Build Number seven times.
3. Open Developer Options.
4. Enable USB Debugging.
5. Connect the phone to the computer using a USB data cable.
6. Authorize USB debugging when prompted.

Verify the device connection:

```powershell
adb devices
```

The connected device should appear with the status "device".

Some Android devices may require additional manufacturer USB drivers.

### 7. Prepare the WhatsApp backup

Ensure WhatsApp has generated a compatible local CRYPT15 backup.

Use the correct 64-character hexadecimal encryption key associated with your own backup.

The application does not bypass encryption or recover unknown keys.

### 8. Run the application

```powershell
python gui_main.py
```

## How to Use

1. Connect your Android phone to the computer using a USB data cable.
2. Enable and authorize USB debugging.
3. Launch the application using `python gui_main.py`.
4. Select the desired WhatsApp application from the dropdown:
   - WhatsApp
   - WhatsApp Business
   - WhatsApp Beta
5. Select the parent directory where backups should be stored.
6. Enter the corresponding 64-character hexadecimal encryption
   key if required.
7. Click **Start Backup**.
8. Wait for the backup process to complete.
9. Review the final chat and media synchronization summary.

If a valid encryption key is already stored for the selected
application, it will be reused automatically.

Subsequent backups update the existing variant-specific archive
rather than creating duplicate backup folders.

## Backup Directory Structure

The application maintains independent backup directories for
each WhatsApp variant.

```text
Selected_Parent_Directory/
├── WhatsApp_Backups/
│   ├── Database/
│   └── Exported_Chats/
│
├── WhatsApp_Business_Backups/
│   ├── Database/
│   └── Exported_Chats/
│
└── WhatsApp_Beta_Backups/
    ├── Database/
    └── Exported_Chats/
```

Each directory maintains its own database files, exported chats,
media files, and archive synchronization records.

Backup directories are created when required.

## Security and Privacy

- Backup processing takes place locally.
- Encryption keys are protected using Windows DPAPI.
- Private messages, encryption keys and personal media should never be uploaded to GitHub.
- Exported conversations and decrypted databases remain readable on the local drive.
- Users should protect their backup storage with appropriate access controls.
- Encryption keys are stored independently for each WhatsApp variant.
- Windows Data Protection API (DPAPI) protects locally stored
  encryption keys.
- Encryption keys are saved only after successful database
  decryption and verification.
- Switching between WhatsApp variants does not overwrite
  another variant's stored encryption key or backup archive.
- Existing regular WhatsApp credentials remain compatible
  with the upgraded application.
- Exported chats and decrypted databases remain readable locally
  and should be stored in a protected location.

## Limitations

- Currently supports Windows and compatible Android devices.
- iOS devices are not supported.
- Only compatible CRYPT15 databases are supported.
- The correct encryption key is required.
- Deleted or unavailable media files cannot be recovered.
- Compatibility may vary depending on the WhatsApp version and Android device.
- Tested on Google Pixel 6a; other Android models have not been extensively tested.
- WhatsApp Beta shares the same Android package and storage
  locations as regular WhatsApp.
- Automatic detection of stable and beta release channels
  is not currently supported.
- Multiple accounts within a single WhatsApp installation,
  cloned applications, and separate Android profiles are
  not explicitly supported.
- WhatsApp Business and Beta require a compatible local
  CRYPT15 backup and the corresponding encryption key.
- WhatsApp Business and actual Beta releases have not yet
  undergone complete physical-device testing.


## Running Tests

```powershell
python -m pytest tests/ -v
```

## Testing Status

| Component | Status |
|---|---|
| Regular WhatsApp Backup | Tested |
| WhatsApp Business Backend | Automated Tests Passed |
| WhatsApp Beta Backend | Automated Tests Passed |
| Variant-Specific Key Isolation | Tested |
| Independent Backup Directories | Tested |
| Dynamic Database Discovery | Tested |
| Dynamic Media Discovery | Tested |
| Incremental Backup Synchronization | Tested |
| WhatsApp Business Physical Device Backup | Pending |
| WhatsApp Beta Physical Device Backup | Pending |

Regular WhatsApp functionality has been tested on a Google Pixel 6a.
Further physical-device testing is planned for WhatsApp Business
and WhatsApp Beta.

## Future Improvements

- Standalone Windows executable and installer
- Support for additional Android devices
- Improved backup management
- Additional export formats
- Further performance improvements

## Disclaimer

This is an independent project intended for personal backup and archival purposes.

It is not affiliated with, endorsed by, or sponsored by WhatsApp or Meta.

Only use this application to access backups that you own or are authorized to access.

## Author

Supradeep Thavuta
