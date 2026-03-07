import os
from .config import BROWSE_DIR, ATTACH_DIR


def setup_directories():
    os.makedirs(BROWSE_DIR, exist_ok=True)
    os.makedirs(ATTACH_DIR, exist_ok=True)


def format_time(seconds_str):
    if not seconds_str or seconds_str == "0":
        return "0m"
    try:
        sec = int(seconds_str)
        hours, remainder = divmod(sec, 3600)
        minutes, _ = divmod(remainder, 60)
        if hours > 0 and minutes > 0:
            return f"{hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h"
        else:
            return f"{minutes}m"
    except ValueError:
        return seconds_str
