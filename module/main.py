# type: ignore

import os
import time
import threading
import subprocess
import sys
from queue import Queue
import json

sys.path.insert(0, "/NAS/TrueNAS_Applications/core")

import utility
import photoprism_auto_import

# Configuration
EXTENSIONS = (".mp4", ".mkv", ".avi", ".mov", ".flv")
DIRECTORY_PATHS = ["/NAS/TrueNAS_Applications/Transcode/Photoprism", "/NAS/TrueNAS_Applications/Transcode/ManualUploads"]

CHECK_INTERVAL = 10      # seconds between size checks
STABLE_CHECKS = 3        # number of consecutive checks required to consider file stable
SCAN_INTERVAL = 30       # seconds between directory scans
WORKER_COUNT = 2         # number of simultaneous ffmpeg processes

file_queue = Queue()
seen_files = set()
lock = threading.Lock()

# ----------------------------
# Utility functions
# ----------------------------

def is_transcoded(filename):
    """Check if file already transcoded (space before extension)."""
    return filename.lower().endswith(" .mp4")


def can_open_file(filepath):
    """Check if file is not in use / still being copied."""
    try:
        fd = os.open(filepath, os.O_RDWR | os.O_EXCL)
        os.close(fd)
        return True
    except OSError:
        return False


def wait_until_stable(filepath):
    """
    Wait until file size stops changing and file is not in use.
    """
    last_size = -1
    stable_count = 0

    utility.print(f"Waiting for stable file: {filepath}")

    while True:
        try:
            current_size = os.path.getsize(filepath)

            # Check if file can be opened exclusively
            if not can_open_file(filepath):
                stable_count = 0
                last_size = current_size
                time.sleep(CHECK_INTERVAL)
                continue

            # Compare with last size
            if current_size == last_size:
                stable_count += 1
                if stable_count >= STABLE_CHECKS:
                    utility.print(f"File stable: {filepath}")
                    return True
            else:
                stable_count = 0

            last_size = current_size
            time.sleep(CHECK_INTERVAL)

        except FileNotFoundError:
            utility.print(f"File disappeared during wait: {filepath}")
            return False

# ----------------------------
# Transcoding functions
# ----------------------------

def build_output_path(video):
    split_video_path = video.split(os.sep)

    if "/TrueNAS_Applications/Transcode/Photoprism/" in video:
        out = "/NAS/TrueNAS_Applications/Photoprism/imports/"
        name = os.path.splitext(split_video_path[-1])[0]
        name = f"{name} .mp4"
        return out + name, True
    else:
        path = os.sep.join(split_video_path[:-1])
        name = os.path.splitext(split_video_path[-1])[0]
        name = f"{name} .mp4"
        return os.path.join(path, name), False

def get_video_dimensions(video):
    result = subprocess.check_output([
        "/usr/local/ffmpeg-nvidia/bin/ffprobe",
        "-v", "quiet",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json",
        video
    ])

    info = json.loads(result)
    stream = info["streams"][0]

    return stream["width"], stream["height"]

def npp_scale(width, height, max_w=1280, max_h=720):
    aspect = width / height

    # Already within target size: don't upscale
    if width <= max_w and height <= max_h:
        return f"{width - width % 2}:{height - height % 2}"

    if aspect > max_w / max_h:
        new_w = max_w
        new_h = int(new_w / aspect)
    else:
        new_h = max_h
        new_w = int(new_h * aspect)

    # Ensure even dimensions for H.264
    new_w -= new_w % 2
    new_h -= new_h % 2

    return f"{new_w}:{new_h}"

def transcode(video):
    out, pprism = build_output_path(video)

    try:
        utility.print(f"Transcoding: {video}")

        source_width, source_height = get_video_dimensions(video)

        scale = npp_scale(source_width, source_height)

        subprocess.check_call([
            "/usr/local/ffmpeg-nvidia/bin/ffmpeg",
            "-y",

            "-i", video,

            "-map", "0:v:0",
            "-map", "0:a:0?",
            "-sn",
            "-dn",

            # GPU scaling
            "-vf", f"scale={scale}:flags=lanczos",

            # NVIDIA encoder - quality/size balance
            "-c:v", "h264_nvenc",
            "-preset", "slow",
            "-profile:v", "high",
            "-level", "4.1",
            "-pix_fmt", "yuv420p",
            "-rc", "vbr",
            "-cq", "31",
            "-b:v", "3M",
            "-maxrate", "5M",
            "-bufsize", "10M",
            "-rc-lookahead", "32",
            "-bf", "4",
            "-spatial_aq", "1",
            "-aq-strength", "8",

            "-c:a", "aac",
            "-b:a", "128k",
            "-ac", "2",
            "-ar", "48000",

            "-movflags", "+faststart",

            out
        ])

        try:
            os.remove(video)
        except Exception:
            pass

        if pprism:
            photoprism_auto_import.trigger_import()

    except subprocess.CalledProcessError as e:
        utility.print(f"Transcoding failed: {video} : {e}")
        try:
            os.remove(out)
        except Exception:
            pass

        with lock:
            seen_files.discard(video)

# ----------------------------
# Worker
# ----------------------------

def worker():
    while True:
        video = file_queue.get()
        try:
            utility.print(f"Worker processing: {video}")

            if not os.path.exists(video):
                utility.print(f"File disappeared: {video}")
                continue

            if wait_until_stable(video):
                transcode(video)

        except Exception as e:
            utility.print(f"Worker error: {e}")

        finally:
            with lock:
                seen_files.discard(video)
            file_queue.task_done()

# ----------------------------
# Directory scanning
# ----------------------------

def scan_directory():
    for dir_path in DIRECTORY_PATHS:
        for root, dirs, files in os.walk(dir_path):
            for file in files:
                path = os.path.join(root, file)

                if not file.lower().endswith(EXTENSIONS):
                    continue

                if is_transcoded(file):
                    continue

                with lock:
                    if path in seen_files:
                        continue
                    seen_files.add(path)

                utility.print(f"Detected new file: {path}")
                file_queue.put(path)

# ----------------------------
# Worker initialization
# ----------------------------

def start_workers():
    for _ in range(WORKER_COUNT):
        t = threading.Thread(target=worker, daemon=True)
        t.start()

# ----------------------------
# Main loop
# ----------------------------

def main():
    start_workers()
    while True:
        scan_directory()
        time.sleep(SCAN_INTERVAL)

if __name__ == "__main__":
    main()