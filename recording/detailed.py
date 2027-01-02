"""Detailed versions of video 33 (trace, screenshots, video) and video 45 (CI/CD)."""

from content import edit, new, note, run, show, type_
from content_more_a import IMPORT, SLOW, close, window


def web(say, source, chapter=None, card=None):
    return dict(do="web_open", say=say, source=source, login=False, card=card, chapter=chapter)


def tour(say, text, card=None):
    return dict(do="web_click", say=say, text=text, card=card, chapter=None)


def step(do, say, card=None, chapter=None, **more):
    return dict(do=do, say=say, card=card, chapter=chapter, **more)


NOPEN = "$env:PLAYWRIGHT_HTML_OPEN='never'; "
LOGIN = ("  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n"
         "  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n")
FAILING = "await expect(page.locator('.shopping_cart_badge')).toHaveText('2');"
RIGHT = "await expect(page.locator('.shopping_cart_badge')).toHaveText('1');"
TRACE = "(Get-ChildItem test-results -Recurse -Filter trace.zip | Where-Object FullName -match 'cart')[0].FullName"
REPORT = "npx playwright show-report --port 9323"


def evidence_run(say, command, expect, card=None, chapter=None):
    return run(say, command, expect, card, chapter)


TRACE_STEPS = [
    new("Let's build a small journey to collect evidence from. I create trace dot spec dot T S inside the tests folder.", "tests/trace.spec.ts", chapter="The test we will investigate"),
    type_("The test logs in to the practice shop, adds the first product, and checks that the cart shows one.",
          IMPORT + "\n\ntest('add to cart', async ({ page }) => {\n" + LOGIN + "  await page.getByRole('button', { name: 'Add to cart' }).first().click();\n  " + RIGHT + "\n});"),
    run("Run it once, normally, so we know it works.", "npx playwright test trace.spec.ts --project=chromium --reporter=list", "1 passed"),
    note("It passed. But a passing line tells us very little. Which elements were used, how long did each step take, and what did the page look like? Screenshots, videos and traces answer that.", [["evidence", "what really happened"]]),
    type_("First, screenshots. A page screenshot captures what is visible. Full page captures the whole page, including the part you would scroll to. And a locator can take a picture of one element only.",
          "\n\ntest('take screenshots', async ({ page }) => {\n" + LOGIN + "  await page.screenshot({ path: 'shots/viewport.png' });\n  await page.screenshot({ path: 'shots/whole-page.png', fullPage: true });\n  await page.locator('.inventory_item').first().screenshot({ path: 'shots/one-product.png' });\n});",
          [["screenshot()", "visible area"], ["fullPage: true", "the whole page"], ["locator.screenshot()", "one element"]], "Screenshots"),
    run("Run only the screenshot test, using dash g and its name.", "npx playwright test trace.spec.ts --project=chromium --reporter=list -g 'take screenshots'", "1 passed"),
    step("view", "Open the first picture from the shots folder. This is exactly what the browser showed.", [["shots/viewport.png", "visible area"]], name="viewport.png"),
    step("view", "Now the full page picture. It is taller, because it includes everything you would reach by scrolling.", [["whole-page.png", "entire page"]], name="whole-page.png"),
    step("view", "And the element picture contains one product card only. Use this when you report a broken component.", [["one-product.png", "one element"]], name="one-product.png"),
    show("You rarely want to add screenshot lines to every test. The config can collect evidence automatically. Here is the use block, with the trace setting.", "playwright.config.ts", "trace:", 1, [["use", "settings for every test"]], "Configure automatically"),
    edit("For this demonstration I turn all three on: trace, screenshot and video.", "trace:", "trace: 'on', screenshot: 'on', video: 'on',"),
    note("In a real project you would not keep everything, because it fills the disk and slows the run. The usual choice is trace on first retry, screenshot only on failure, and video retain on failure.",
         [["trace", "on-first-retry"], ["screenshot", "only-on-failure"], ["video", "retain-on-failure"]]),
    run("A script in package dot json saves typing. N P M package set adds one, called test evidence.", "npm pkg set \"scripts.test:evidence=playwright test --project=chromium --reporter=list,html\"; Get-Content package.json", "test:evidence", [["scripts", "shortcuts for commands"]], "package.json script"),
    run("Now run the script. N P M run, then the script name. Everything after the two dashes is passed on to Playwright.", NOPEN + "npm run test:evidence -- trace.spec.ts", "2 passed", [["npm run", "run a script"], ["--", "extra arguments"]]),
    run("Let's list what was produced. For each test there is a trace zip, a screenshot and a video.", "Get-ChildItem test-results -Recurse -File | ForEach-Object { $_.FullName.Replace($PWD.Path,'.') }", "trace.zip", [["trace.zip", "the trace"], ["video.webm", "the video"], ["*.png", "screenshot"]], "What was produced"),
    window("Now the Trace Viewer. The command is show trace, followed by the path of a trace zip. Here PowerShell finds the file for the cart test.",
           "npx playwright show-trace " + TRACE, r".*Trace Viewer.*", 12, [["show-trace", "open a trace"]], "Open the Trace Viewer"),
    close("A window opens with the whole test replayed. To look at each part closely, I will now open the same viewer in a browser."),
    step("serve", "With the port option, the viewer runs as a small local web page.", [["--port 9400", "view in a browser"]], command="npx playwright show-trace --port 9400 " + TRACE),
    web("Here is the Trace Viewer. At the top is the timeline, with small pictures of the page over time. On the left is the list of actions. In the middle is the page snapshot. At the bottom are the detail tabs.",
        {"url": "http://localhost:9400"}, "Trace Viewer tour", [["top", "timeline"], ["left", "actions"], ["middle", "snapshot"], ["bottom", "details"]]),
    tour("I click the fill action in the list. The middle shows the page at that moment, and the element that was used is highlighted.", "Fill", [["actions list", "every step, with time"]]),
    tour("Before shows the page just before the action.", "Before", [["Before", "just before"]]),
    tour("After shows the page once the action finished. Comparing the two tells you what the action changed.", "After", [["After", "just after"]]),
    tour("Action shows the moment of the action itself, with a red dot where the click or typing happened.", "Action", [["Action", "where it acted"]]),
    tour("Now I choose a click action, to inspect its details.", "Click"),
    tour("The Call tab shows the locator, the parameters and the duration of this action.", "Call", [["Call", "locator and time"]]),
    tour("The Log tab shows how Playwright waited: finding the element, checking it is visible, enabled and stable, then clicking. This is where you learn why something timed out.", "Log", [["Log", "auto waiting, step by step"]]),
    tour("The Source tab shows the exact line of your test for the selected action.", "Source", [["Source", "your code line"]]),
    tour("Console shows messages and errors printed by the web page.", "Console", [["Console", "page messages"]]),
    tour("Network lists every request the page made, with status codes. A failing A P I call is found here.", "Network", [["Network", "requests and status"]]),
    tour("Errors lists test failures. It is empty here, because this run passed.", "Errors", [["Errors", "why it failed"]]),
    tour("Metadata shows the browser, the screen size and the times.", "Metadata", [["Metadata", "environment"]]),
    step("web_close", "That is the Trace Viewer. Next, the H T M L report, which keeps traces, screenshots and videos together."),
    step("serve", "Show report starts a local page for the last run.", [["show-report", "open the HTML report"]], command=REPORT),
    web("The report lists every test with its result and time.", {"url": "http://localhost:9323"}, "Screenshots and video in the report"),
    tour("I open the cart test.", "add to cart"),
    step("web_scroll", "Scroll down. Under the steps you find the screenshot, then the video, which you can play, and the trace, which you can open.",
         [["attachments", "screenshot, video, trace"]], amount=900),
    step("web_close", "Videos are also plain files called video dot web m, inside the test results folder. Double click one to play it."),
    show("Now the real use of all this, a failure. Back in our test, this is the cart check.", "tests/trace.spec.ts", RIGHT, 1),
    edit("I expect two items in the cart, although we add only one.", RIGHT, FAILING),
    run("Run the cart test. It fails.", NOPEN + "npm run test:evidence -- trace.spec.ts -g 'add to cart'", "1 failed", [["1 failed", "now we investigate"]], "Investigate a failure"),
    step("serve", "Open the report for this failed run.", command=REPORT),
    web("The failed test is marked in red.", {"url": "http://localhost:9323"}),
    tour("Open it.", "add to cart"),
    step("web_scroll", "The error says expected two, received one, and points to the line. The screenshot shows the cart badge with one. So the application is right, and our expectation is wrong.",
         [["Expected 2", "Received 1"]], amount=600),
    step("web_close", "Read, look at the evidence, and only then change the code."),
    edit("Correct the expected value.", FAILING, RIGHT),
    run("Run again. It passes.", NOPEN + "npm run test:evidence -- trace.spec.ts -g 'add to cart'", "1 passed"),
]

