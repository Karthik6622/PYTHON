"""Turns one planned video into the spec the renderer uses."""

from course import LESSONS

VIDEOS = LESSONS


def build(number):
    spec = LESSONS[number]
    steps = [dict(step, key=(number, i)) for i, step in enumerate(spec["steps"])]
    return dict(spec, number=number, parts=[number], steps=steps)
