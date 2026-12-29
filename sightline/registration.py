"""The browser reads these four static resources. Setup photographs never cross the API."""

REGISTRATION = {
    "scanner.wasm": ("spatial/markers/sightline_marks_bg.wasm", "application/wasm"),
    "credits.txt": ("spatial/markers/NOTICE.txt", "text/plain"),
    "cards.pdf": ("demo/registration/Sightline-cards.pdf", "application/pdf"),
    "setup.png": ("demo/registration/setup.png", "image/png"),
}
