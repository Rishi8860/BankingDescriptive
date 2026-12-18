# 1. keyring_service: import installer-pending key from registry
path = 'rbi_descriptive_coach/services/keyring_service.py'
src = open(path, encoding='utf-8').read()
src += '''

def import_pending_installer_key(store: ApiKeyStore) -> bool:
    """Import a verified API key written by the installer into the OS credential manager.

    The Inno Setup installer verifies the user's Gemini key during setup and stores it
    in HKCU\\Software\\BankingDescriptiveCoach\\PendingApiKey. On first launch the app
    moves it into the OS keyring and deletes the registry value. No-op off Windows.
    """
    if os.name != "nt":
        return False
    try:
        import winreg
    except ImportError:
        return False
    value = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\BankingDescriptiveCoach") as key:
            value, _ = winreg.QueryValueEx(key, "PendingApiKey")
    except (FileNotFoundError, OSError):
        return False
    if not value or not value.strip():
        return False
    store.save(value.strip())
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\BankingDescriptiveCoach", 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, "PendingApiKey")
    except OSError:
        pass
    return True
'''
open(path, 'w', encoding='utf-8').write(src)
print('keyring_service patched')

# 2. main_window: run import before the no-key notice logic
path = 'rbi_descriptive_coach/ui/main_window.py'
src = open(path, encoding='utf-8').read()
old = 'from rbi_descriptive_coach.services.keyring_service import ApiKeyStore'
new = 'from rbi_descriptive_coach.services.keyring_service import ApiKeyStore, import_pending_installer_key'
assert old in src
src = src.replace(old, new, 1)
old = '''        self.statusBar().showMessage("Ready")
        if not self.key_store.exists():
'''
new = '''        self.statusBar().showMessage("Ready")
        if import_pending_installer_key(self.key_store):
            self.statusBar().showMessage("Gemini API key imported from installer", 6000)
        if not self.key_store.exists():
'''
assert old in src
src = src.replace(old, new, 1)
open(path, 'w', encoding='utf-8').write(src)
print('main_window patched')

# 3. main.py: window icon from assets when present
path = 'rbi_descriptive_coach/main.py'
src = open(path, encoding='utf-8').read()
old = '''def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
'''
new = '''def _app_icon() -> "QIcon | None":
    """Load the application icon if a logo asset has been bundled."""
    from PySide6.QtGui import QIcon
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "rbi_descriptive_coach"
    for candidate in (base / "assets" / "icon.png", base / "assets" / "icon.ico",
                      Path(__file__).resolve().parent / "assets" / "icon.png"):
        if candidate.exists():
            return QIcon(str(candidate))
    return None


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = _app_icon()
    if icon is not None:
        app.setWindowIcon(icon)
'''
assert old in src
src = src.replace(old, new, 1)
open(path, 'w', encoding='utf-8').write(src)
print('main.py icon wired')

# 4. spec: conditional exe icon
path = 'banking_descriptive_coach.spec'
src = open(path, encoding='utf-8').read()
if 'icon.ico' not in src:
    # ensure spec knows about os (pyinstaller specs exec with __file__ available; import os inline)
    import re
    m = re.search(r'(exe\s*=\s*EXE\()', src)
    if m is None:
        m = re.search(r'(^EXE\()', src, re.M)
    # insert conditional icon kwarg into EXE(...) call
    m2 = re.search(r'EXE\(\s*a\.binaries', src)
    assert m2, 'EXE( call not found'
    insert_at = src.index('EXE(')
    # simpler: append icon kwarg before closing of EXE args — find 'console=False' or similar
    if 'console=False' in src:
        src = src.replace('console=False', "console=False,\n    icon='rbi_descriptive_coach/assets/icon.ico' if __import__('os').path.exists('rbi_descriptive_coach/assets/icon.ico') else None", 1)
    else:
        print('WARN: no console=False anchor in spec')
    open(path, 'w', encoding='utf-8').write(src)
    print('spec icon conditional added')
else:
    print('spec already has icon')
