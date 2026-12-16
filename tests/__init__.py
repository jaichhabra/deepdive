"""Tests must never reach the real keychain: one of them once deleted the key its developer had saved."""
import os

os.environ["PYTHON_KEYRING_BACKEND"] = "keyring.backends.null.Keyring"
