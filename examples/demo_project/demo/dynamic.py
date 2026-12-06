def load(name: str) -> object:
    return __import__(name)
