"""Generates (and caches) all narration before any video is rendered."""

import asyncio

import voice
from script_a import LESSON1, LESSON2
from script_b import LESSON3, LESSON4


async def main():
    for spec in (LESSON1, LESSON2, LESSON3, LESSON4):
        texts = [t for deck in (spec["intro"], spec["outro"]) for _, _, steps in deck for t, _ in steps]
        await voice.batch(texts + list(spec.get("practical", {}).values()))
        print("voice ready for lesson", spec["number"], flush=True)


asyncio.run(main())
