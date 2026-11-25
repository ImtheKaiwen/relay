# PyInstaller spec for the Relay Python sidecar (Windows, onedir).
#
# Why onedir: no per-launch extraction to %TEMP% (faster cold start, fewer AV
# heuristics, no stale temp dirs after a crash). The folder is shipped by the Tauri
# NSIS bundle as a resource and launched only from the install directory.
#
# Build:  uv run --group package pyinstaller packaging/relay-runtime.spec --noconfirm
# Output: dist/relay-runtime/relay-runtime.exe (+ _internal/)
# ruff: noqa
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = (
    # Lazily imported optional transports (providers/openai_gateway.py).
    collect_submodules("kaiwen_gateway.adapters")
    + collect_submodules("kaiwen_agent")
    + collect_submodules("websockets")
    + collect_submodules("relay_runtime")
    # Emotion worker (this exe re-launched with --emotion-worker): numpy + onnxruntime are bundled.
    # The vendor 'ser' package is NOT bundled: it is imported from the hash-verified model folder,
    # so the stdlib modules it uses are listed explicitly.
    + collect_submodules("onnxruntime")
    + ["numpy", "dataclasses", "json", "math", "pathlib", "wave", "struct"]
)

excludes = [
    "tkinter",
    "unittest",
    "pydoc",
    "doctest",
    "pytest",
    "pip",
    "setuptools",
    # Gateway server/redis extras are not used by the desktop sidecar.
    "redis",
    "starlette",
    "uvicorn",
]

a = Analysis(
    ["entry.py"],
    pathex=["../src"],
    binaries=[],
    # Hash list of the reviewed emotion model files (hashes only; no model content).
    datas=[
        (
            "../src/relay_runtime/emotion/adapters/ser_v5_reviewed.json",
            "relay_runtime/emotion/adapters",
        )
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="relay-runtime",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX-packed binaries are a common antivirus false-positive trigger
    console=True,  # stdio control channel; the host spawns it with CREATE_NO_WINDOW
    disable_windowed_traceback=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="relay-runtime",
)