WORKFLOW = [
    type_("A workflow is a YAML file. The first part is its name, and when it runs: on every push and every pull request.",
          "# When should the pipeline run?\nname: Playwright Tests\non: [push, pull_request]\n", [["name", "shown on GitHub"], ["on", "the trigger"]], "Triggers"),
    type_("A workflow has jobs. This job is called test. Runs on chooses the machine, a fresh Linux server. The timeout stops a stuck run.",
          "\n# What machine does the work?\njobs:\n  test:\n    runs-on: ubuntu-latest\n    timeout-minutes: 30\n", [["jobs", "units of work"], ["runs-on", "the machine"]], "Job and runner"),
    type_("Steps run in order. First download our code, then install Node.", "    steps:\n      - uses: actions/checkout@v4          # get the code\n      - uses: actions/setup-node@v4        # install Node.js\n        with:\n          node-version: lts/*\n",
          [["uses", "a ready made step"]], "Steps"),
    type_("Then the same commands you run on your own computer. Install dependencies, install the browsers with their system libraries, and run the tests.",
          "      - run: npm ci                        # exact versions from the lock file\n      - run: npx playwright install --with-deps\n      - run: npx playwright test\n", [["run", "a command"], ["--with-deps", "Linux libraries too"]]),
    type_("Last, upload the report. The condition means, even when the tests failed, because that is when you need it.",
          "      - uses: actions/upload-artifact@v4   # keep the report\n        if: ${{ !cancelled() }}\n        with:\n          name: playwright-report\n          path: playwright-report/\n",
          [["if: !cancelled()", "also after failure"], ["artifact", "a saved file"]], "Keep the report"),
]

