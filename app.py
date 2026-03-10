import streamlit as st
import tempfile
import shutil
from pathlib import Path

st.set_page_config(page_title="Framescan", layout="wide")

st.markdown("""
<style>
    .block-container { max-width: 900px; }
    .stTabs [data-baseweb="tab-list"] { gap: 2rem; }
    .stTabs [data-baseweb="tab"] { font-size: 1.1rem; }
</style>
""", unsafe_allow_html=True)

st.title("Framescan")
st.caption("Analog video processing through print and scan")

tab_decompose, tab_recompose = st.tabs(["Decompose", "Recompose"])

# ── Decompose ──────────────────────────────────────────────────────────────

with tab_decompose:
    st.header("Video → Printable PDF")
    st.markdown("Upload a video clip, configure the grid, and download a print-ready PDF.")

    uploaded_video = st.file_uploader(
        "Upload video", type=["mp4", "mov", "avi", "mkv", "webm"],
        key="decompose_upload",
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        fps = st.number_input("FPS", min_value=1, max_value=60, value=12, step=1)
    with col2:
        dpi = st.number_input("DPI", min_value=72, max_value=600, value=300, step=50)
    with col3:
        frame_width_input = st.number_input(
            "Frame width (mm)", min_value=0, max_value=180, value=0, step=5,
            help="0 = auto (fit as many frames per page as possible)",
        )

    frame_width_mm = frame_width_input if frame_width_input > 0 else None

    if uploaded_video is not None:
        with tempfile.TemporaryDirectory(prefix="framescan_ui_") as tmp:
            video_path = Path(tmp) / uploaded_video.name
            video_path.write_bytes(uploaded_video.read())

            st.video(str(video_path))

            if st.button("Generate PDF", type="primary", key="btn_decompose"):
                with st.spinner("Extracting frames and building PDF..."):
                    from framescan.decompose import (
                        extract_frames, compute_grid, build_page, decompose_video,
                    )
                    from framescan.config import DPI as CFG_DPI

                    output_path = Path(tmp) / "framescan_output.pdf"
                    frames = extract_frames(str(video_path), fps)

                    if not frames:
                        st.error("No frames could be extracted.")
                    else:
                        fw, fh = frames[0].size
                        grid = compute_grid(fw, fh, len(frames), frame_width_mm=frame_width_mm)

                        cell_mm_w = grid["cell_w"] / CFG_DPI * 25.4
                        cell_mm_h = grid["cell_h"] / CFG_DPI * 25.4

                        st.success(
                            f"**{len(frames)}** frames at **{fps}fps** · "
                            f"Grid **{grid['cols']}x{grid['rows']}** · "
                            f"Frame size **{cell_mm_w:.1f}x{cell_mm_h:.1f}mm** · "
                            f"**{grid['total_pages']}** page(s)"
                        )

                        # Show preview of first page
                        from framescan.pdf import save_pages_as_pdf
                        pages = []
                        fpp = grid["frames_per_page"]
                        for page_num in range(grid["total_pages"]):
                            start = page_num * fpp
                            end = min(start + fpp, len(frames))
                            page_img = build_page(
                                frames[start:end], grid,
                                page_num=page_num + 1,
                                total_pages=grid["total_pages"],
                                total_frames=len(frames),
                                fps=fps,
                            )
                            pages.append(page_img)

                        preview = pages[0].copy()
                        preview.thumbnail((600, 800))
                        st.image(preview, caption="Page 1 preview", use_container_width=False)

                        save_pages_as_pdf(pages, str(output_path), dpi)

                        pdf_bytes = output_path.read_bytes()
                        st.download_button(
                            "Download PDF",
                            data=pdf_bytes,
                            file_name="framescan_output.pdf",
                            mime="application/pdf",
                        )


# ── Recompose ──────────────────────────────────────────────────────────────

with tab_recompose:
    st.header("Scanned Image → Video")
    st.markdown("Upload your scanned page(s) and get back a recomposed video clip.")

    uploaded_scans = st.file_uploader(
        "Upload scanned image(s)",
        type=["png", "jpg", "jpeg", "tiff", "bmp"],
        accept_multiple_files=True,
        key="recompose_upload",
    )

    if uploaded_scans:
        cols = st.columns(min(len(uploaded_scans), 4))
        for i, scan in enumerate(uploaded_scans):
            with cols[i % len(cols)]:
                st.image(scan, caption=scan.name, use_container_width=True)

        if st.button("Recompose Video", type="primary", key="btn_recompose"):
            with st.spinner("Detecting markers and assembling video..."):
                import cv2
                import numpy as np

                with tempfile.TemporaryDirectory(prefix="framescan_ui_") as tmp:
                    scan_paths = []
                    for scan in uploaded_scans:
                        p = Path(tmp) / scan.name
                        p.write_bytes(scan.read())
                        scan_paths.append(str(p))

                    try:
                        from framescan.recompose import recompose_scans
                        output_path = Path(tmp) / "recomposed.mp4"
                        recompose_scans(scan_paths, str(output_path))

                        st.success("Video assembled successfully.")
                        st.video(str(output_path))

                        video_bytes = output_path.read_bytes()
                        st.download_button(
                            "Download Video",
                            data=video_bytes,
                            file_name="framescan_recomposed.mp4",
                            mime="video/mp4",
                        )
                    except RuntimeError as e:
                        st.error(str(e))
