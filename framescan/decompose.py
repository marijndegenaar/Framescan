import math
import subprocess
import shutil
import tempfile
from pathlib import Path
from PIL import Image

from .config import (
    A4_WIDTH_PX, A4_HEIGHT_PX, MARGIN_PX, DEFAULT_FPS,
    GRID_SPACING_PX, BG_COLOR, DPI, FRAME_BORDER_PX, MARKER_COLOR,
)


def extract_frames(video_path: str, target_fps: int = DEFAULT_FPS) -> list[Image.Image]:
    """Extract frames from video at the target FPS using FFmpeg.

    Uses FFmpeg's fps filter for accurate frame-rate conversion, which
    handles variable-frame-rate and complex containers better than OpenCV.
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError(
            "FFmpeg not found. Install it with: brew install ffmpeg"
        )

    with tempfile.TemporaryDirectory(prefix="framescan_") as tmp:
        pattern = str(Path(tmp) / "frame_%06d.png")
        cmd = [
            ffmpeg, "-i", video_path,
            "-vf", f"fps={target_fps}",
            "-vsync", "vfr",
            pattern,
            "-hide_banner", "-loglevel", "error",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg failed:\n{result.stderr}")

        frame_files = sorted(Path(tmp).glob("frame_*.png"))
        if not frame_files:
            raise RuntimeError(f"No frames extracted from: {video_path}")

        frames = [Image.open(f).convert("RGB") for f in frame_files]

    return frames


def compute_grid(frame_w: int, frame_h: int, num_frames: int,
                  frame_width_mm: float = None) -> dict:
    """Compute how many frames fit on one A4 page and the cell dimensions.

    If frame_width_mm is given, the cell size is fixed to that width (in mm)
    with height derived from the video aspect ratio. Otherwise the grid is
    auto-optimised to minimise the number of pages.
    """
    usable_w = A4_WIDTH_PX - 2 * MARGIN_PX
    usable_h = A4_HEIGHT_PX - 2 * MARGIN_PX
    aspect = frame_w / frame_h

    if frame_width_mm is not None:
        cell_w = int(frame_width_mm / 25.4 * DPI)
        cell_h = int(cell_w / aspect)
        cols = (usable_w + GRID_SPACING_PX) // (cell_w + GRID_SPACING_PX)
        rows = (usable_h + GRID_SPACING_PX) // (cell_h + GRID_SPACING_PX)
        cols = max(1, cols)
        rows = max(1, rows)
    else:
        min_cell = 60
        best_cols, best_rows, best_cell_w, best_cell_h = 1, 1, usable_w, usable_h
        best_score = 0

        for c in range(1, usable_w // min_cell + 1):
            cw = (usable_w - (c - 1) * GRID_SPACING_PX) // c
            ch = int(cw / aspect)
            if cw < min_cell or ch < min_cell:
                break
            r = (usable_h + GRID_SPACING_PX) // (ch + GRID_SPACING_PX)
            if r < 1:
                continue
            fpp = c * r
            pages = math.ceil(num_frames / fpp)
            score = (10000 - pages) * 1_000_000 + cw * ch
            if score > best_score:
                best_score = score
                best_cols, best_rows = c, r
                best_cell_w, best_cell_h = cw, ch

        cols, rows = best_cols, best_rows
        cell_w, cell_h = best_cell_w, best_cell_h

    frames_per_page = cols * rows
    total_pages = math.ceil(num_frames / frames_per_page) if frames_per_page > 0 else 1

    return {
        "cols": cols,
        "rows": rows,
        "cell_w": cell_w,
        "cell_h": cell_h,
        "frames_per_page": frames_per_page,
        "total_pages": total_pages,
    }


def build_page(frames: list[Image.Image], grid: dict, page_num: int,
               total_pages: int, total_frames: int, fps: int) -> Image.Image:
    """Compose one A4 page with frames in a grid, markers, and QR code."""
    from .markers import draw_markers, draw_qr
    from PIL import ImageDraw

    page = Image.new("RGB", (A4_WIDTH_PX, A4_HEIGHT_PX), BG_COLOR)
    draw = ImageDraw.Draw(page)

    cols, rows = grid["cols"], grid["rows"]
    cell_w, cell_h = grid["cell_w"], grid["cell_h"]
    b = FRAME_BORDER_PX

    for idx, frame in enumerate(frames):
        row = idx // cols
        col = idx % cols
        x = MARGIN_PX + col * (cell_w + GRID_SPACING_PX)
        y = MARGIN_PX + row * (cell_h + GRID_SPACING_PX)

        # Draw black border around the cell
        draw.rectangle(
            [x - b, y - b, x + cell_w + b - 1, y + cell_h + b - 1],
            outline=MARKER_COLOR, width=b,
        )

        thumb = frame.resize((cell_w, cell_h), Image.LANCZOS)
        page.paste(thumb, (x, y))

    metadata = {
        "fps": fps,
        "grid": [cols, rows],
        "frame_size": [cell_w, cell_h],
        "spacing": GRID_SPACING_PX,
        "margin": MARGIN_PX,
        "page": page_num,
        "total_pages": total_pages,
        "total_frames": total_frames,
    }

    draw_markers(page)
    draw_qr(page, metadata)

    return page


def decompose_video(video_path: str, output_path: str,
                    fps: int = DEFAULT_FPS, dpi: int = 300,
                    frame_width_mm: float = None) -> None:
    """Full pipeline: video → extracted frames → grid pages → PDF."""
    from .pdf import save_pages_as_pdf

    frames = extract_frames(video_path, fps)
    if not frames:
        raise RuntimeError("No frames extracted from video.")

    frame_w, frame_h = frames[0].size
    grid = compute_grid(frame_w, frame_h, len(frames), frame_width_mm=frame_width_mm)

    click_echo = None
    try:
        import click
        click_echo = click.echo
    except ImportError:
        click_echo = print

    cell_mm_w = grid['cell_w'] / DPI * 25.4
    cell_mm_h = grid['cell_h'] / DPI * 25.4
    click_echo(f"Extracted {len(frames)} frames at {fps}fps")
    click_echo(f"Grid: {grid['cols']}x{grid['rows']} = {grid['frames_per_page']} frames/page")
    click_echo(f"Frame cell: {grid['cell_w']}x{grid['cell_h']}px ({cell_mm_w:.1f}x{cell_mm_h:.1f}mm)")
    click_echo(f"Pages: {grid['total_pages']}")

    pages: list[Image.Image] = []
    fpp = grid["frames_per_page"]

    for page_num in range(grid["total_pages"]):
        start = page_num * fpp
        end = min(start + fpp, len(frames))
        page_frames = frames[start:end]
        page_img = build_page(
            page_frames, grid,
            page_num=page_num + 1,
            total_pages=grid["total_pages"],
            total_frames=len(frames),
            fps=fps,
        )
        pages.append(page_img)

    save_pages_as_pdf(pages, output_path, dpi)
    click_echo(f"Saved to {output_path}")