CI_STEPS = [
    new("A pipeline needs something to run. I create ci dot spec dot T S with two checks on the practice shop.", "tests/ci.spec.ts", chapter="The tests the pipeline will run"),
    type_("The first test checks the login page. The second logs in. The password comes from an environment variable, and falls back to the public demo value.",
          IMPORT + "\n\nconst password = process.env.SHOP_PASSWORD ?? 'secret_sauce';\n\ntest('login page is shown', async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n  await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();\n});\n\n"
          "test('customer can log in', async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill(password);\n  await page.getByRole('button', { name: 'Login' }).click();\n  await expect(page).toHaveURL(/inventory/);\n});"),
    run("Always make tests pass on your own machine first.", "npx playwright test ci.spec.ts --project=chromium --reporter=list", "2 passed"),
    run("A pipeline starts on an empty machine, so its first command is N P M C I. It deletes node modules and installs exactly what the lock file says.", "npm ci", "added", [["npm ci", "clean, exact install"]], "Rehearse the pipeline steps"),
    run("Next it installs the browser. On this machine it is already there, so the command finishes quietly.", "npx playwright install chromium; echo 'browser ready'", "browser ready", [["install", "download browsers"]]),
    show("Pipelines set a variable called C I. Look at our config. With C I, a failed test is retried twice, one worker is used, and test dot only is forbidden.", "playwright.config.ts", "forbidOnly:", 4, [["process.env.CI", "true on build servers"]]),
    run("We can imitate a pipeline by setting C I ourselves. Notice it now uses one worker.", "$env:CI='true'; npx playwright test ci.spec.ts --project=chromium --reporter=list; Remove-Item Env:CI", "using 1 worker", [["$env:CI", "behave like a server"]]),
    run("Now create the folder that GitHub reads workflows from. The name must be exactly dot github, then workflows.", "mkdir .github/workflows", "workflows", [[".github/workflows", "GitHub reads this"]], "Write the workflow"),
    new("Inside it, create playwright dot y m l.", ".github/workflows/playwright.yml"),
    *WORKFLOW,
    note("When you commit this file and push it, GitHub shows the run under the Actions tab of your repository. Each step gets a green tick or a red cross, and the report appears at the bottom under artifacts.",
         [["git push", "starts the workflow"], ["Actions tab", "see the run"], ["Artifacts", "download the report"]]),
    show("Let's rehearse a red pipeline. Open the test file again, at the address check.", "tests/ci.spec.ts", "toHaveURL", 1),
    edit("I break this check on purpose.", "toHaveURL", "await expect(page).toHaveURL(/dashboard/);"),
    run("Run as the pipeline would, with C I set, the H T M L report, and traces kept on failure. It retries twice, then fails.",
        "$env:CI='true'; " + NOPEN + "npx playwright test ci.spec.ts --project=chromium --reporter=list,html --trace retain-on-failure; Remove-Item Env:CI", "1 failed", [["retry #2", "two more tries"], ["1 failed", "the job turns red"]], "A failing run"),
    step("serve", "Download the report from the run, or open it locally, with show report.", command=REPORT),
    web("This is the report the pipeline would upload.", {"url": "http://localhost:9323"}, "Debug the failed run"),
    tour("Open the failed test.", "customer can log in"),
    step("web_scroll", "Expected the address to match dashboard. Received the inventory address. Each retry is a separate tab, and each has its trace.", [["Expected", "dashboard"], ["Received", "inventory.html"]], amount=700),
    step("web_close", "The application went to the right page. Our expectation was wrong."),
    edit("Fix the expected address.", "toHaveURL(/dashboard/)", "await expect(page).toHaveURL(/inventory/);"),
    run("Run again as the pipeline would. Green. On GitHub you would now commit and push, and the new run would pass.",
        "$env:CI='true'; npx playwright test ci.spec.ts --project=chromium --reporter=list; Remove-Item Env:CI", "2 passed", None, "Successful rerun"),
    run("Large suites are split into shards. Shard one of two writes a blob report, which is a raw result file. We move it to a common folder.",
        "mkdir all-blobs; npx playwright test ci.spec.ts --project=chromium --shard=1/2 --reporter=blob; Move-Item blob-report/* all-blobs; dir all-blobs", ".zip", [["--shard=1/2", "first half"], ["blob", "raw results"]], "Sharding and merged report"),
    run("Shard two does the other half.", "npx playwright test ci.spec.ts --project=chromium --shard=2/2 --reporter=blob; Move-Item blob-report/* all-blobs -Force; dir all-blobs", ".zip", [["--shard=2/2", "second half"]]),
    run("Merge reports turns all the pieces into one H T M L report.", NOPEN + "npx playwright merge-reports --reporter html ./all-blobs; dir playwright-report", "index.html", [["merge-reports", "combine shards"]]),
    run("Secrets. Never write real passwords in code or in the workflow. Our test reads SHOP PASSWORD. Here we set a wrong one from outside, and the login test fails, which proves where the value comes from.",
        "$env:SHOP_PASSWORD='wrong'; npx playwright test ci.spec.ts --project=chromium --reporter=list; Remove-Item Env:SHOP_PASSWORD", "1 failed", [["environment variable", "value from outside"]], "Secrets"),
    show("On GitHub you store the value under Settings, Secrets and variables, Actions, and give it to the job like this line.", "tests/ci.spec.ts", "process.env.SHOP_PASSWORD", 1, [["secrets.SHOP_PASSWORD", "in the workflow"]]),
    new("Finally Docker. A container carries the browsers and libraries with it, so every machine behaves the same. I create a Dockerfile.", "Dockerfile", chapter="Docker"),
    type_("Start from Microsoft's Playwright image. The version must match your project, so we pass it in when building. Then copy the project, install, and set the command to run the tests.",
          "# The version must match: npx playwright --version\nARG PW_VERSION\nFROM mcr.microsoft.com/playwright:v${PW_VERSION}-noble\nWORKDIR /app\nCOPY package*.json ./\nRUN npm ci\nCOPY . .\nCMD [\"npx\", \"playwright\", \"test\"]",
          [["FROM", "base image"], ["COPY", "add files"], ["CMD", "what runs"]]),
    run("Ask for your version, and use that number when you build.", "npx playwright --version", "Version", [["--version", "match the image"]]),
    note("You would then run docker build with the build argument PW VERSION set to that number, and docker run on the image. Docker Desktop is needed for that. This recording machine cannot run Linux containers, so we have not executed it here.",
         [["docker build", "create the image"], ["docker run", "run the tests"]]),
]

