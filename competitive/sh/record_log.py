import datetime
import math
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
mode = sys.argv[2]

if mode == "append":
    timestamp, command, verdict = sys.argv[3:]
    date = datetime.datetime.fromtimestamp(int(timestamp))
    command = command.replace("\n", r"\n")
    line = f"{date:%Y/%m/%d} {date.hour}:{date:%M:%S} {command}"
    if verdict:
        line += f" -> {verdict}"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_APPEND)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(line + "\n")
    except FileNotFoundError:
        pass
elif mode == "show":
    try:
        hours = float(sys.argv[3]) if len(sys.argv) == 4 else 4
        if len(sys.argv) > 4 or not math.isfinite(hours) or hours < 0:
            raise ValueError
    except ValueError:
        sys.exit("Usage: log [hours]")
    if not path.exists():
        sys.exit("Recording is not active.")
    cutoff = datetime.datetime.now().timestamp() - hours * 3600
    for line in path.read_text(encoding="utf-8").splitlines():
        date, time, *_ = line.split(" ", 2)
        if datetime.datetime.strptime(f"{date} {time}", "%Y/%m/%d %H:%M:%S").timestamp() >= cutoff:
            print(line)
