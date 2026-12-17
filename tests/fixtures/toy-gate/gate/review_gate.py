"""A toy gate script: it imports the catalogue code the way a real provider's script does, so the guard's file list has an import closure to follow."""
from gatelib.core import tags


def main():
    return tags.rank("low")
