"""Voice for the one line added in editing: the browser question, explained over a pause on its real frame."""

import asyncio
import json
import pathlib

import edge_tts
import truststore

truststore.inject_into_ssl()
VOICE_DIR = pathlib.Path(__file__).parent / "work" / "voice"
TEXT = ("Let's pause here. The last question asks whether to install the Playwright browsers. The default is yes, and pressing Enter accepts it. "
        "Playwright then downloads its own copies of the browsers, including Chromium, Firefox and WebKit. This can take a few minutes.")


async def speak():
    words = []
    with open(VOICE_DIR / "p_browsers.mp3", "wb") as handle:
        async for chunk in edge_tts.Communicate(TEXT, "en-US-AndrewNeural", rate="-4%", boundary="WordBoundary").stream():
            if chunk["type"] == "audio":
                handle.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append((chunk["offset"] / 1e7, (chunk["offset"] + chunk["duration"]) / 1e7, chunk["text"]))
    return words


async def main():
    for attempt in range(20):
        try:
            words = await speak()
            if words:
                break
        except Exception as error:
            print("retry", attempt, error)
        await asyncio.sleep(3)
    else:
        raise SystemExit("no voice")
    (VOICE_DIR / "p_browsers.json").write_text(json.dumps({"text": TEXT, "words": words}), encoding="utf-8")
    print("seconds", words[-1][1])


asyncio.run(main())
