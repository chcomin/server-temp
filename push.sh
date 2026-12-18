#!/bin/bash
# Send the room-temperature proxy (IT87952E temp3) to ThingSpeak field1.
set -eu
source "$HOME/.config/server-temp/env"   # provides THINGSPEAK_WRITE_KEY

hw=""
for d in /sys/class/hwmon/hwmon*; do
    [[ $(cat "$d/name") == it87952* ]] && hw=$d && break
done
[[ -n $hw ]] || { echo "it87952 sensor not found (is the it87 module loaded?)" >&2; exit 1; }

temp=$(awk '{printf "%.1f", $1/1000}' "$hw/temp3_input")
entry=$(curl -fsS -m 20 https://api.thingspeak.com/update \
    -d "api_key=$THINGSPEAK_WRITE_KEY" -d "field1=$temp")
# ThingSpeak answers 0 when it rejects an update (bad key, rate limit)
[[ $entry != 0 ]] || { echo "ThingSpeak rejected update (temp=$temp)" >&2; exit 1; }
