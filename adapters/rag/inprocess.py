import importlib


def build(name, **options):
    from core.knowledge.contracts import RETRIEVERS

    module, attr = RETRIEVERS[name]
    return getattr(importlib.import_module(module), attr)(**options)
