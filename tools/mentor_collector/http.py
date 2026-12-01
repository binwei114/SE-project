"""Verified TLS for Python installations without a bundled CA store."""
import os
import ssl
from urllib.request import urlopen

import certifi


def secure_open(request, timeout=25):
    context = ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or certifi.where())
    return urlopen(request, timeout=timeout, context=context)
