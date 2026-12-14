#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预览帧（薄封装，等价于 render.py --preview）。"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cmd = [sys.executable, os.path.join(ROOT, 'scripts', 'render.py')] + sys.argv[1:] + ['--preview']
sys.exit(subprocess.run(cmd).returncode)
