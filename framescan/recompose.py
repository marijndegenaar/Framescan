"""Recompose scanned frame grid images back into video."""

import cv2
import numpy as np

from .config import MARGIN_PX, GRID_SPACING_PX, DEFAULT_FPS, SCAN_CROP_PX
from .markers import detect_corners, correct_perspective, decode_qr


def process_scan(scan_path: str) -> tuple[list[np.ndarray], dict]:
    """
    Load a scanned image, detect markers, correct perspective, read QR,
    and extract individual frames.

    Returns (list_of_frame_arrays_BGR, metadata_dict).
    """
    scan = cv2.imread(scan_path)
    if scan is None:
        raise RuntimeError(f"Cannot read scan image: {scan_path}")

    metadata = decode_qr(scan)

    corners = detect_corners(scan)
    if corners is None:
        raise RuntimeError(
            f"Could not detect registration markers in: {scan_path}\n"
            "Make sure all three corner markers are visible in the scan."
        )

    corrected = correct_perspective(scan, corners)

    if metadata is None:
        metadata = decode_qr(corrected)
    if metadata is None:
        raise RuntimeError(
            f"Could not read QR metadata from: {scan_path}\n"
            "Make sure the QR code in the bottom-right corner is visible."
        )

    frames = slice_frames(corrected, metadata)
    return frames, metadata


def slice_frames(corrected: np.ndarray, metadata: dict) -> list[np.ndarray]:
    """Extract individual frame images from a perspective-corrected page.

    Uses spacing and margin from QR metadata for grid positions.
    Crops inward by SCAN_CROP_PX to trim border/spacing artifacts.
    """
    cols, rows = metadata["grid"]
    cell_w, cell_h = metadata["frame_size"]
    spacing = metadata.get("spacing", GRID_SPACING_PX)
    margin = metadata.get("margin", MARGIN_PX)
    c = SCAN_CROP_PX

    total_frames = metadata["total_frames"]
    page_num = metadata["page"]
    frames_per_page = cols * rows
    start_idx = (page_num - 1) * frames_per_page
    count_on_page = min(frames_per_page, total_frames - start_idx)

    img_h, img_w = corrected.shape[:2]

    frames = []
    for idx in range(count_on_page):
        row = idx // cols
        col = idx % cols
        x = margin + col * (cell_w + spacing)
        y = margin + row * (cell_h + spacing)

        x1 = max(0, min(x + c, img_w))
        y1 = max(0, min(y + c, img_h))
        x2 = max(0, min(x + cell_w - c, img_w))
        y2 = max(0, min(y + cell_h - c, img_h))

        frame = corrected[y1:y2, x1:x2]
        if frame.size > 0:
            frames.append(frame)

    return frames


def assemble_video(all_frames: list[np.ndarray], output_path: str, fps: int = DEFAULT_FPS) -> None:
    """Write a list of BGR frame arrays to a video file."""
    if not all_frames:
        raise RuntimeError("No frames to assemble.")

    h, w = all_frames[0].shape[:2]

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(output_path, fourcc, fps, (w, h))

    if not writer.isOpened():
        raise RuntimeError(f"Cannot open video writer for: {output_path}")

    for frame in all_frames:
        if frame.shape[:2] != (h, w):
            frame = cv2.resize(frame, (w, h))
        writer.write(frame)

    writer.release()


def recompose_scans(scan_paths: list[str], output_path: str) -> None:
    """Full pipeline: scanned images → detected frames → video."""
    page_data: list[tuple[int, list[np.ndarray], dict]] = []

    for path in scan_paths:
        frames, metadata = process_scan(path)
        page_data.append((metadata["page"], frames, metadata))

    page_data.sort(key=lambda x: x[0])

    fps = page_data[0][2].get("fps", DEFAULT_FPS)
    total_frames = page_data[0][2].get("total_frames", 0)

    all_frames: list[np.ndarray] = []
    for _, frames, _ in page_data:
        all_frames.extend(frames)

    echo = None
    try:
        import click
        echo = click.echo
    except ImportError:
        echo = print

    echo(f"Detected {len(all_frames)} frames across {len(page_data)} page(s)")
    if total_frames and len(all_frames) != total_frames:
        echo(f"Warning: expected {total_frames} frames, got {len(all_frames)}")
    echo(f"Assembling video at {fps}fps")

    assemble_video(all_frames, output_path, fps)
    echo(f"Saved to {output_path}")
