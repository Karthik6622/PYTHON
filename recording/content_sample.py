"""Sample video in the new depth: browser, context and page only. Explain first, then type, then run."""

from content import edit, new, note, run, type_
from content_more_a import IMPORT, cmd, lesson


def watch(say, file, expect):
    step = run(say, cmd(file, " --headed --workers=1"), expect)  # one browser window at a time
    step["zoom"] = "screen"
    return step

lesson(22, "Playwright Browser, Context and Page Explained Step by Step (Course #14)",
       ("PLAYWRIGHT", "BROWSER", "Context + Page", "explained slowly"), ["browser", "  context", "    page"],
       "What browser, context and page are, why Playwright gives every test a fresh one, and how to prove it yourself with three small tests.",
       "playwright browser context page, browser context, playwright page, test isolation, playwright for beginners",
       "Browser, context\nand page",
       "Welcome back! Every Playwright test you'll ever write stands on three words. Browser, context, and page. Today we take only these three, slowly, and we prove each idea with code.",
       "Think of a building", [
           ("The browser is the whole building. It's the program itself, like Chrome.", "Browser: the program (the building)"),
           ("A context is one private flat inside that building. It has its own cookies, its own saved logins, and its own storage. Neighbours can't look in.", "Context: a private profile (a flat)"),
           ("A page is one room in that flat. In real words, one tab. This is where you click and type.", "Page: one tab (a room)"),
           ("Why does this matter to a tester? If one test logs in, the next test must not find itself already logged in. So Playwright gives every test a brand new context.", "Why: tests must not disturb each other"),
       ],
       (IMPORT + "\n\ntest('open a page', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  await expect(page).toHaveTitle(/Playwright/);\n});", [
           ("Read the whole test once before we type it.", ([], None)),
           ("Line one brings in two tools from Playwright. Test creates a test, and expect checks a result.", ([1], ("import", "bring in tools from a package"))),
           ("Line three gives the test a name in quotes. Async means this function will have to wait for things. Page, inside curly braces, asks Playwright for a ready tab.", ([3], ("async ({ page })", "give me a tab, and let me wait"))),
           ("Go to opens an address. Await means, don't move to the next line until this is done.", ([4], ("await", "wait until finished"))),
           ("The last line is the check. The page's title should contain the word Playwright.", ([5], ("expect(...)", "what must be true"))),
       ]),
       [
           new("Now let's build it. In the Explorer on the left, inside the tests folder, I create a file. I name it context dot spec dot T S. The word spec is important, because Playwright only runs files named like that.", "tests/context.spec.ts", chapter="Step 1: one page"),
           note("The file is empty, and you can see it on the left, inside tests. We'll fill it one small piece at a time.", [("*.spec.ts", "a test file")]),
           type_("First, the import line. The names inside the curly braces are the tools we want. The text after from is the package they come from, the one we installed in lesson two.",
                 IMPORT, [("{ test, expect }", "the two tools we need"), ("'@playwright/test'", "the installed package")]),
           type_("Computers click faster than your eyes can follow. So I add one setting. Slow motion, one thousand five hundred milliseconds. Playwright now pauses one and a half seconds at each action, and we can watch. In real projects, you remove this line.",
                 "\n\ntest.use({ launchOptions: { slowMo: 1500 } });", [("slowMo: 1500", "pause 1.5 s at each action")]),
           note("Before the next line, one idea. A browser takes time to load a site. If our code doesn't wait, it would check the page before the page exists. That's why you'll see the words async and await again and again.", [("async / await", "allow waiting, then wait")]),
           type_("Now the test itself. Test, a name we choose, and a function. Inside the function, go to the site, then check its title.",
                 "\n\ntest('open a page', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  await expect(page).toHaveTitle(/Playwright/);\n});",
                 [("page.goto()", "open an address in this tab"), ("toHaveTitle", "check the tab's title")]),
           note("Notice we never opened a browser, and never made a tab. Playwright did both, because we wrote page inside the curly braces. That ready made thing is called a fixture.", [("fixture", "something Playwright prepares for you")]),
           note("Now let's read the command before running it. N P X playwright test runs tests. Then the file name. Project chromium means use only one browser. Reporter list prints one line per test. Headed means show me the browser window. Workers one means run one test at a time, so we see one window.", [("--project=chromium", "one browser"), ("--headed", "show the window"), ("--workers=1", "one test at a time")], "Run and watch"),
           watch("Watch the screen. The browser opens, the site loads, the title is checked, and it closes. One passed.", "context.spec.ts", "1 passed"),
           note("Second idea. One context can hold many tabs, just like your own browser window. Tabs in the same context share the same saved data. Let's not just believe that. Let's prove it.", [("same context", "tabs share data")], "Step 2: two tabs"),
           type_("This time we ask for context instead of page. Then we open two tabs ourselves with new page, and we store each one in a constant, which is a named box.",
                 "\n\ntest('two tabs share data', async ({ context }) => {\n  const first = await context.newPage();\n  const second = await context.newPage();\n  await first.goto('https://playwright.dev/');\n  await second.goto('https://playwright.dev/');",
                 [("{ context }", "give me the private profile"), ("context.newPage()", "open a tab inside it"), ("const", "a named box")]),
           note("Next we need something to save. Every site has a small notebook in the browser, called local storage. Evaluate runs a line of code inside the page, so we can write a name into that notebook from tab one, and read it from tab two.", [("localStorage", "the site's small notebook"), ("evaluate()", "run code inside the page")]),
           type_("Set item writes a key called user with the value Asha. Get item reads the same key in the other tab. And then we say what we expect. It should be Asha.",
                 "\n\n  await first.evaluate(() => localStorage.setItem('user', 'Asha'));\n  const seen = await second.evaluate(() => localStorage.getItem('user'));\n  expect(seen).toBe('Asha');\n});",
                 [("setItem / getItem", "save / read"), ("toBe('Asha')", "must be exactly Asha")]),
           watch("Run again, and watch two tabs this time. Two passed. The second tab saw the name saved by the first one.", "context.spec.ts", "2 passed"),
           note("Third idea, and the most useful. Two different contexts share nothing. Think of a buyer and a seller using the same site at the same time. To do that, we ask for the browser, and create two contexts ourselves.", [("new context", "a separate, clean user")], "Step 3: two users"),
           type_("New context creates a clean private profile. We make two of them, and one tab inside each.",
                 "\n\ntest('two contexts are private', async ({ browser }) => {\n  const asha = await browser.newContext();\n  const ravi = await browser.newContext();\n  const ashaPage = await asha.newPage();\n  const raviPage = await ravi.newPage();",
                 [("{ browser }", "give me the whole browser"), ("browser.newContext()", "a new private profile"), ("asha, ravi", "two users")]),
           type_("Both users open the same site. Asha saves her name. Then we look inside Ravi's notebook.",
                 "\n\n  await ashaPage.goto('https://playwright.dev/');\n  await raviPage.goto('https://playwright.dev/');\n  await ashaPage.evaluate(() => localStorage.setItem('user', 'Asha'));\n  const seen = await raviPage.evaluate(() => localStorage.getItem('user'));",
                 [("raviPage", "the other user's tab")]),
           type_("If the two really are private, Ravi finds nothing. In code, nothing is written as null. We close both contexts at the end, because what we create ourselves, we clean up ourselves.",
                 "\n\n  expect(seen).toBeNull();\n  await asha.close();\n  await ravi.close();\n});",
                 [("toBeNull()", "nothing was found"), ("close()", "clean up")]),
           watch("Three passed. Same site, same browser, and Ravi could not see Asha's data. That is isolation.", "context.spec.ts", "3 passed"),
           note("Now let's make a mistake on purpose, so you aren't afraid of red text. I change the expected title to a word that isn't there.", [("practice failing", "learn to read errors")], "Read a failure"),
           edit("Selenium instead of Playwright.", "toHaveTitle", "await expect(page).toHaveTitle(/Selenium/);"),
           run("Run only the first test, using dash g and its name. It fails. Read it from the top. Expected pattern, Selenium. Received string, the real title. The error also points at the exact line.", cmd("context.spec.ts", " -g 'open a page'"), "1 failed", [("-g 'name'", "run matching tests only"), ("Expected / Received", "wanted vs actual")]),
           edit("The site is right and our expectation was wrong, so we correct the test.", "toHaveTitle", "await expect(page).toHaveTitle(/Playwright/);"),
           run("Run the whole file once more. Three passed.", cmd("context.spec.ts"), "3 passed"),
       ],
       [("Let's say it back in simple words.", None), ("A browser is the program. A context is a private profile. A page is a tab.", "browser > context > page"),
        ("Tabs in one context share data.", "Same context: shared"), ("Different contexts share nothing.", "Different contexts: private"), ("Every test gets a fresh context, so tests don't disturb each other.", "Fresh context for every test"),
        ("Your practice. Add a third user and check that they also see nothing. Next, we learn navigation.", "Practice: add a third user")],
       typing=0.08)
