"""Check the real Android WebView on a disposable English-language emulator."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


def adb(*args):
    return subprocess.check_output(["adb", "-s", device, *args], timeout=35)


def screen(name):
    (folder / (name + ".png")).write_bytes(adb("exec-out", "screencap", "-p"))


def controls():
    raw = adb("exec-out", "uiautomator", "dump", "/dev/tty")
    if b"<hierarchy" not in raw or b"</hierarchy>" not in raw:
        return []
    root = ET.fromstring(raw[raw.index(b"<hierarchy"):raw.rindex(b"</hierarchy>") + 12])
    return [((" ".join((node.get("text", ""), node.get("content-desc", "")))).strip(), node)
            for node in root.iter("node") if node.get("package") == package]


def wait_for(pattern):
    end = time.monotonic() + 60
    while time.monotonic() < end:
        nodes = controls()
        for label, node in nodes:
            if "try the lesson again" in label.lower():
                raise RuntimeError("The Android WebView stopped. The backup reader is active.")
            if re.search(pattern, label, re.I):
                return node
    labels = " | ".join(label[:42] for label, _ in nodes if label)
    raise RuntimeError(f"Missing {pattern}. Android controls: {labels[:480]}")


def tap(node):
    x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))


def test():
    # The runner starts the app only after it has installed the universal APK.
    wait_for("Select a character")
    tile = wait_for(r"^[\u3400-\u9fff]\s+[a-züāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]+")
    screen("01-lesson")
    tap(tile)
    write = wait_for("write it")
    screen("02-character")
    tap(write)
    wait_for("mistakes")
    screen("03-writing")
    adb("shell", "input", "keyevent", "KEYCODE_BACK")
    wait_for("Select a character")
    tap(wait_for("credits"))
    wait_for("privacy policy")
    screen("04-credits")
    print("Android WebView opened the lesson, character, writing quiz and privacy link. Back passed.")


def test_internal():
    wait_for("Select a character")
    tap(wait_for(r"^Chapters\b"))
    screen_after = wait_for("Start reading")
    screen("05-chapters")
    tap(screen_after)
    wait_for("The Communist Party")
    screen("06-passage")
    tap(wait_for(r"^领\s+l"))
    wait_for("write it")
    screen("07-card")
    adb("shell", "input", "keyevent", "KEYCODE_BACK")
    wait_for("The Communist Party")
    tap(wait_for(r"^Characters\b"))
    tap(wait_for("Start practice"))
    wait_for("Got it")
    screen("08-practice")
    tap(wait_for("Got it"))
    wait_for(r"1\s*/\s*1,?604")
    adb("shell", "am", "force-stop", package)
    adb("shell", "am", "start", "-W", "-n", package + "/app.dazibao.QuoteActivity")
    wait_for("Select a character")
    tap(wait_for(r"^Characters\b"))
    wait_for(r"1\s*/\s*1,?604")
    tap(wait_for(r"^Chapters\b"))
    wait_for("Continue")
    screen("09-continue")
    print("Android WebView opened both modes and restored both positions after restart.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", help="ADB serial of a test emulator")
    parser.add_argument("folder", type=Path, help="Test screenshots")
    parser.add_argument("--internal", action="store_true", help="Test a new installation of the internal debug APK")
    args = parser.parse_args()
    device, folder = args.device, args.folder
    package = "app.dazibao.internal" if args.internal else "app.dazibao"
    if not re.fullmatch(r"emulator-\d+", device):
        parser.error("Use a test emulator.")
    folder.mkdir(exist_ok=True, parents=True)
    try:
        if args.internal:
            test_internal()
        else:
            test()
    except Exception as error:
        print(f"::error::{error}", file=sys.stderr)
        screen("failure")
        raise
