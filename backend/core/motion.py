"""Shared time model for stop-to-stop motion and nominal yaw."""

import math

NOMINAL_YAW_RATE_DPS = 60.


def rest_to_rest_time(distance, speed, acceleration):
    if distance >= speed * speed / acceleration:
        return distance / speed + speed / acceleration
    return 2 * math.sqrt(distance / acceleration)
