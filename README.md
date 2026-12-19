# server-temp

Live server room temperature. The server sends its reading to a
[ThingSpeak](https://thingspeak.mathworks.com) channel once a minute, and
`index.html` (served by GitHub Pages) shows the latest reading and its history.

The sensor is the motherboard's IT87952E `temp3` input, which sits in the
intake airflow. It reads several degrees above room temperature: about 4 °C
at idle, more under heavy load. If no reading has arrived for 3 minutes, the
page says so.

## Setup on the server

`push.py` reads the sensor and uploads it. It needs the `it87` driver loaded
and the channel's Write API Key in `~/.config/server-temp/env`:

    THINGSPEAK_WRITE_KEY=...

It runs every minute from cron:

    * * * * * $HOME/server_temp/push.py >> $HOME/.cache/server-temp-errors.log 2>&1

Readings are queued in `~/.local/state/server-temp/queue.csv` until they are
uploaded, so readings taken while the connection is down are sent with their
original times once it returns.
