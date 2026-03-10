# Framescan

A CLI tool that decomposes video into printable frame grids and recomposes scanned prints back into video — adding analog print/scan texture to your clips.

## Install

```bash
pip install -r requirements.txt
```

FFmpeg must be installed on your system (`brew install ffmpeg` on macOS).

## Usage

### Decompose: Video → Printable PDF

```bash
python -m framescan decompose input.mp4 -o print_sheet.pdf --fps 12 --dpi 300
```

Extracts frames at 12fps, arranges them in a grid on A4 pages with registration marks and QR metadata, and outputs a print-ready PDF.

### Recompose: Scanned Image → Video

```bash
python -m framescan recompose scanned_page.png -o output.mp4
```

Detects registration marks, corrects perspective, reads QR metadata, extracts individual frames, and reassembles the video.

For multi-page scans:

```bash
python -m framescan recompose page1.png page2.png -o output.mp4
```

### Web UI

A Streamlit-based UI is also available for both decompose and recompose workflows:

```bash
streamlit run app.py
```
