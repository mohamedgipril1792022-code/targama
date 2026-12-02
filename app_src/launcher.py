# -*- coding: utf-8 -*-
"""Start the UI (used by run.bat)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server
server.serve()
