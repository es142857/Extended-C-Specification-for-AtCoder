import datetime
import math
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
mode = sys.argv[2]

if mode == "start":
    with path.open("a", encoding="utf-8") as file:
        file.write("# record\n")
elif mode == "append":
    timestamp, command, verdict = sys.argv[3:]
    date = datetime.datetime.fromtimestamp(int(timestamp))
    command = command.replace("\n", r"\n")
    line = f"{date:%Y/%m/%d} {date:%H:%M:%S} {command}"
    if verdict:
        line += f" {verdict}"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_APPEND)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(line + "\n")
    except FileNotFoundError:
        pass
elif mode == "show":
    try:
        hours = float(sys.argv[3]) if len(sys.argv) == 4 else None
        if len(sys.argv) > 4 or (hours is not None and (not math.isfinite(hours) or hours < 0)):
            raise ValueError
    except ValueError:
        sys.exit("Usage: log [hours]")
    if not path.exists():
        sys.exit("Recording is not active.")
    lines = path.read_text(encoding="utf-8").splitlines()
    if hours is None:
        # Existing recordings without session markers start at the first line.
        last_record = max((i for i, line in enumerate(lines) if line == "# record"),
                          default=-1)
        lines = lines[last_record + 1:]
    cutoff = None if hours is None else datetime.datetime.now().timestamp() - hours * 3600
    for line in lines:
        if line == "# record":
            continue
        date, time, command = line.split(" ", 2)
        if cutoff is None or datetime.datetime.strptime(
                f"{date} {time}", "%Y/%m/%d %H:%M:%S").timestamp() >= cutoff:
            print(f"{time.zfill(8)} {command}")
