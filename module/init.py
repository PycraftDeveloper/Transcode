#!/usr/bin/env python

import subprocess
import utility

utility.clear()

utility.print("Installing dependencies...")
subprocess.check_call(["pip", "install", "-r", "/NAS/TrueNAS_Applications/Transcode/module/requirements.txt"])

utility.print("Starting WebServer...")
web_proc = subprocess.Popen(
    ["uvicorn", "transcode_web:app", "--host", "0.0.0.0", "--port", "21000"],
    cwd="/NAS/TrueNAS_Applications/Transcode/module")

utility.print("Starting Transcoder...")
transcoder_proc = subprocess.Popen(
    ["python", "main.py"],
    cwd="/NAS/TrueNAS_Applications/Transcode/module")

utility.print("Server and Transcoder are running...")
# Optionally, wait for both to exit (blocking)
web_proc.wait()
transcoder_proc.wait()

utility.print("Stopped...")