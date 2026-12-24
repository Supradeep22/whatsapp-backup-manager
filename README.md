
# WhatsApp Backup Manager

A Python-based desktop application that automates the local backup of WhatsApp conversations and media files from Android devices to Windows computers.

The application retrieves encrypted WhatsApp backup databases through Android Debug Bridge (ADB), decrypts them using a user-provided encryption key, and exports conversations and media into an organized local directory.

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

1. Connect your Android phone to the computer.
2. Launch the application.
3. Select the parent directory where backups should be stored.
4. Enter the WhatsApp encryption key when required.
5. Click Start Backup.
6. Wait for the backup process to finish.

The application automatically creates or locates the WhatsApp_Backups directory.

Subsequent backups update the existing archive rather than creating duplicate backup folders.

## Security and Privacy

- Backup processing takes place locally.
- Encryption keys are protected using Windows DPAPI.
- Private messages, encryption keys and personal media should never be uploaded to GitHub.
- Exported conversations and decrypted databases remain readable on the local drive.
- Users should protect their backup storage with appropriate access controls.

## Limitations

- Currently supports Windows and compatible Android devices.
- iOS devices are not supported.
- Only compatible CRYPT15 databases are supported.
- The correct encryption key is required.
- Deleted or unavailable media files cannot be recovered.
- Compatibility may vary depending on the WhatsApp version and Android device.
- Tested on Google Pixel 6a; other Android models have not been extensively tested.

## Running Tests

```powershell
python -m pytest tests/ -v
```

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
