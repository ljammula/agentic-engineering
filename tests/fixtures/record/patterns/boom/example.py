import sys

from model import model_from_env

sys.modules["boom_marker"] = 1
sys.path.insert(0, "boom-dir")
raise RuntimeError("boom")
