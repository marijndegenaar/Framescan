"""PDF generation from PIL page images using ReportLab."""

import io
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


def save_pages_as_pdf(pages: list[Image.Image], output_path: str, dpi: int = 300) -> None:
    """Save a list of PIL Images as a multi-page PDF at the specified DPI."""
    a4_w_pt, a4_h_pt = A4  # points (72 per inch)

    c = canvas.Canvas(output_path, pagesize=A4)

    for page_img in pages:
        buf = io.BytesIO()
        page_img.save(buf, format="PNG", dpi=(dpi, dpi))
        buf.seek(0)

        img_reader = ImageReader(buf)
        c.drawImage(img_reader, 0, 0, width=a4_w_pt, height=a4_h_pt)
        c.showPage()

    c.save()
