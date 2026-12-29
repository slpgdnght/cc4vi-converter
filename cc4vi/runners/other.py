"""Any other runner. Never detected: the user points at its folder."""
from cc4vi.runners import base


class Other(base.Adapter):
    id, name = "other", "@runner.other"
    patterns = ("*.exe",)

    def home(self, folder):
        return folder / "native" if (folder / "native/xinput1_4.dll").is_file() else folder


ADAPTER = Other()
