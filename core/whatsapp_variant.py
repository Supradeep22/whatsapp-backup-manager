from enum import Enum

class WhatsAppVariant(Enum):

    WHATSAPP = (
        "WhatsApp",
        "com.whatsapp",
        "WhatsApp",
        "backup_key.dpapi",
        "WhatsApp_Backups"
    )

    BUSINESS = (
        "WhatsApp Business",
        "com.whatsapp.w4b",
        "WhatsApp Business",
        "business_backup_key.dpapi",
        "WhatsApp_Business_Backups"
    )

    BETA = (
        "WhatsApp Beta",
        "com.whatsapp",
        "WhatsApp",
        "beta_backup_key.dpapi",
        "WhatsApp_Beta_Backups"
    )

    def __init__(self, label, package, folder, key_filename, archive_folder):
        self.label = label
        self.package = package
        self.folder = folder
        self.key_filename = key_filename
        self.archive_folder = archive_folder


    @property
    def remote_roots(self):

        modern = (f"/sdcard/Android/media/"
                  f"{self.package}/{self.folder}")

        legacy = f"/sdcard/{self.folder}"

        if self is WhatsAppVariant.BUSINESS:
            return (modern, "/sdcard/Android/media/com.whatsapp.w4b/WhatsApp", legacy)

        return modern, legacy


    @property
    def database_roots(self):

        return tuple(f"{root}/Databases" for root in self.remote_roots)


    @property
    def media_roots(self):

        return tuple(f"{root}/Media" for root in self.remote_roots)


    @classmethod
    def from_label(cls, label):

        for variant in cls:

            if variant.label == label:
                return variant


        raise ValueError(f"Unknown WhatsApp application: {label}")

    