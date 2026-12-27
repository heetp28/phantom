from pathlib import Path

from setuptools import find_packages, setup

README = Path(__file__).parent / "README.md"
long_description = README.read_text(encoding="utf-8") if README.is_file() else ""

setup(
    name="phantom-hub",
    version="1.0.0",
    description="A local-first personal developer desktop hub and computer cockpit",
    long_description=long_description,
    long_description_content_type="text/markdown",
    python_requires=">=3.10",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    install_requires=[
        "PySide6>=6.8,<7.0",
        "psutil>=6.0",
        "pymupdf>=1.24",
        "python-docx>=1.1",
        "requests>=2.31",
        "qrcode>=7.4",
        "pillow>=10.0",
    ],
    extras_require={
        "test": [
            "pytest>=8.0",
        ],
    },
    entry_points={
        "gui_scripts": [
            "phantom=phantom.main:main",
        ],
        "console_scripts": [
            "phantom-cli=phantom.main:main",
            "phantom-add-bookmark=phantom.modules.launcher.add_bookmark_cli:main",
        ],
    },
)
