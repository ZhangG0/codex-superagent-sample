#!/usr/bin/env python3
"""Single-repository entry point for installation and local service management."""
import runpy
import sys
from pathlib import Path

if __name__ == '__main__':
    workflow = Path(__file__).resolve().parent / 'workflow'
    sys.path.insert(0, str(workflow))
    runpy.run_path(str(workflow / 'suite.py'), run_name='__main__')
