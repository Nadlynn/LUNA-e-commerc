"""
wsgi.py — PythonAnywhere entry point for LUNA
"""
import sys
import os

# Add project directory to Python path
project_home = '/home/YOUR_USERNAME/luna'  # ← Ganti YOUR_USERNAME
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Set environment
os.environ['FLASK_ENV'] = 'production'

from app import app as application
