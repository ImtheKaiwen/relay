"""Frozen entry point for the packaged Relay sidecar (PyInstaller onedir).

Kept separate from ``relay_runtime.__main__`` so the package itself stays importable
without side effects. No arguments, environment secrets or config files are read
here: the Rust supervisor hands everything over the stdio control channel.
"""

from relay_runtime.__main__ import main

if __name__ == "__main__":
    main()
