import sys, pathlib
SK = pathlib.Path(__file__).resolve().parents[1] / "vendor" / "nodekit_skill"
sys.path.insert(0, str(SK))
from library.shapes import grass_tuft
def build():
    return grass_tuft()
