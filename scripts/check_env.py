#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境自检（薄封装，实际逻辑在 engine/check_env.py，学科包内同样可用）。"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.exit(subprocess.run([sys.executable, os.path.join(ROOT, 'engine', 'check_env.py')]).returncode)
