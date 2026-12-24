import os, tempfile
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("DEMO_MODE", "1")
os.environ.setdefault("APP_SECRET", "test-secret-that-is-long-enough-0123456789")
