# -*- coding: utf-8 -*-
"""HTTPS certificates: Windows' own store plus a bundled list of root certificates (cacert.pem, from certifi).
Windows installs some root certificates only when its own programs first need them, so Python alone can fail
with CERTIFICATE_VERIFY_FAILED on a site that opens fine in the browser."""
import os, ssl

PEM = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cacert.pem')


def ctx():
    try:
        c = ssl.create_default_context()
    except Exception:
        return None
    if os.path.exists(PEM):
        try:
            c.load_verify_locations(PEM)
        except Exception:
            pass
    return c
