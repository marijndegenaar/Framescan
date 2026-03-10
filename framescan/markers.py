"""Registration mark drawing/detection and QR code encode/decode."""

from __future__ import annotations

import json
import cv2
import numpy as np
import qrcode
from typing import Optional
from PIL import Image, ImageDraw

from .config import (
    A4_WIDTH_PX, A4_HEIGHT_PX, MARGIN_PX,
    MARKER_SIZE_PX, MARKER_OFFSET_PX, MARKER_COLOR, QR_SIZE_PX,
)

# ---------------------------------------------------------------------------
# Marker geometry
# ---------------------------------------------------------------------------
# Asymmetric corner markers so orientation is unambiguous:
#   Top-left:     1 square
#   Top-right:    2 squares (horizontal)
#   Bottom-left:  3 squares (L-shape)
#   Bottom-right: reserved for QR code

S = MARKER_SIZE_PX
GAP = S  # gap between squares in multi-square markers


def _marker_positions():
    """Return (corner_name, list_of_rect_xywh) for each corner marker."""
    tl_x = MARKER_OFFSET_PX
    tl_y = MARKER_OFFSET_PX
    tr_x = A4_WIDTH_PX - MARKER_OFFSET_PX - S
    tr_y = MARKER_OFFSET_PX
    bl_x = MARKER_OFFSET_PX
    bl_y = A4_HEIGHT_PX - MARKER_OFFSET_PX - S

    return {
        "top_left": [(tl_x, tl_y, S, S)],
        "top_right": [
            (tr_x, tr_y, S, S),
            (tr_x - S - GAP, tr_y, S, S),
        ],
        "bottom_left": [
            (bl_x, bl_y, S, S),
            (bl_x + S + GAP, bl_y, S, S),
            (bl_x, bl_y - S - GAP, S, S),
        ],
    }


def draw_markers(page: Image.Image) -> None:
    """Draw asymmetric registration markers onto a PIL page image."""
    draw = ImageDraw.Draw(page)
    for rects in _marker_positions().values():
        for (x, y, w, h) in rects:
            draw.rectangle([x, y, x + w, y + h], fill=MARKER_COLOR)


def draw_qr(page: Image.Image, metadata: dict) -> None:
    """Encode metadata as a QR code and paste it into the bottom-right margin."""
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        border=2,
        box_size=10,
    )
    qr.add_data(json.dumps(metadata, separators=(",", ":")))
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_img = qr_img.resize((QR_SIZE_PX, QR_SIZE_PX), Image.LANCZOS)

    qr_x = A4_WIDTH_PX - MARGIN_PX + (MARGIN_PX - QR_SIZE_PX) // 2
    qr_y = A4_HEIGHT_PX - MARGIN_PX + (MARGIN_PX - QR_SIZE_PX) // 2
    page.paste(qr_img, (qr_x, qr_y))


# ---------------------------------------------------------------------------
# Detection (used by recompose)
# ---------------------------------------------------------------------------

