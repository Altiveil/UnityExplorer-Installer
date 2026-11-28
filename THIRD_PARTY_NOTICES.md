# Third-party software

The original installer source is Apache-2.0 licensed. This does not change the licenses
of Wails, Go, Python, build tools, game files, or downloaded mod packages.

## Embedded runtime

- **Python 3.12** — Python Software Foundation License, including its bundled
  third-party notices. https://www.python.org/ / https://github.com/python/cpython
- **Wails 3.0.0** — MIT license. https://github.com/wailsapp/wails
- **Go runtime and modules** — BSD/MIT and other applicable notices, collected
  from the pinned module graph. https://go.dev/
- **Microsoft Edge WebView2** — separately installed Windows runtime, governed
  by Microsoft terms. It is not bundled in this executable.
  https://developer.microsoft.com/microsoft-edge/webview2/
- **PyInstaller 6.22.3 bootloader** — GPL version 2 or later with the PyInstaller
  bootloader exception. https://github.com/pyinstaller/pyinstaller

Unmodified upstream license texts and third-party attribution files collected
by the build are embedded in the GUI executable. Open the **version badge**
to read the combined notices. The source archive includes `licenses-wails/`.
The standalone CLI also embeds the combined text; use `ueinstall.exe licenses`
to export it as JSON. Redistributors must preserve the applicable notices.

Python source: https://www.python.org/downloads/source/

The complete installer source and pinned build instructions are provided with
the release. The engine is a PyInstaller one-file executable embedded in the
Go application. No Qt, PySide6, Shiboken or bundled fonts are shipped by the
Wails release. The source archive is sufficient to rebuild modified versions.

## Downloaded on demand, not embedded

- BepInEx — https://github.com/BepInEx/BepInEx
- UnityExplorer original by sinai-dev — https://github.com/sinai-dev/UnityExplorer
- UnityExplorer maintained fork by yukieiji — https://github.com/yukieiji/UnityExplorer
- UniverseLib — bundled with the selected UnityExplorer package
- MelonLoader — https://github.com/LavaGang/MelonLoader

The Unity 6.6 Mono recipe downloads MelonLoader v0.7.3 (Apache-2.0) and
Jettcodey's UnityExplorer v4.15.0 (GPL-3.0). MelonLoader's bundled dependencies
retain their individual licenses and notices. Upstream binaries are not embedded
in this installer. https://github.com/LavaGang/MelonLoader/blob/v0.7.3/LICENSE.md

UniverseLib is LGPL-2.1 licensed; UnityExplorer is GPL-3.0 licensed.
https://github.com/Jettcodey/UniverseLib/blob/3d516b09674c4f271114dbe7b116a193fa630661/LICENSE

The recipe transforms two UniverseLib methods in the local staged copy and adds
an independently implemented scene-token adapter. The unmodified upstream sources,
the installed compatibility sources, and the recorded IL diff describe the change.
UniverseLib/UnityExplorer retain their upstream license; the installer's Apache-2.0
license does not relicense them. Redistributing a modified upstream binary requires
compliance with its own license, including applicable source obligations.
https://github.com/Jettcodey/UnityExplorer/tree/v4.15.0
https://github.com/Jettcodey/UniverseLib/tree/3d516b09674c4f271114dbe7b116a193fa630661

Each downloaded package retains its own license. This project is an independent
installer and is not an official Unity, BepInEx, UnityExplorer, or MelonLoader product.
