"""Build the separate daily-only package from verified assets."""
import shutil
import tempfile
from pathlib import Path

from lesson_assets import ROOT, stage_daily

OUTPUT = ROOT / ".cache/store"


def prepare():
    OUTPUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as temp:
        stage = Path(temp)
        count = stage_daily(stage)
        if OUTPUT.exists():
            shutil.rmtree(OUTPUT)
        stage.rename(OUTPUT)
    print(f"Prepared {count} approved files and the offline lesson in {OUTPUT}")


if __name__ == "__main__":
    prepare()
