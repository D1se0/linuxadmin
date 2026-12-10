#!/usr/bin/env python3
"""Lanzador: python3 linuxadmin.py   (o ./linuxadmin.py)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from linuxadmin.cli import main

if __name__ == "__main__":
    sys.exit(main())