def _find_black_squares(gray: np.ndarray, min_size: int, max_size: int) -> list[tuple[int, int, int, int]]:
    """Find black square-ish blobs in a grayscale image. Returns list of (cx, cy, w, h)."""
    _, thresh = cv2.threshold(gray, 80, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    squares = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if min_size <= w <= max_size and min_size <= h <= max_size:
            aspect = w / h if h > 0 else 0
            if 0.6 < aspect < 1.7:
                squares.append((x + w // 2, y + h // 2, w, h))
    return squares


def _cluster_nearby(points: list[tuple[int, int, int, int]], radius: int) -> list[list[tuple[int, int, int, int]]]:
    """Group squares whose centers are within `radius` of each other."""
    used = [False] * len(points)
    clusters: list[list[tuple[int, int, int, int]]] = []

    for i, (cx, cy, w, h) in enumerate(points):
        if used[i]:
            continue
        cluster = [(cx, cy, w, h)]
        used[i] = True
        for j, (cx2, cy2, w2, h2) in enumerate(points):
            if used[j]:
                continue
            if abs(cx - cx2) < radius and abs(cy - cy2) < radius:
                cluster.append((cx2, cy2, w2, h2))
                used[j] = True
        clusters.append(cluster)

    return clusters


def detect_corners(scan: np.ndarray) -> Optional[dict]:
    """
    Detect the three registration marker clusters and return each
    individual marker square position for use in the homography.

    Returns dict with:
      - 'src_pts': list of (x,y) detected marker square centers
      - 'dst_pts': list of (x,y) canonical marker square centers
      - 'top_left', 'top_right', 'bottom_left', 'bottom_right': cluster centers
    Or None if detection fails.
    """
    gray = cv2.cvtColor(scan, cv2.COLOR_BGR2GRAY) if len(scan.shape) == 3 else scan

    h_img, w_img = gray.shape[:2]
    avg_dim = (h_img + w_img) / 2
    min_sq = max(5, int(avg_dim * 0.002))
    max_sq = int(avg_dim * 0.02)

    squares = _find_black_squares(gray, min_sq, max_sq)
    if len(squares) < 6:
        return None

    cluster_radius = max_sq * 5
    clusters = _cluster_nearby(squares, cluster_radius)

    sized: dict[int, list] = {}
    for cluster in clusters:
        n = len(cluster)
        if n in (1, 2, 3):
            cx = int(np.mean([p[0] for p in cluster]))
            cy = int(np.mean([p[1] for p in cluster]))
            sized.setdefault(n, []).append({
                "center": (cx, cy),
                "squares": [(p[0], p[1]) for p in cluster],
            })

    if 1 not in sized or 2 not in sized or 3 not in sized:
        return None

    tl_data = sized[1][0]
    tr_data = sized[2][0]
    bl_data = sized[3][0]

    tl = tl_data["center"]
    tr = tr_data["center"]
    bl = bl_data["center"]
    br_x = tr[0] + bl[0] - tl[0]
    br_y = tr[1] + bl[1] - tl[1]

    # Build matched point pairs from individual squares to canonical positions
    canonical = _marker_positions()
    src_pts = []
    dst_pts = []

    for label, data in [("top_left", tl_data), ("top_right", tr_data), ("bottom_left", bl_data)]:
        detected_sqs = sorted(data["squares"])
        canonical_rects = canonical[label]
        canonical_centers = sorted([(r[0] + r[2] / 2, r[1] + r[3] / 2) for r in canonical_rects])

        for (sx, sy), (dx, dy) in zip(detected_sqs, canonical_centers):
            src_pts.append((sx, sy))
            dst_pts.append((dx, dy))

    return {
        "top_left": tl,
        "top_right": tr,
        "bottom_left": bl,
        "bottom_right": (br_x, br_y),
        "src_pts": src_pts,
        "dst_pts": dst_pts,
    }


def correct_perspective(scan: np.ndarray, corners: dict) -> np.ndarray:
    """Warp the scanned image using a homography computed from all detected
    marker squares (6 point pairs) plus the QR code corners if available,
    for higher accuracy than a basic 4-point perspective transform.

    The QR code provides anchor points near the bottom-right corner,
    giving the homography coverage of all four corners of the page.
    """
    src_pts = list(corners["src_pts"])
    dst_pts = list(corners["dst_pts"])

    # Add QR code center as bottom-right anchor
    qr_corners = _detect_qr_corners(scan)
    if qr_corners is not None and len(qr_corners) >= 2:
        detected_center = qr_corners.mean(axis=0)
        qr_x = A4_WIDTH_PX - MARGIN_PX + (MARGIN_PX - QR_SIZE_PX) // 2
        qr_y = A4_HEIGHT_PX - MARGIN_PX + (MARGIN_PX - QR_SIZE_PX) // 2
        canonical_center = (qr_x + QR_SIZE_PX / 2.0, qr_y + QR_SIZE_PX / 2.0)
        src_pts.append(tuple(detected_center))
        dst_pts.append(canonical_center)

    src = np.float32(src_pts)
    dst = np.float32(dst_pts)

    M, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    if M is None:
        # Fallback to basic 4-point transform
        canonical = _marker_positions()
        def center_of(rects):
            xs = [r[0] + r[2] / 2 for r in rects]
            ys = [r[1] + r[3] / 2 for r in rects]
            return (np.mean(xs), np.mean(ys))

        dst4 = np.float32([
            center_of(canonical["top_left"]),
            center_of(canonical["top_right"]),
            center_of(canonical["bottom_left"]),
            (A4_WIDTH_PX - MARKER_OFFSET_PX - S / 2,
             A4_HEIGHT_PX - MARKER_OFFSET_PX - S / 2),
        ])
        src4 = np.float32([
            corners["top_left"],
            corners["top_right"],
            corners["bottom_left"],
            corners["bottom_right"],
        ])
        M = cv2.getPerspectiveTransform(src4, dst4)

    corrected = cv2.warpPerspective(scan, M, (A4_WIDTH_PX, A4_HEIGHT_PX))
    return corrected


def _detect_qr_corners(image: np.ndarray) -> Optional[np.ndarray]:
    """Detect the QR code in the image and return its 4 corner points
    in the coordinate system of the full image.

    Returns Nx2 array of corner points or None.
    """
    detector = cv2.QRCodeDetector()
    h_img, w_img = image.shape[:2]

    offsets_and_regions = [
        ((int(h_img * 0.9), int(w_img * 0.9)),
         image[int(h_img * 0.9):, int(w_img * 0.9):]),
        ((int(h_img * 0.8), int(w_img * 0.8)),
         image[int(h_img * 0.8):, int(w_img * 0.8):]),
        ((int(h_img * 0.5), int(w_img * 0.5)),
         image[int(h_img * 0.5):, int(w_img * 0.5):]),
        ((0, 0), image),
    ]

    for (oy, ox), region in offsets_and_regions:
        data, pts, _ = detector.detectAndDecode(region)
        if data and pts is not None:
            pts = pts.reshape(-1, 2) + np.array([ox, oy], dtype=np.float32)
            return pts

        for scale in (3, 5):
            big = cv2.resize(region, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_CUBIC)
            if max(big.shape[:2]) > 4000:
                continue
            data, pts, _ = detector.detectAndDecode(big)
            if data and pts is not None:
                pts = pts.reshape(-1, 2) / scale + np.array([ox, oy], dtype=np.float32)
                return pts

    return None


def decode_qr(image: np.ndarray) -> Optional[dict]:
    """Read the QR code from an image (original scan or corrected).

    Tries progressively wider regions around the expected QR position
    (bottom-right corner) with upscaling for reliable detection.
    """
    detector = cv2.QRCodeDetector()
    h_img, w_img = image.shape[:2]

    regions = [
        image[int(h_img * 0.9):, int(w_img * 0.9):],
        image[int(h_img * 0.8):, int(w_img * 0.8):],
        image[int(h_img * 0.5):, int(w_img * 0.5):],
        image,
    ]

    for region in regions:
        data, _, _ = detector.detectAndDecode(region)
        if data:
            try:
                return json.loads(data)
            except (json.JSONDecodeError, ValueError):
                continue

        for scale in (3, 5):
            big = cv2.resize(region, None, fx=scale, fy=scale,
                             interpolation=cv2.INTER_CUBIC)
            if max(big.shape[:2]) > 4000:
                continue
            data, _, _ = detector.detectAndDecode(big)
            if data:
                try:
                    return json.loads(data)
                except (json.JSONDecodeError, ValueError):
                    continue

    return None
