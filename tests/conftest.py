import os
import sys

EDA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(EDA)
sys.path.insert(0, EDA)
DESIGNS = os.path.join(EDA, "designs")  # 2026-12-25 迁出 WenQuest：三块真板作回归样板
EXAMPLE_CAP = os.path.join(EDA, "examples", "factories", "example-smt.yaml")
