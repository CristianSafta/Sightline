"""Shared dataset locations for the renderer and the offline replay tools."""

from .director import DATA, ROOT

DEV = DATA.parent / "shopbench-reach"
FULL = ROOT / "output/ShopBench-v1.1/shopbench"
BASE = "f9fa6398563fed905c99cf152fe494d889cec987a6d732b51670ae11a69d47b5"
