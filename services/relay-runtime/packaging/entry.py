"""Frozen entry point for the packaged Relay sidecar (PyInstaller onedir).

Kept separate from ``relay_runtime.__main__`` so the package itself stays importable
without side effects. No environment secrets or config files are read here: the Rust
supervisor hands everything over the stdio control channel.

Self-contained emotion engine: the same executable doubles as the isolated emotion worker.
``relay-runtime.exe --emotion-worker <model_dir> <threads>`` runs only the worker loop (numpy +
onnxruntime are bundled), so no Python installation, virtualenv or interpreter path is needed.
The worker is a separate process, so a model crash or stall never touches the voice session.
"""

import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--emotion-worker":
        from relay_runtime.emotion.adapters.ser_v5_worker import main as worker_main

        sys.argv = [sys.argv[0], *sys.argv[2:]]
        sys.exit(worker_main())

    from relay_runtime.__main__ import main

    main()
