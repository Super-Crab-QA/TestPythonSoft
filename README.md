# Screen OCR Translator

Portable Windows 11 desktop application for parsing text from a selected screen area and showing the translation in a separate window.

## Features

- Python + PyQt5 desktop UI.
- Two independent windows:
  - transparent resizable capture frame that defines the screen OCR area;
  - control/translation window with translated text output.
- Independent always-on-top toggles for the capture frame and translation window.
- Capture frame opacity control.
- Target language selector.
- Refresh interval slider from 0.1 seconds to 3 seconds.
- Translated text is painted at the same relative positions as the recognized source text inside the capture area.
- OCR works without a separately installed Tesseract binary by using the OCR engine built into Windows 10/11 through the bundled `winsdk` Python package.

## Local run

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Translation uses `deep-translator` with Google Translate and therefore requires network access.
Windows OCR requires at least one Windows OCR language pack installed in the OS image; no Tesseract installation is needed.

## Portable Windows build

Build on Windows 11 to produce a Windows executable:

```powershell
.\scripts\build_portable_windows.ps1
```

The generated `dist/ScreenOCRTranslator` folder and `dist/ScreenOCRTranslator.zip` archive can be copied to a Windows 11 machine and launched without installing the Python project or Tesseract separately.

> Note: PyInstaller cannot cross-compile a Windows `.exe` from Linux. Run the build commands on Windows 11 for the requested ready-to-run Windows portable distribution.
