"""Check the merged manifest XML printed by bundletool dump manifest."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

manifest = ET.parse(Path(sys.argv[1])).getroot()
android = "{http://schemas.android.com/apk/res/android}"
application = manifest.find("application")
sdk = manifest.find("uses-sdk")
if manifest.get("package") != "app.dazibao" or application is None or sdk is None:
    sys.exit("Unexpected app ID or missing application or SDK")
if int(sdk.get(android + "targetSdkVersion")) < 36 or sdk.get(android + "minSdkVersion") != "26":
    sys.exit("Check the target and minimum SDK for this release")
for name in ("debuggable", "testOnly", "allowBackup", "usesCleartextTraffic"):
    default = "true" if name in ("allowBackup", "usesCleartextTraffic") else "false"
    if application.get(android + name, default) != "false":
        sys.exit(f"Store package enables {name}")
for child in manifest:
    if child.tag.startswith("uses-permission"):
        sys.exit(f"Store privacy review required for {child.get(android + 'name')}")
print("Store manifest passed for app.dazibao", manifest.get(android + "versionName"), "with no permissions")
