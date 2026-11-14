"""Repo-wide test settings."""

import os

# Unit tests never load the ~800 MB seq2seq normalization model; set it to "on" to test with the model.
os.environ.setdefault("HARNESS_NORMALIZATION_MODEL", "off")
