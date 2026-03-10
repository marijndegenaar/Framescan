DPI = 300

# A4 in pixels at 300 DPI
A4_WIDTH_MM = 210
A4_HEIGHT_MM = 297
A4_WIDTH_PX = int(A4_WIDTH_MM / 25.4 * DPI)   # 2480
A4_HEIGHT_PX = int(A4_HEIGHT_MM / 25.4 * DPI)  # 3508

MARGIN_MM = 12
MARGIN_PX = int(MARGIN_MM / 25.4 * DPI)  # ~142px

DEFAULT_FPS = 12

# Registration marker size
MARKER_SIZE_PX = 15
MARKER_OFFSET_PX = MARGIN_PX // 2  # centered in margin

# Spacing between frames in the grid (~2mm at 300 DPI)
GRID_SPACING_PX = 24

# Black border drawn around each frame cell (helps with scan detection)
FRAME_BORDER_PX = 2

# Inward crop applied when extracting frames from a scan to trim bleed
SCAN_CROP_PX = 8

# QR code size (pixels) — placed in bottom-right margin
QR_SIZE_PX = MARGIN_PX - 10  # fill most of the margin, with a small pad

# Background color for the print sheet
BG_COLOR = (255, 255, 255)
FRAME_BORDER_COLOR = (200, 200, 200)
MARKER_COLOR = (0, 0, 0)
