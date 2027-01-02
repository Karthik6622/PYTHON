"""Which recordings make up each published video (lessons 5-14)."""

from course import LESSONS


def video(parts, title, thumb, third=None):
    return dict(parts=parts, title=title, thumb_from=parts[0], thumb=thumb)


VIDEOS = {
    5: video([5], LESSONS[5]["title"], LESSONS[5]["thumb"]),
    6: video([6], LESSONS[6]["title"].replace("#6", "#6"), LESSONS[6]["thumb"]),
    7: video([7], LESSONS[7]["title"], LESSONS[7]["thumb"]),
    8: video([8, 9], "Playwright Browser, Context, Page, Navigation and Every Locator Explained (Course #8)",
             ("PLAYWRIGHT", "LOCATORS", "+ Navigation", "browser, context, page")),
    9: video([10, 11], "Playwright Actions, Assertions, Forms, Dropdowns, Upload and Download (Course #9)",
             ("PLAYWRIGHT", "ACTIONS", "+ Forms", "assertions, upload")),
    10: video([12, 14], "Playwright Tables, iFrames, Popups, Drag and Drop, and Debugging (Course #10)",
              ("PLAYWRIGHT", "TRICKY UI", "+ Debugging", "frames, popups, traces")),
    11: video([13, 19], "Playwright Hooks, Config, Retries, Reports and GitHub Actions CI (Course #11)",
              ("PLAYWRIGHT", "TEST RUNNER", "+ CI/CD", "hooks, retries, reports")),
    12: video([15, 16], "Playwright API Testing, Mocking, Login Once and Custom Fixtures (Course #12)",
              ("PLAYWRIGHT", "API TESTING", "+ Fixtures", "mocking, storageState")),
    13: video([17, 18, 20], "Mobile, Visual, Accessibility, Page Object Model, Codegen and Git (Course #13)",
              ("PLAYWRIGHT", "FRAMEWORK", "Page Objects", "mobile, visual, Git")),
    14: video([21], "Agentic Test Automation: Real Website with Playwright MCP, VS Code and Copilot (Course #14 Final)",
              ("AGENTIC", "PLAYWRIGHT", "MCP + Copilot", "real project")),
}


def build(number):
    """One spec for the video: intro of the first part, every part's steps (with a short slide bridge), combined recap."""
    info = VIDEOS[number]
    parts = [LESSONS[p] for p in info["parts"]]
    steps = []
    for position, (part, spec) in enumerate(zip(info["parts"], parts)):
        if position:
            title = spec["intro"][0][1].replace("\n", " ")
            bridge = ("title", spec["intro"][0][1], [(f"Nice, that's the first part done. Now let's move on to the next part of this lesson. {title}.", None)])
            steps.append(dict(do="slides", deck=[bridge] + spec["intro"][1:], say=""))
        steps += [dict(step, key=(part, i)) for i, step in enumerate(spec["steps"])]
    recap = []
    for spec in parts[:-1]:
        recap += [item for item in spec["outro"][0][2][1:-1]]
    last = parts[-1]["outro"]
    first_bullets = last[0][2]
    outro = [("bullets", "What you learned", [first_bullets[0]] + recap + first_bullets[1:])] + last[1:]
    merged = {k: [item for spec in parts for item in spec.get(k, [])] for k in ("steps",)}
    del merged
    return dict(number=number, parts=info["parts"], title=info["title"], thumb=info["thumb"], thumb_code=parts[0]["thumb_code"],
                about=" ".join(spec["about"] for spec in parts), tags=", ".join(dict.fromkeys(t.strip() for spec in parts for t in spec["tags"].split(","))),
                intro=parts[0]["intro"], steps=steps, outro=outro)