SECTIONS = {
    33: dict(
        intro=[("title", "Trace Viewer,\nscreenshots and video", [("Welcome! A test failed last night on a server, and you were not watching. How do you find out what happened? Today you learn to collect evidence, and to read it.", "Find out what happened in a test you did not watch")]),
               ("bullets", "Three kinds of evidence", [("A screenshot is a picture of one moment. It is quick to look at and easy to attach to a bug report.", "Screenshot"),
                                                       ("A video records the whole test run. It shows movement and timing, but you cannot inspect elements in it.", "Video"),
                                                       ("A trace records every action with page snapshots, the log, the network and the console. It is the most powerful tool for debugging.", "Trace"),
                                                       ("Testers use these every day to explain a failure to developers without repeating it by hand.", "Used in real work")])],
        steps=TRACE_STEPS,
        recap=["Screenshots capture a page, the full page or one element.", "The config can keep traces, screenshots and videos automatically.", "The Trace Viewer shows actions, snapshots, log, source and network.", "The HTML report keeps all evidence together."],
        practice="Break a locator on purpose, run with trace on, and find the reason in the Log tab."),
    45: dict(
        intro=[("title", "CI/CD with GitHub Actions\nand Docker", [("Welcome! Tests that run only on your laptop protect only you. Today we prepare them to run automatically on every change.", "Run your tests automatically on every change")]),
               ("bullets", "Words you need", [("Continuous integration means a server builds and tests the project every time someone changes it.", "Continuous integration"),
                                              ("A workflow is a YAML file that lists when to run and which steps to execute.", "Workflow"),
                                              ("A runner is the fresh machine that executes the steps. It has none of your files or settings.", "Runner"),
                                              ("An artifact is a file the run keeps, such as the test report.", "Artifact"),
                                              ("Teams use this so that a broken change is noticed in minutes, not after release.", "Used in real work")])],
        steps=CI_STEPS,
        recap=["A pipeline installs with npm ci, installs browsers and runs the tests.", "CI changes retries and workers.", "Upload the report even when tests fail.", "Shards split the run and merge-reports joins the results.", "Secrets come from the environment, never from code."],
        practice="Push the workflow to your own GitHub repository and read the run."),
}
