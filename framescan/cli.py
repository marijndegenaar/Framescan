"""Framescan CLI — decompose video to printable grids, recompose scans back to video."""

import click


@click.group()
def main():
    """Framescan: analog video processing through print and scan."""
    pass


@main.command()
@click.argument("input_video", type=click.Path(exists=True))
@click.option("-o", "--output", default="framescan_output.pdf",
              help="Output PDF path (default: framescan_output.pdf)")
@click.option("--fps", default=12, show_default=True,
              help="Frames per second to extract")
@click.option("--dpi", default=300, show_default=True,
              help="Print resolution in DPI")
@click.option("--frame-width", default=None, type=float,
              help="Frame width in mm (height derived from aspect ratio). "
                   "Auto-computed if not set.")
def decompose(input_video, output, fps, dpi, frame_width):
    """Decompose a video into a printable frame grid PDF."""
    from .decompose import decompose_video
    decompose_video(input_video, output, fps=fps, dpi=dpi,
                    frame_width_mm=frame_width)


@main.command()
@click.argument("scans", nargs=-1, required=True, type=click.Path(exists=True))
@click.option("-o", "--output", default="framescan_recomposed.mp4",
              help="Output video path (default: framescan_recomposed.mp4)")
def recompose(scans, output):
    """Recompose scanned frame grid image(s) back into video."""
    from .recompose import recompose_scans
    recompose_scans(list(scans), output)


if __name__ == "__main__":
    main()
