"""Verify and promote an existing snapshot using the same CAS as the publisher."""

import argparse
import json
import re

from adapters.factory import vector_store
from config.providers import provider


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("sha256", help="Trusted manifest checksum recorded during publication")
    args = parser.parse_args()
    if provider("VECTOR_STORE_PROVIDER") != "qdrant_local" or not re.fullmatch(
        "[0-9a-f]{32}", args.version
    ):
        parser.error("Expected qdrant_local and a snapshot version")
    store = vector_store()
    previous = store.revision()
    store.activate(json.dumps(vars(args)).encode(), previous)
    print(store.revision().decode())


if __name__ == "__main__":
    main()
