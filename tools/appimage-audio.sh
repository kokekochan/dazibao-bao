#!/usr/bin/env bash
# Stage just the GStreamer modules that WebKit needs for the lesson.
# After packaging, test the actual image with host plug-ins excluded.
set -euo pipefail
export LC_ALL=C

if [[ $# != 2 || ! $1 =~ ^(stage|store|internal)$ ]]; then
  echo 'Use stage DIRECTORY, store FILE.AppImage or internal FILE.AppImage.' >&2
  exit 2
fi

if [[ $1 == stage ]]; then
  dest=$(realpath -m "$2")
  core=$(gst-inspect-1.0 coreelements | awk '$1 == "Filename" {print $2}')
  test -f "$core"
  plugins=$(dirname "$core")
  scanner="$(dirname "$plugins")/gstreamer1.0/gstreamer-1.0/gst-plugin-scanner"
  mkdir "$dest"
  mkdir "$dest/plugins" "$dest/helpers"
  modules=(
    app audioconvert audiofx audiomixer audioparsers audiorate audioresample
    audiotestsrc autodetect coreelements debugutilsbad deinterlace gio isomp4
    matroska ogg opus opusparse playback pulseaudio subenc subparse
    typefindfunctions videorate volume vorbis
  )
  # GStreamer 1.22 combined the video converters. WebKit probes video
  # support even when it opens an audio-only stream.
  if [[ -f $plugins/libgstvideoconvertscale.so ]]; then
    modules+=(videoconvertscale)
  else
    modules+=(videoconvert videoscale)
  fi
  for module in "${modules[@]}"; do
    install -m 644 "$plugins/libgst$module.so" "$dest/plugins/"
  done
  install -m 755 "$scanner" "$dest/helpers/"
  printf 'GSTREAMER_PLUGINS_DIR=%s/plugins\nGSTREAMER_HELPERS_DIR=%s/helpers\n' "$dest" "$dest"
  exit 0
fi

tools=$(dirname "$(realpath "$0")")
image=$(realpath "$2")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
(cd "$work" && "$image" --appimage-extract >/dev/null)
app="$work/squashfs-root"
python3 "$tools/check-$1-desktop.py" "$app"

# A complete audio directory alone cannot detect a silent AppImage.
export LD_LIBRARY_PATH="$app/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export GST_REGISTRY_1_0="$work/registry.bin"
export GST_PLUGIN_SYSTEM_PATH_1_0="$app/usr/lib/gstreamer-1.0"
export GST_PLUGIN_PATH_1_0="$GST_PLUGIN_SYSTEM_PATH_1_0"
export GST_PLUGIN_SCANNER_1_0="$app/usr/lib/gstreamer1.0/gstreamer-1.0/gst-plugin-scanner"
test -x "$GST_PLUGIN_SCANNER_1_0"
for element in appsink fakevideosink autoaudiosink pulsesink oggdemux opusparse opusdec; do
  gst-inspect-1.0 "$element" >/dev/null
done
gst-launch-1.0 -q filesrc location="$app/usr/lib/Dazibao/audio/q01.opus" \
  ! decodebin3 ! audioconvert ! audioresample ! fakesink
echo "Verified WebKit playback components and decoded the first $1 lesson."
