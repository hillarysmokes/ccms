"""
WSGI entry point for DirectAdmin/Passenger deployment.

This file allows the application to run on DirectAdmin shared hosting
with Passenger WSGI application manager.
"""

import os
import sys
from pathlib import Path

# Add the application root to the Python path
app_root = Path(__file__).resolve().parent
sys.path.insert(0, str(app_root))

# Set Django settings module
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

# Import and configure Django
from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
