import json
import os

SEED_DATA_DIR = os.path.join(os.path.dirname(__file__), "seed_data")

def load_json(filename):
    with open(os.path.join(SEED_DATA_DIR, filename), "r", encoding="utf-8") as f:
        return json.load(f)


help_content = load_json("help_content.json")
