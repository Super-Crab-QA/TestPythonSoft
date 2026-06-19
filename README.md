# Screen OCR Translator

Portable Windows 11 desktop application prototype for parsing text from a selected screen area and showing the translation in a separate window.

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

## Local run

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

OCR uses `pytesseract`, so portable Windows builds must include the Tesseract OCR binary in the same distribution folder or provide it on `PATH`.
Translation uses `deep-translator` with Google Translate and therefore requires network access.

## Portable Windows build

```bash
pip install -r requirements.txt
pyinstaller screen_translator.spec
```

The generated `dist/ScreenOCRTranslator` folder can be copied to a Windows 11 machine and launched without installing the Python project separately.
If Tesseract is not installed globally, place its executable and data files in the distribution and configure `pytesseract.pytesseract.tesseract_cmd` accordingly before building.
