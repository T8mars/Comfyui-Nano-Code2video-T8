"""Desktop application for Nano-Code2video T8."""

import os
import sys

VERSION = "1.3.6"


def startup_stage(stage):
    """Signal fixed startup milestones to the private Windows launcher."""
    if os.environ.get("NANOLIZE_BOOT") == "1" and sys.stdout is not None:
        try:
            print("NANO1:" + stage, flush=True)
        except (OSError, ValueError):
            pass
