from setuptools import setup, find_packages

setup(
    name="framescan",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "click",
        "opencv-python",
        "Pillow",
        "qrcode[pil]",
        "reportlab",
        "numpy",
    ],
    entry_points={
        "console_scripts": [
            "framescan=framescan.cli:main",
        ],
    },
)
