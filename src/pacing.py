"""Human-readable pacing between pipeline actions (configurable via .env)."""
import os
import random
import time


def wait_between_actions(stage: str) -> float:
    """Wait a random number of seconds; set PIPELINE_WAIT_MIN/MAX to tune it."""
    try:
        low = max(0.0, float(os.getenv("PIPELINE_WAIT_MIN", "10")))
        high = max(low, float(os.getenv("PIPELINE_WAIT_MAX", "20")))
    except ValueError:
        low, high = 10.0, 20.0
    delay = random.uniform(low, high)
    if delay > 0:
        print(f"[wait] {stage}: {delay:.1f}s")
        time.sleep(delay)
    return delay
