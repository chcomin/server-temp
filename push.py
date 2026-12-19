#!/usr/bin/python3
"""Send the room-temperature proxy (IT87952E temp3) to ThingSpeak field1.

Every reading is first appended to a local queue with the time it was taken.
The whole queue is then uploaded with ThingSpeak's bulk API and cleared, so
readings taken while the connection is down are sent, with their original
times, once it comes back.
"""
import fcntl
import glob
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

CHANNEL_ID = "3624599"
BULK_URL = f"https://api.thingspeak.com/channels/{CHANNEL_ID}/bulk_update.json"
ENV_FILE = os.path.expanduser("~/.config/server-temp/env")
STATE_DIR = os.path.expanduser("~/.local/state/server-temp")
QUEUE = os.path.join(STATE_DIR, "queue.csv")
CHUNK = 960            # bulk-update limit per request on free accounts
CHUNK_INTERVAL = 16    # free accounts may bulk-update once every 15 s


def read_key():
    with open(ENV_FILE) as f:
        for line in f:
            name, _, value = line.strip().partition("=")
            if name == "THINGSPEAK_WRITE_KEY":
                return value
    sys.exit(f"THINGSPEAK_WRITE_KEY missing from {ENV_FILE}")


def read_temp():
    for d in glob.glob("/sys/class/hwmon/hwmon*"):
        with open(f"{d}/name") as f:
            if f.read().startswith("it87952"):
                with open(f"{d}/temp3_input") as t:
                    return int(t.read()) / 1000
    sys.exit("it87952 sensor not found (is the it87 module loaded?)")


def upload(key, rows):
    updates = [{"created_at": ts, "field1": value} for ts, value in rows]
    body = json.dumps({"write_api_key": key, "updates": updates}).encode()
    req = urllib.request.Request(BULK_URL, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as res:
        if not json.load(res).get("success"):
            raise RuntimeError("ThingSpeak rejected the update")


def locked(name, block=True):
    """Take an exclusive lock on STATE_DIR/name; None if busy and not blocking."""
    f = open(os.path.join(STATE_DIR, name), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
    except BlockingIOError:
        f.close()
        return None
    return f


def main():
    os.makedirs(STATE_DIR, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    temp = read_temp()
    with locked("queue.lock"):
        with open(QUEUE, "a") as q:
            q.write(f"{now},{temp:.1f}\n")

    # Only one uploader at a time: a long backlog can outlast the cron minute.
    # If one is running, it or the next run will send the reading just queued.
    uploader = locked("upload.lock", block=False)
    if uploader is None:
        return
    with open(QUEUE) as q:
        rows = [line.strip().split(",") for line in q if line.strip()]

    key = read_key()
    sent = 0
    try:
        for i in range(0, len(rows), CHUNK):
            if i:
                time.sleep(CHUNK_INTERVAL)
            upload(key, rows[i:i + CHUNK])
            sent = i + len(rows[i:i + CHUNK])
    except Exception as e:
        print(f"{now} upload failed, {len(rows) - sent} readings queued: {e}", file=sys.stderr)
    finally:
        # Drop what was sent, keeping anything appended by a concurrent run.
        if sent:
            with locked("queue.lock"):
                with open(QUEUE) as q:
                    remaining = q.readlines()[sent:]
                with open(QUEUE + ".tmp", "w") as q:
                    q.writelines(remaining)
                os.replace(QUEUE + ".tmp", QUEUE)


if __name__ == "__main__":
    main()
