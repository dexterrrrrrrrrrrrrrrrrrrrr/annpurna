"""Compatibility entry point: run against an isolated freshly seeded demo only."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).with_name('verify_ui.py')),run_name='__main__')
