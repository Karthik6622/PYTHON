"""Videos 5-46 of the 52-video roadmap (14 is the approved sample). Most steps are reused from lessons that already recorded."""

from content import edit, new, note, run, show, type_
from content_merged import LESSONS as MERGED
from content_more_a import IMPORT, LESSONS as A, SLOW, close, cmd, watch, window
from extras import COMMENT, EXTRAS
import content_more_b  # noqa: F401  (registers 15-21 into A)

PLAN = {}


def state(lesson, upto):
    """The files as they are just before step `upto` of a recorded lesson."""
    files, current = dict(lesson.get("files", {})), None
    for step in lesson["steps"][:upto]:
        do = step["do"]
        if do == "new":
            current, files[step["path"]] = step["path"], ""
        elif do == "show":
            current = step["path"]
        elif do == "type":
            files[current] += step["code"]
        elif do == "edit" and current in files:
            lines = files[current].split("\n")
            i = next(i for i, line in enumerate(lines) if step["needle"] in line)
            lines[i] = lines[i][:len(lines[i]) - len(lines[i].lstrip())] + step["text"]
            files[current] = "\n".join(lines)
    return files


def part(number, first=0, last=None):
    """Steps first..last (inclusive) of a recorded lesson, plus the files they start from."""
    lesson = A[number]
    last = len(lesson["steps"]) - 1 if last is None else last
    files = state(lesson, first)
    steps, opened = [], set()
    for step in lesson["steps"][first:last + 1]:
        if step["do"] in ("new", "show"):
            opened.add(step["path"])
        elif step["do"] in ("type", "edit") and not opened:
            path = [s["path"] for s in lesson["steps"][:first] if s["do"] in ("new", "show")][-1]
            if path in files:
                top = next(line for line in files[path].split("\n") if line.strip())
                steps.append(show("Here's the file we already have. We add to it.", path, top, 2))
                opened.add(path)
        steps.append(dict(step))
    return files, steps


def split(number, path):
    """A merged TypeScript lesson cut where the file `path` is created."""
    steps = MERGED[number]["steps"]
    i = next(i for i, s in enumerate(steps) if s["do"] == "new" and s["path"] == path)
    return steps[:i], steps[i:]


def video(n, title, topic, thumb, tags, hook, heading, points, body, recap, practice, **more):
    files, steps = dict(more.pop("files", {})), []
    for item in body:
        if isinstance(item, tuple):  # a reused part
            files.update(item[0])
            steps += item[1]
        else:
            steps.append(item)
    steps = [dict(s) for s in steps]
    for s in steps:
        if s["do"] == "type" and n > 15 and s["code"] == IMPORT:
            s.update(say="The usual import line first.", card=None)
        elif s["do"] == "type" and n > 15 and s["code"] == SLOW:
            s.update(say="And our slow motion line, so we can watch.", card=None)
        if "--headed" in s.get("command", "") and "--workers" not in s["command"]:
            s["command"] += " --workers=1"
    steps[0]["chapter"] = steps[0].get("chapter") or "Hands on"
    first, second, question, answer = EXTRAS[n]
    extra = [("bullets", "Common mistakes", [("Before we finish, two mistakes I see beginners make. " + first, first), (second, second)]),
             ("bullets", "Interview question", [("Here's a question you may get in an interview. " + question, question), (answer, answer)])]
    ask = [("question", "Your turn", [(COMMENT[n] + " Tell me in the comments.", COMMENT[n]), ("And subscribe to R K Tech Learning for the next video.", "Subscribe for the next video")])] if n in COMMENT else []
    PLAN[n] = dict(
        title=f"{title} (Course #{n})", thumb=thumb, thumb_code=more.pop("code", [t for t in tags.split(", ")[:4]]),
        about=f"{title}. " + " ".join(b for _, b in points), tags=tags,
        intro=[("title", topic, [(hook, None)]), ("bullets", heading, points)],
        outro=[("bullets", "What you learned", [("Let's recap.", None)] + [(r, r) for r in recap] + [("Your practice task. " + practice, "Practice: " + practice)])] + ask,
        steps=steps + [dict(do="slides", deck=extra, say="")], files=files, typing=0.06, **more)


# ---------------------------------------------------------------- tools and TypeScript
video(5, "Playwright VS Code Extension: Run Tests With One Click", "The VS Code\nextension",
      ("PLAYWRIGHT", "VS CODE", "Extension", "run with a click"), "playwright vs code extension, run playwright tests vscode, test explorer, playwright for beginners",
      "Welcome back! So far we typed every command in the terminal. Today we add Microsoft's Playwright extension, so you can run tests with a click.",
      "What the extension gives you", [
          ("An extension adds new abilities to VS Code, like an app on your phone.", "Extension: extra ability for VS Code"),
          ("This one adds a Testing view that lists every test, with a play button.", "Testing view: all tests listed"),
          ("It can also show the browser, pick locators and record new tests.", "Show browser, pick locator, record"),
      ], [
          run("We can install it from the terminal. Code is VS Code's own command, and the text after it is the extension's unique name.", "code --install-extension ms-playwright.playwright", "ms-playwright", [("--install-extension", "add an extension"), ("ms-playwright", "published by Microsoft")], "Install"),
          note("You can also do this with the mouse. Open the Extensions icon, search for Playwright, and choose the one published by Microsoft. Always check the publisher before installing anything.", [("check the publisher", "Microsoft")]),
          dict(do="command", name="Testing: Focus on Test Explorer View", seconds=8, say="Press F one to open the command palette, which is a search box for everything VS Code can do. I choose the Testing view. On the left, our test files appear.", card=[("F1", "command palette"), ("Testing view", "list of tests")], chapter="The Testing view"),
          dict(do="command", name="Test: Run All Tests", seconds=25, say="Now run all tests. Watch the left side. Each test gets a green tick when it passes, or a red cross when it fails. The play button next to a single test runs only that one.", card=[("green tick", "passed"), ("red cross", "failed")], chapter="Run with a click"),
          note("At the bottom of this view, in the Playwright section, there is a Show browser checkbox, a Pick locator button, and Record new. We'll use picking and recording in the locator lessons.", [("Show browser", "watch the run"), ("Pick locator", "click to get a locator")]),
          dict(do="command", name="View: Show Explorer", seconds=3, say="And back to the file explorer.", card=None, chapter=None),
          dict(do="command", name="Terminal: Focus on Terminal View", seconds=3, say="Then I switch the bottom panel back to the terminal.", card=None, chapter=None),
          run("The terminal still works exactly as before. Both ways run the same tests, so use whichever you like.", "npx playwright test --project=chromium --reporter=list", "passed"),
      ], ["The Playwright extension is published by Microsoft.", "The Testing view runs tests with a click.", "The terminal and the extension run the same tests."],
      "run a single test from the Testing view with Show browser ticked.", clean=False)

video(6, "Git and GitHub for Your Playwright Project", "Git for\ntesters",
      ("GIT", "FOR TESTERS", "+ GitHub", "never lose work"), "git for testers, git commit tutorial, github for beginners, version control, playwright git",
      "Welcome! Imagine you change ten tests, and everything breaks. Git lets you go back. Today we put our project under version control.",
      "Four words", [
          ("Git keeps saved versions of your files.", "Git: saves versions"), ("A repository is a folder that Git is watching.", "Repository: a watched folder"),
          ("A commit is one saved version, with a message.", "Commit: one saved version"), ("GitHub is a website that stores a copy of your repository, so your team can share it.", "GitHub: online copy for the team"),
      ], [
          part(20, 4, 10),
          run("One more habit. Diff shows exactly which lines changed since the last commit. First we make a small change.", "Add-Content tests/home.spec.ts '// my first change'; git diff", "my first change", [("git diff", "what exactly changed")], "See your changes"),
          run("And restore throws that change away, going back to the committed version. Careful, it cannot be undone.", "git restore tests/home.spec.ts; git status --short; git log --oneline", "Add first tests", [("git restore", "discard a change")], "Undo a change"),
      ], ["Init starts tracking, status shows changes.", "Add chooses files, commit saves them.", "Diff shows changes, restore discards them.", "Push sends your commits to GitHub."],
      "make a second commit with your own message.", files={"tests/home.spec.ts": IMPORT + "\n"},
      setup=["git config --global user.name \"RK Learner\"", "git config --global user.email \"[REDACTED_EMAIL_ADDRESS_3]\""])

_setup5, _functions = split(5, "basics/functions.ts")
_collections, _types = split(6, "basics/types.ts")
_classes, _rest = split(7, "basics/helpers.ts")
_i = next(i for i, s in enumerate(_rest) if s["do"] == "new" and s["path"] == "basics/async.ts")
_modules, _async = _rest[:_i], _rest[_i:]

for n, title, topic, big, tags, hook, points, steps, recap, practice in [
    (7, "TypeScript Variables and Types From Zero", "Variables\nand types", "VARIABLES", "typescript variables, typescript types, typescript for beginners, typescript for testers",
     "Welcome! Before writing our own tests we learn the language they're written in, TypeScript. Today, variables and types.",
     [("A variable is a named box that holds a value.", "Variable: a named box"), ("A type says what may go in the box.", "Type: what is allowed"), ("TypeScript checks the types before the code runs.", "Mistakes found early")],
     _setup5, ["const stays, let can change.", "string, number and boolean are basic types.", "tsc checks, node runs."], "create variables for a product's name and price."),
    (8, "TypeScript Functions and Arrow Functions", "Functions", "FUNCTIONS", "typescript functions, arrow functions, parameters, return value",
     "Welcome back! Today, functions. Every test you write is a function, so this one really matters.",
     [("A function is a named set of steps you can reuse.", "Function: reusable steps"), ("Parameters are what goes in.", "Parameters: input"), ("The return value is what comes out.", "Return: output")],
     _functions, ["Parameters go in, a value comes out.", "Arrow functions are a shorter way to write them.", "A default value is used when you pass nothing."], "write a function isPassed that takes a score."),
    (9, "TypeScript Arrays, Objects and Loops", "Arrays, objects\nand loops", "ARRAYS", "typescript arrays, typescript objects, for of loop, filter, map",
     "Hi! Testing is full of lists, browsers, users, products. Today we store them and walk through them.",
     [("An array is an ordered list.", "Array: ordered list"), ("An object holds named facts about one thing.", "Object: named facts"), ("A loop repeats steps for every item.", "Loop: repeat per item")],
     _collections, ["Arrays start at position zero.", "Objects use names to read values.", "Filter keeps items, map transforms them."], "make a product list and print only the cheap ones."),
    (10, "TypeScript Interfaces and Type Aliases", "Interfaces\nand types", "INTERFACES", "typescript interface, type alias, union types, optional property",
     "Welcome! When a team shares test data, everyone has to agree on its shape. Interfaces do that.",
     [("An interface lists what an object must contain.", "Interface: required shape"), ("A question mark makes a property optional.", "? means optional"), ("A union type allows only a few chosen values.", "Union: only these values")],
     _types, ["Interfaces describe object shapes.", "Optional properties use a question mark.", "Union types block wrong values."], "create a Product interface."),
    (11, "TypeScript Classes and Constructors", "Classes", "CLASSES", "typescript classes, constructor, private, inheritance, page object basics",
     "Hi! Today, classes. Page objects, which every real framework uses, are simply classes.",
     [("A class is a plan for making objects.", "Class: a plan"), ("The constructor sets the object up.", "Constructor: setup"), ("Methods are the actions the object can do.", "Methods: actions")],
     _classes, ["A class bundles data and actions.", "private hides data inside the class.", "extends reuses another class."], "write a CartPage class with an add method."),
    (12, "TypeScript Import and Export", "Import and\nexport", "MODULES", "typescript modules, import export, default export",
     "Welcome back! One giant file is hard to work with. Today we split code into files and connect them.",
     [("Export makes something available to other files.", "export: share it"), ("Import brings it into your file.", "import: use it"), ("A file can have one default export.", "default: the main thing")],
     _modules, ["export shares, import uses.", "Named imports use curly braces.", "A default import needs no braces."], "move a helper function into its own file."),
    (13, "TypeScript Promises, Async and Await", "Promises and\nasync await", "ASYNC AWAIT", "async await, promises, typescript async, playwright await",
     "Hi! You've seen await in every Playwright line. Today you finally learn what it means.",
     [("Some work takes time, like loading a page.", "Slow work takes time"), ("A Promise is a token saying the result will come later.", "Promise: result comes later"), ("Await means wait for that result before continuing.", "await: wait for it")],
     _async, ["A Promise is a future result.", "await works inside async functions.", "A missing await is a very common bug."], "write an async function that waits one second."),
]:
    video(n, title, topic, ("TYPESCRIPT", big, f"Lesson {n}", "explained simply"), tags, hook, "Three ideas", points, steps, recap, practice,
          **({} if n == 7 else {"ts": True}))

# ---------------------------------------------------------------- Playwright basics
video(15, "Playwright Navigation: goto, Back, Forward and Reload", "Navigation",
      ("PLAYWRIGHT", "NAVIGATION", "goto + back", "and reload"), "playwright goto, playwright navigation, goback, reload, tohaveurl",
      "Welcome back! Every test begins by going somewhere. Today we learn to move around a website, and to prove we arrived.",
      "Moving around", [("Go to opens an address.", "goto: open an address"), ("Back, forward and reload work like the browser buttons.", "goBack, goForward, reload"), ("Assertions on the address prove where we are.", "toHaveURL: where are we?")],
      [part(8, 0, 7), note("That waiting you saw is built in. The address check keeps trying for a few seconds until it matches, so you never need a fixed sleep after navigating.", [("auto retry", "no sleep needed")])],
      ["goto opens a page.", "goBack, goForward and reload behave like browser buttons.", "toHaveURL and toHaveTitle prove where you are."], "open playwright.dev, click Docs and check the address.")

video(16, "How to Inspect a Web Page and Choose a Locator", "Find any\nelement",
      ("PLAYWRIGHT", "INSPECT", "Pick Locators", "the right way"), "inspect element, playwright locator picker, codegen, data test id, automation beginners",
      "Hi! Before a test can click something, you have to describe which something. Today we learn to look inside a page and choose well.",
      "Where to look", [("A page is built from elements, such as buttons and text boxes.", "Elements: the building blocks"), ("Right click and Inspect shows an element's code.", "Right click > Inspect"), ("Attributes, like id or data test, are labels on an element.", "Attributes: labels on elements")],
      [window("The easiest helper is code generator. This command opens the practice shop, plus the Inspector window, which suggests a locator for whatever you do.", "npx playwright codegen https://www.saucedemo.com", r".*Playwright Inspector.*", 14, [("codegen", "suggests locators")], "Ask Playwright"),
       close("In the Inspector, the Pick locator button lets you hover over any element and read its suggested locator."),
       note("In your own browser, right click the Login button and choose Inspect. You'd see an input element with an id of login button, a value of Login, and a data test attribute. Each of those is a way to find it.", [("id, value, data-test", "three ways to find it")]),
       new("Let's prove it. Create inspect dot spec dot T S.", "tests/inspect.spec.ts", chapter="One button, three locators"),
       type_("The same Login button, found three ways. By its role and visible name, by its id, where the hash means id, and by its data test attribute in square brackets.",
             IMPORT + SLOW + "\n\ntest('one button, three locators', async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n  await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();\n  await expect(page.locator('#login-button')).toBeVisible();\n  await expect(page.locator('[data-test=\"login-button\"]')).toBeVisible();\n});",
             [("getByRole", "role and name"), ("#login-button", "by id"), ("[data-test=...]", "by attribute")]),
       watch("All three find the same button, so the test passes.", "inspect.spec.ts", "1 passed"),
       note("Which one should you keep? The one a user would recognise, so the role and name. If the text changes often, ask developers for a test id.", [("choose", "role first, test id next")])],
      ["Inspect shows an element's tag and attributes.", "Codegen suggests locators for you.", "Prefer what the user sees."], "find the username box in three ways.")

video(17, "Playwright Locators: getByRole, Label, Placeholder, Text and Test Id", "getByRole and\nfriends",
      ("PLAYWRIGHT", "LOCATORS", "getByRole", "and friends"), "playwright locators, getbyrole, getbytext, getbylabel, getbyplaceholder, getbytestid",
      "Welcome! Locators are how your test points at things. Choose well, and your tests survive redesigns.",
      "Recommended locators", [("Get by role finds buttons, links and headings by what they are.", "getByRole: buttons, links"), ("Get by label and placeholder find form fields.", "getByLabel / getByPlaceholder"), ("Get by text finds visible words, and test id uses a testing attribute.", "getByText / getByTestId")],
      [part(9, 0, 4),
       new("Now all of them side by side on a tiny page of our own. Create builtin dot spec dot T S.", "tests/builtin.spec.ts", chapter="Every built-in locator"),
       type_("Set content writes a small page for us. It has a heading, a labelled box, an image with alternative text, a hint on hover, and a button with a test id.",
             IMPORT + "\n\ntest('built-in locators', async ({ page }) => {\n  await page.setContent(`<h1>Sign up</h1>\n    <label>Email <input type=\"email\"></label>\n    <img src=\"x.png\" alt=\"Company logo\">\n    <span title=\"Help\">?</span>\n    <button data-testid=\"send\">Send</button>`);",
             [("setContent", "make a practice page")]),
       type_("Role and name for the heading, label for the box, alt text for the image, title for the hint, and test id for the button.",
             "\n\n  await expect(page.getByRole('heading', { name: 'Sign up' })).toBeVisible();\n  await page.getByLabel('Email').fill('asha@example.com');\n  await expect(page.getByAltText('Company logo')).toBeAttached();\n  await expect(page.getByTitle('Help')).toHaveText('?');\n  await page.getByTestId('send').click();\n});",
             [("getByAltText", "image description"), ("getByTitle", "hover hint"), ("getByTestId", "data-testid")]),
       run("Passed. Six kinds of locator, each reading like plain English.", cmd("builtin.spec.ts"), "1 passed")],
      ["getByRole is the first choice.", "Labels and placeholders suit form fields.", "Alt text, title and test id cover the rest."], "find the Password box on Swag Labs.")

video(18, "Playwright CSS Selectors and XPath Explained", "CSS and\nXPath",
      ("PLAYWRIGHT", "CSS + XPath", "Selectors", "when you need them"), "css selector, xpath, playwright locator, automation selectors",
      "Welcome back! Sometimes there's no good role or label. Then we use CSS or XPath. Every tester should be able to read both.",
      "Two languages", [("A CSS selector describes an element by tag, id, class or attribute.", "CSS: tag, id, class, attribute"), ("XPath walks the page like a folder path.", "XPath: a path through the page"), ("Both break more easily, so use them last.", "Last resort, not first")],
      [new("Create selectors dot spec dot T S.", "tests/selectors.spec.ts", chapter="CSS selectors"),
       type_("Our own page: a list with an id, items with a class, and one link.",
             IMPORT + "\n\ntest.beforeEach(async ({ page }) => {\n  await page.setContent(`<ul id=\"menu\">\n    <li class=\"item\">Home</li>\n    <li class=\"item active\">Shop</li>\n    <li class=\"item\"><a href=\"#help\">Help</a></li>\n  </ul>`);\n});", [("beforeEach", "runs before every test")]),
       type_("In CSS, a hash means id, a dot means class, a space means inside, and square brackets mean attribute.",
             "\n\ntest('css selectors', async ({ page }) => {\n  await expect(page.locator('#menu')).toBeVisible();\n  await expect(page.locator('.item')).toHaveCount(3);\n  await expect(page.locator('.item.active')).toHaveText('Shop');\n  await expect(page.locator('#menu a')).toHaveAttribute('href', '#help');\n  await expect(page.locator('li:nth-child(1)')).toHaveText('Home');\n});",
             [("#id  .class", "id and class"), ("a b", "b inside a"), ("[attr]", "attribute"), ("nth-child", "by position")]),
       run("CSS passes.", cmd("selectors.spec.ts"), "1 passed"),
       type_("XPath. Two slashes mean anywhere. Square brackets hold a condition. Text and contains let you match by words, and you can step up to a parent, which CSS cannot easily do.",
             "\n\ntest('xpath selectors', async ({ page }) => {\n  await expect(page.locator('//ul[@id=\"menu\"]/li')).toHaveCount(3);\n  await expect(page.locator('//li[text()=\"Shop\"]')).toHaveClass(/active/);\n  await expect(page.locator('//li[contains(@class, \"item\")]').first()).toHaveText('Home');\n  await expect(page.locator('//a[text()=\"Help\"]/..')).toHaveClass('item');\n});",
             [("//", "anywhere"), ("[@id=...]", "condition"), ("text()", "by words"), ("/..", "go to parent")], "XPath"),
       run("Both pass. Read them again, and notice how much longer XPath is.", cmd("selectors.spec.ts"), "2 passed")],
      ["Hash is id, dot is class.", "XPath can match text and reach parents.", "Prefer user-facing locators."], "select the active item with XPath.")

video(19, "Playwright Filtering and Chaining Locators", "Filter and\nchain",
      ("PLAYWRIGHT", "FILTER", "+ Chaining", "pick the right one"), "playwright filter, locator chaining, nth, first, hastext",
      "Hi! Six buttons say Add to cart. How do you click the right one? Today you'll know.",
      "Narrowing down", [("Filter keeps only the matches that contain something.", "filter: keep matching ones"), ("Chaining searches inside another locator.", "chain: search inside"), ("First, nth and last pick by position.", "first, nth, last")],
      [part(9, 8, 15)],
      ["Filter by text, then search inside.", "nth counts from zero.", "Position is the weakest choice, text is better."], "add the bike light to the cart.")

video(20, "Playwright Actions: Click, Fill, Press and Check", "Actions",
      ("PLAYWRIGHT", "ACTIONS", "click + fill", "like a user"), "playwright click, playwright fill, press enter, dblclick, check",
      "Welcome! A test behaves like a user. Today we click, type, press keys and tick boxes on a real to do app.",
      "User actions", [("Fill types text into a field.", "fill: type text"), ("Press sends a key, such as Enter.", "press: a keyboard key"), ("Click, double click and check act on elements.", "click, dblclick, check")],
      [part(10, 0, 9)], ["fill sets text, press sends keys.", "check ticks a checkbox.", "dblclick edits in this app."], "add three to dos and tick two.")

video(21, "Playwright Auto-Waiting and Actionability", "Auto\nwaiting",
      ("PLAYWRIGHT", "AUTO WAIT", "No Sleeps", "stable tests"), "playwright auto waiting, actionability, flaky tests, timeouts, waitfor",
      "Welcome back! Other tools make you add sleeps everywhere. Playwright waits for you. Let's see exactly what it waits for.",
      "Before every click", [("The element must be visible.", "Visible"), ("It must be stable, not still moving.", "Stable"), ("It must be enabled, and able to receive the click.", "Enabled and not covered")],
      [part(10, 10, 11),
       type_("Now a button that is disabled for two seconds. Playwright waits until it becomes enabled.",
             "\n\ntest('waits for enabled', async ({ page }) => {\n  await page.setContent(`<button disabled>Pay</button><script>\n    setTimeout(() => document.querySelector('button').disabled = false, 2000);\n  </script>`);\n  await expect(page.getByRole('button')).toBeDisabled();\n  await page.getByRole('button').click();\n  await expect(page.getByRole('button')).toBeEnabled();\n});",
             [("toBeDisabled", "not clickable yet"), ("click()", "waits for enabled")]),
       run("Passed, with no sleep at all.", cmd("actions.spec.ts", " -g 'enabled'"), "1 passed"),
       type_("And here a wait that can never succeed. We give it only two seconds, so you can see the message.",
             "\n\ntest('gives up after the timeout', async ({ page }) => {\n  await page.setContent('<p>No button here</p>');\n  await page.getByRole('button').click({ timeout: 2000 });\n});", [("timeout: 2000", "give up after 2 s")]),
       run("It fails, and the log says what it was waiting for. Read that log whenever a click times out. Usually the locator is wrong.", cmd("actions.spec.ts", " -g 'gives up'"), "waiting for", [("waiting for ...", "what never appeared")], "When waiting fails")],
      ["Playwright waits for visible, stable and enabled.", "Never add fixed sleeps.", "A timeout message tells you what was missing."], "make a button appear after five seconds and click it.")

video(22, "Playwright Assertions: expect, Soft and Negative Checks", "Assertions",
      ("PLAYWRIGHT", "ASSERTIONS", "expect()", "prove it works"), "playwright assertions, expect, soft assertions, tobevisible, tohavetext",
      "Welcome! A test that only clicks proves nothing. The assertion is the proof. Today, all the ones you'll use daily.",
      "Checking results", [("Expect states what should be true.", "expect: what must be true"), ("Web assertions retry until it is true or time runs out.", "They retry automatically"), ("Soft assertions record failures and carry on.", "soft: collect failures")],
      [part(10, 12, 16),
       type_("A tour of the common ones. Visible, hidden, containing text, having a value, an attribute, and not, which reverses any check.",
             "\n\ntest('common assertions', async ({ page }) => {\n  await page.setContent('<input value=\"Asha\"><a href=\"/help\">Read help</a><p hidden>Secret</p>');\n  await expect(page.getByRole('link')).toBeVisible();\n  await expect(page.getByRole('link')).toContainText('help');\n  await expect(page.getByRole('link')).toHaveAttribute('href', '/help');\n  await expect(page.getByRole('textbox')).toHaveValue('Asha');\n  await expect(page.getByText('Secret')).toBeHidden();\n  await expect(page.getByRole('link')).not.toHaveText('Logout');\n});",
             [("toContainText", "part of the text"), ("toHaveAttribute", "check an attribute"), ("not", "the opposite")], "More assertions"),
       run("Passed.", cmd("actions.spec.ts", " -g 'common'"), "1 passed")],
      ["Every test needs at least one meaningful assertion.", "Web assertions retry on their own.", "Use soft when you want every failure listed."], "assert a to do counter text.")

# ---------------------------------------------------------------- web elements
video(23, "Playwright Text Inputs and Forms", "Inputs and\nforms",
      ("PLAYWRIGHT", "FORMS", "Text Inputs", "fill like a pro"), "playwright form testing, fill input, textarea, tohavevalue, clear",
      "Hi! Sign up, checkout, search. Forms are everywhere. We start with text inputs.",
      "Text fields", [("A text box holds one line.", "input: one line"), ("A text area holds many lines.", "textarea: many lines"), ("Both are filled the same way.", "fill works for both")],
      [part(11, 0, 6),
       type_("Three more useful things. Clear empties a box. Press sequentially types one key at a time, for boxes that react to every key. And input value reads the text back.",
             "\n\ntest('clear and type slowly', async ({ page }) => {\n  const name = page.getByLabel('Name');\n  await name.fill('Ravi');\n  await name.clear();\n  await expect(name).toHaveValue('');\n  await name.pressSequentially('Meena', { delay: 300 });\n  expect(await name.inputValue()).toBe('Meena');\n});",
             [("clear()", "empty the field"), ("pressSequentially", "key by key"), ("inputValue()", "read the text")], "Clear, type, read"),
       watch("Watch the letters appear one by one.", "forms.spec.ts", "2 passed")],
      ["fill replaces the whole value.", "clear empties it.", "pressSequentially types key by key."], "validate the Bio box the same way.")

video(24, "Playwright Checkboxes, Radio Buttons and Dropdowns", "Checkbox, radio\nand dropdown",
      ("PLAYWRIGHT", "DROPDOWNS", "+ Checkboxes", "every choice"), "playwright checkbox, radio button, selectoption, dropdown",
      "Welcome back! Today we make choices. Tick boxes, pick one option, and select from a list.",
      "Three controls", [("A checkbox can be on or off.", "Checkbox: on or off"), ("Radio buttons allow only one in a group.", "Radio: only one"), ("A select element is a dropdown list.", "select: dropdown")],
      [part(11, 7, 11),
       type_("A dropdown can also be chosen by value or by position, and a multiple select takes a list.",
             "\n\ntest('value, index and many', async ({ page }) => {\n  await page.setContent('<select multiple aria-label=\"Skills\"><option value=\"js\">JavaScript</option><option value=\"ts\">TypeScript</option><option value=\"py\">Python</option></select>');\n  const skills = page.getByLabel('Skills');\n  await skills.selectOption(['js', 'ts']);\n  await expect(skills).toHaveValues(['js', 'ts']);\n  await skills.selectOption({ index: 2 });\n  await expect(skills).toHaveValues(['py']);\n});",
             [("['js', 'ts']", "choose several"), ("{ index: 2 }", "third option")], "More ways to select"),
       run("Passed.", cmd("forms.spec.ts", " -g 'many'"), "1 passed")],
      ["check and uncheck for boxes.", "Radio buttons clear each other.", "selectOption takes text, value or index."], "add a radio plan and verify it.")

video(25, "Playwright Dates and Date Pickers", "Dates",
      ("PLAYWRIGHT", "DATE PICKER", "Dates", "without pain"), "playwright date picker, date input, clock, fake time",
      "Hi! Dates trouble many testers, because formats differ and today keeps changing. Let's solve both.",
      "Two problems", [("A date input expects year, month, day.", "Format: YYYY-MM-DD"), ("A custom calendar is just buttons you click.", "Custom calendar: click buttons"), ("Playwright can freeze the clock, so today never changes.", "Clock: fix today's date")],
      [new("Create dates dot spec dot T S.", "tests/dates.spec.ts", chapter="Native date input"),
       type_("For a native date box, simply fill it in year, month, day order.",
             IMPORT + "\n\ntest('native date', async ({ page }) => {\n  await page.setContent('<label>Travel date <input type=\"date\" min=\"2027-01-01\"></label>');\n  const date = page.getByLabel('Travel date');\n  await date.fill('2027-08-15');\n  await expect(date).toHaveValue('2027-08-15');\n});", [("YYYY-MM-DD", "the only fill format")]),
       run("Passed.", cmd("dates.spec.ts"), "1 passed"),
       type_("Now a page that shows today's date. Clock set fixed time freezes today, so the expected result never changes.",
             "\n\ntest('freeze today', async ({ page }) => {\n  await page.clock.setFixedTime(new Date('2027-03-10T10:00:00'));\n  await page.setContent('<p></p><script>document.querySelector(\"p\").textContent = new Date().toDateString()</script>');\n  await expect(page.getByRole('paragraph')).toHaveText('Wed Mar 10 2027');\n});", [("page.clock", "control the time")], "Freeze time"),
       run("Two passed. This test will still pass next year.", cmd("dates.spec.ts"), "2 passed"),
       type_("Finally a custom calendar made of buttons. We click next month, then the day.",
             "\n\ntest('custom calendar', async ({ page }) => {\n  await page.setContent(`<h2>March</h2><button id=\"next\">Next month</button><button>15</button><p></p><script>\n    next.onclick = () => document.querySelector('h2').textContent = 'April';\n    document.querySelectorAll('button')[1].onclick = () => document.querySelector('p').textContent = document.querySelector('h2').textContent + ' 15';\n  </script>`);\n  await page.getByRole('button', { name: 'Next month' }).click();\n  await page.getByRole('button', { name: '15' }).click();\n  await expect(page.getByRole('paragraph')).toHaveText('April 15');\n});",
             [("custom picker", "plain clicks")], "Custom calendar"),
       run("All three pass.", cmd("dates.spec.ts"), "3 passed")],
      ["Fill date inputs as year, month, day.", "Custom calendars are ordinary clicks.", "Freeze the clock for date logic."], "click through two months in a calendar.")

video(26, "Playwright Web Tables: Find Rows and Cells", "Web\ntables",
      ("PLAYWRIGHT", "TABLES", "Rows + Cells", "find the right one"), "playwright table, web table automation, getbyrole row, cell",
      "Welcome! Admin screens are full of tables. The trick is to find the row first, then act inside it.",
      "Table parts", [("A row is one line of the table.", "Row: one line"), ("A cell is one box in a row.", "Cell: one box"), ("Find the row by its text, then work inside it.", "Find row, then act")],
      [part(12, 0, 5),
       type_("Now we read data. Count the rows, read a cell, and collect a whole column as a list.",
             "\n\ntest('read the table', async ({ page }) => {\n  const rows = page.getByRole('row');\n  await expect(rows).toHaveCount(3);\n  await expect(rows.nth(1).getByRole('cell').nth(1)).toHaveText('Tester');\n  const names = await page.locator('tr td:first-child').allTextContents();\n  expect(names).toEqual(['Asha', 'Ravi']);\n});",
             [("getByRole('cell')", "one box"), ("allTextContents", "text of every match")], "Read the data"),
       run("Two passed.", cmd("elements.spec.ts"), "2 passed")],
      ["Locate a row by its text.", "Cells are counted from zero.", "allTextContents reads a column."], "assert Ravi's role.")

video(27, "Playwright iFrames, Alerts, Confirm and New Tabs", "Frames, dialogs\nand tabs",
      ("PLAYWRIGHT", "IFRAMES", "Alerts + Tabs", "no more confusion"), "playwright iframe, handle alert, confirm dialog, new tab, popup",
      "Hi! Payment boxes in frames, confirm popups, links opening new tabs. Today we handle all three.",
      "Three situations", [("An iframe is a page inside a page.", "iframe: page inside a page"), ("A dialog is a browser popup that blocks the page.", "Dialog: alert or confirm"), ("A new tab is a new page object.", "New tab: another page")],
      [part(12, 6, 11),
       type_("Confirm has two answers. Dismiss presses Cancel.",
             "\n\ntest('cancel a confirm', async ({ page }) => {\n  await page.setContent('<button onclick=\"this.textContent = confirm(\\'Delete?\\') ? \\'Deleted\\' : \\'Kept\\'\">Delete</button>');\n  page.on('dialog', (dialog) => dialog.dismiss());\n  await page.getByRole('button').click();\n  await expect(page.getByRole('button')).toHaveText('Kept');\n});", [("dismiss()", "press Cancel")], "Confirm dialogs"),
       run("Passed.", cmd("elements.spec.ts", " -g 'cancel'"), "1 passed")],
      ["Use frameLocator for iframes.", "Listen for dialogs before clicking.", "Wait for the popup event for new tabs."], "accept the confirm instead.")

video(28, "Playwright File Upload and Download", "Upload and\ndownload",
      ("PLAYWRIGHT", "UPLOAD", "+ Download", "files made easy"), "playwright upload file, setinputfiles, download file",
      "Welcome back! Resumes, invoices, reports. Today files go in and come out.",
      "Two directions", [("Upload puts a file into a file box.", "Upload: setInputFiles"), ("A download is an event we wait for.", "Download: wait for the event"), ("Start waiting before you click.", "Listen first, then click")],
      [part(11, 12, 16), note("To upload a real file from disk, pass its path to set input files. Keep test files inside your project, so they exist on every machine.", [("setInputFiles(path)", "upload a real file")])],
      ["setInputFiles uploads without a dialog.", "Wait for the download event before clicking.", "saveAs keeps the file."], "upload two files to a multiple input.")

video(29, "Playwright Mouse, Keyboard, Drag and Drop and Shadow DOM", "Mouse and\nkeyboard",
      ("PLAYWRIGHT", "DRAG + DROP", "Keyboard", "and Shadow DOM"), "playwright drag and drop, keyboard shortcuts, hover, shadow dom, mouse",
      "Hi! Menus that open on hover, keyboard shortcuts, dragging cards. Let's drive the mouse and keyboard.",
      "Beyond clicking", [("Hover moves the mouse over something.", "hover"), ("Keyboard presses keys and shortcuts.", "keyboard shortcuts"), ("Shadow DOM is a hidden part of a component that locators can still reach.", "Shadow DOM")],
      [part(12, 12, 13),
       type_("A menu that appears on hover, then the shortcuts Control A and Delete.",
             "\n\ntest('hover and keyboard', async ({ page }) => {\n  await page.setContent(`<style>#m{display:none}#b:hover+#m{display:block}</style>\n    <span id=\"b\">Menu</span><a id=\"m\" href=\"#\">Logout</a><br><input value=\"old text\">`);\n  await page.getByText('Menu').hover();\n  await expect(page.getByRole('link', { name: 'Logout' })).toBeVisible();\n  await page.getByRole('textbox').click();\n  await page.keyboard.press('Control+A');\n  await page.keyboard.press('Delete');\n  await expect(page.getByRole('textbox')).toHaveValue('');\n});",
             [("hover()", "mouse over"), ("Control+A", "select all")], "Hover and shortcuts"),
       watch("Watch the menu appear and the text disappear.", "elements.spec.ts -g 'hover'", "1 passed"),
       type_("For custom drag areas you can control the mouse step by step. Move, button down, move, button up.",
             "\n\ntest('manual drag', async ({ page }) => {\n  await page.setContent('<p>0</p><div style=\"width:300px;height:100px;background:teal\" onmousemove=\"if(event.buttons) document.querySelector(\\'p\\').textContent = \\'dragged\\'\"></div>');\n  await page.mouse.move(40, 100);\n  await page.mouse.down();\n  await page.mouse.move(200, 100, { steps: 10 });\n  await page.mouse.up();\n  await expect(page.getByRole('paragraph')).toHaveText('dragged');\n});",
             [("mouse.down / up", "hold and release"), ("steps: 10", "move gradually")], "Low level mouse"),
       run("Passed.", cmd("elements.spec.ts", " -g 'manual'"), "1 passed")],
      ["hover opens menus.", "keyboard press sends shortcuts.", "dragTo first, manual mouse when needed."], "press Control plus C and V.")

# ---------------------------------------------------------------- runner and debugging
video(30, "Playwright Hooks, describe, Tags and Test Isolation", "Hooks and\ngroups",
      ("PLAYWRIGHT", "HOOKS", "describe", "clean tests"), "playwright hooks, beforeeach, aftereach, describe, test isolation, tags",
      "Welcome! Writing one test is easy. Organising hundreds is the real job.",
      "Organising tests", [("Describe groups related tests.", "describe: a group"), ("Hooks run before or after tests.", "Hooks: setup and cleanup"), ("Isolation means no test depends on another.", "Isolation: independent tests")],
      [part(13, 0, 7),
       note("There are also before all and after all, which run once for the whole file. Use them for slow shared setup, but never to share a page between tests, because that breaks isolation.", [("beforeAll / afterAll", "once per file")])],
      ["describe groups, beforeEach prepares, afterEach cleans.", "baseURL shortens addresses.", "Tags let you run a subset."], "tag a second test as smoke.")

video(31, "Playwright Config File and Timeouts Explained", "Config and\ntimeouts",
      ("PLAYWRIGHT", "CONFIG", "+ Timeouts", "control the run"), "playwright config, timeout, expect timeout, workers, retries",
      "Hi! One file controls how all your tests behave. Let's understand it and its time limits.",
      "Settings that matter", [("The config holds settings for the whole project.", "Config: project settings"), ("A test timeout limits one test, thirty seconds by default.", "Test timeout: 30 s"), ("An expect timeout limits one assertion, five seconds.", "Expect timeout: 5 s")],
      [show("Open the config. Test directory says where tests live. Fully parallel runs tests side by side.", "playwright.config.ts", "testDir", 4, [("testDir", "where tests are"), ("fullyParallel", "run side by side")], "The config file"),
       show("Retries and workers behave differently on a server, where C I is set. Reporter chooses the output.", "playwright.config.ts", "retries:", 3, [("process.env.CI", "true on build servers")]),
       show("And projects lists the browsers to run.", "playwright.config.ts", "projects:", 5, [("projects", "one per browser")]),
       part(13, 8, 13)],
      ["Settings in the config apply everywhere.", "setTimeout changes one test.", "A flaky result is a warning, not a pass."], "give one assertion a longer timeout.", use="baseURL: 'https://demo.playwright.dev',")

video(32, "Debug Playwright Tests With the Inspector", "Debug with\nthe Inspector",
      ("PLAYWRIGHT", "DEBUG", "Inspector", "step by step"), "playwright debug, inspector, debugging tests, error messages",
      "Welcome back! A red test is not bad news. It's information. Today we learn to read it.",
      "A routine", [("Read the error first.", "1. Read the error"), ("Then step through with the Inspector.", "2. Step through"), ("Change code only when you understand why.", "3. Then fix")],
      [part(14, 0, 4),
       edit("We know the reason now. Only one item was added, so we correct the expectation.", "toHaveText('2')", "await expect(page.locator('.shopping_cart_badge')).toHaveText('1');"),
       run("Green.", cmd("debug.spec.ts"), "1 passed")],
      ["Expected and Received tell the story.", "The debug flag opens the Inspector.", "Step through one line at a time."], "break a locator and find it.")

video(33, "Playwright Trace Viewer, Screenshots and Videos", "Trace\nViewer",
      ("PLAYWRIGHT", "TRACE VIEWER", "Screenshots", "replay failures"), "playwright trace viewer, screenshot, video recording, debugging ci",
      "Hi! A test failed last night on a server. You weren't there. A trace lets you watch it anyway.",
      "Evidence", [("A trace is a recording of every action.", "Trace: replay every step"), ("A screenshot is a picture of one moment.", "Screenshot: one moment"), ("A video shows the whole run.", "Video: the whole run")],
      [part(14, 5, 12),
       note("To collect evidence automatically, set these in the config under use. Trace on first retry, screenshot only on failure, and video retain on failure.", [("trace: 'on-first-retry'", "recommended"), ("screenshot: 'only-on-failure'", "saves space")])],
      ["Traces replay each action with snapshots.", "Screenshots prove a state.", "Keep evidence only for failures."], "record a trace and open it.")

# ---------------------------------------------------------------- advanced
video(34, "API Testing With Playwright From Zero", "API testing\nfrom zero",
      ("PLAYWRIGHT", "API TESTING", "From Zero", "GET and POST"), "api testing, playwright request, http status codes, json, get post",
      "Welcome! Behind every screen there is an API. Testing it is fast and reliable. We start from the very beginning.",
      "HTTP basics", [("A client sends a request to a server, and the server sends a response.", "Request and response"), ("GET reads, POST creates, PUT updates, DELETE removes.", "GET, POST, PUT, DELETE"), ("The status code reports the result. Two hundred OK, two oh one created, four oh four not found.", "200, 201, 404"), ("The body is usually JSON, which is data written as text.", "JSON: data as text")],
      [part(15, 0, 7),
       type_("To complete the four methods, put replaces a record and delete removes it.",
             "\n\ntest('update and delete', async ({ request }) => {\n  const updated = await request.put(`${API}/posts/1`, { data: { id: 1, title: 'New', body: 'Text', userId: 1 } });\n  expect(updated.status()).toBe(200);\n  const deleted = await request.delete(`${API}/posts/1`);\n  expect(deleted.ok()).toBeTruthy();\n});",
             [("put()", "update"), ("delete()", "remove")], "PUT and DELETE"),
       run("Four passed.", cmd("api.spec.ts"), "4 passed")],
      ["The request fixture needs no browser.", "Check the status and the body.", "Test the failure cases too."], "read user number one and check the name.")

video(35, "Playwright Network Mocking and API With UI", "Mock the\nnetwork",
      ("PLAYWRIGHT", "MOCKING", "page.route", "fake the server"), "playwright mock api, page route, fulfill, abort, network interception",
      "Hi! How do you test an error screen when the server works fine? You fake the answer.",
      "Controlling the network", [("Route catches a request before it leaves the browser.", "route: catch a request"), ("Fulfill answers it with our own data.", "fulfill: our answer"), ("Abort cancels it.", "abort: cancel")],
      [part(15, 8, 12)], ["Mock to control data and errors.", "Abort to block heavy files.", "Keep some tests against the real server."], "mock an empty list.")

video(36, "Playwright Authentication and storageState", "Log in\nonce",
      ("PLAYWRIGHT", "LOGIN ONCE", "storageState", "save time"), "playwright authentication, storagestate, login once, session",
      "Welcome back! Logging in before every test wastes minutes. Log in once and reuse it.",
      "How it works", [("After login the site stores cookies.", "Cookies remember you"), ("Playwright saves them to a file.", "Save to a file"), ("Other tests start from that file.", "Reuse in other tests")],
      [part(16, 0, 7)], ["storageState saves the session.", "test.use loads it.", "Never commit the session file."], "check the cart page while already logged in.")

video(37, "Playwright Fixtures and Custom Fixtures", "Custom\nfixtures",
      ("PLAYWRIGHT", "FIXTURES", "test.extend", "reusable setup"), "playwright fixtures, custom fixtures, test extend",
      "Hi! Page and request are fixtures. Today you make your own.",
      "Fixtures", [("A fixture prepares something a test asks for.", "Fixture: ready-made setup"), ("Code before use is setup.", "Before use: setup"), ("Code after use is cleanup.", "After use: cleanup")],
      [part(16, 8, 12)], ["Fixtures run only when asked for.", "extend adds your own.", "Setup and cleanup live together."], "add a fixture with one product in the cart.")

video(38, "Playwright Projects, Multiple Browsers and Mobile Emulation", "Browsers and\nphones",
      ("PLAYWRIGHT", "CROSS BROWSER", "+ Mobile", "one test, many"), "playwright projects, cross browser testing, mobile emulation, devices",
      "Welcome! Your users use different browsers and phones. One test can cover them all.",
      "Coverage", [("A project is one browser setup.", "Project: one setup"), ("Three engines: Chromium, Firefox and WebKit.", "Chromium, Firefox, WebKit"), ("Device profiles imitate phones.", "devices: phone profiles")],
      [part(17, 0, 5),
       show("To run every test on a phone automatically, add a project for it in the config. The commented lines here show how.", "playwright.config.ts", "Test against mobile viewports", 5, [("devices['Pixel 5']", "phone project")], "A mobile project")],
      ["Projects repeat tests across browsers.", "Emulation is not a real device.", "Use the project flag to pick one."], "emulate an iPhone.")

video(39, "Playwright Visual and Accessibility Testing", "Looks and\naccess",
      ("PLAYWRIGHT", "VISUAL", "+ Accessibility", "beyond clicks"), "visual testing, tohavescreenshot, accessibility testing, axe core",
      "Hi! A test can pass while the page looks broken, or cannot be used with a screen reader.",
      "Two more checks", [("Visual tests compare screenshots.", "Visual: compare pictures"), ("Accessibility means everyone can use the page.", "Accessibility: usable by all"), ("Axe is a library that finds common problems.", "axe: automatic checks")],
      [part(17, 6, 18)], ["toHaveScreenshot catches visual changes.", "Axe lists accessibility violations.", "Automated checks do not replace human testing."], "scan a real login page.")

# ---------------------------------------------------------------- framework and CI
video(40, "Page Object Model in Playwright: Build It Step by Step", "Page Object\nModel",
      ("PLAYWRIGHT", "PAGE OBJECTS", "POM", "clean framework"), "page object model, playwright framework, pom typescript",
      "Welcome! When a locator appears in twenty tests, one change means twenty edits. Page objects fix that.",
      "The idea", [("One class per screen holds its locators and actions.", "One class per screen"), ("Tests only describe behaviour.", "Tests describe behaviour"), ("A change is made in one place.", "Change one place")],
      [part(18, 0, 10)], ["Pages hold locators and actions.", "Data lives in its own file.", "Tests read like a story."], "add a CartPage.")

_files, _steps = part(18, 11, 12)
video(41, "Playwright Component Objects and Test Data", "Components and\ntest data",
      ("PLAYWRIGHT", "TEST DATA", "Data Driven", "less repetition"), "data driven testing, test data, component object, parameterized tests",
      "Hi! The same test with different data should be written once.",
      "Reuse", [("A component object describes a repeated piece, like a product card.", "Component: a repeated piece"), ("Data driven tests loop over a list of cases.", "One test, many inputs"), ("Keep data outside the test.", "Data outside tests")],
      [(_files, _steps),
       note("Remember the card method in InventoryPage. It is a small component object: one product card, found by its name.", [("card(name)", "a component")]),
       new("Now data driven tests. Create login data dot spec dot T S.", "tests/login-data.spec.ts", chapter="Data driven"),
       type_("A list of cases, and a loop that creates one test for each.",
             IMPORT + "\n\nconst cases = [\n  { user: 'standard_user', password: 'secret_sauce', shows: 'Products' },\n  { user: 'locked_out_user', password: 'secret_sauce', shows: 'locked out' },\n  { user: 'standard_user', password: 'wrong', shows: 'do not match' },\n];\n\nfor (const data of cases) {\n  test(`login ${data.user} ${data.shows}`, async ({ page }) => {\n    await page.goto('https://www.saucedemo.com/');\n    await page.getByPlaceholder('Username').fill(data.user);\n    await page.getByPlaceholder('Password').fill(data.password);\n    await page.getByRole('button', { name: 'Login' }).click();\n    await expect(page.getByText(data.shows)).toBeVisible();\n  });\n}",
             [("cases", "the data"), ("for ... of", "one test per case")]),
       run("Three tests from one block of code.", cmd("login-data.spec.ts"), "3 passed")],
      ["Components model repeated parts.", "A loop creates one test per data row.", "Give each test a unique name."], "add a fourth case.")

video(42, "Playwright Environments, Secrets and Global Setup", "Environments\nand secrets",
      ("PLAYWRIGHT", "ENV + SECRETS", "Global Setup", "real projects"), "environment variables, secrets, global setup, dotenv, playwright projects dependencies",
      "Welcome back! Real teams test on several environments, and passwords must never sit in code.",
      "Three needs", [("Environment variables are settings given from outside the code.", "Environment variables"), ("Secrets stay out of source control.", "Secrets never in code"), ("Global setup runs once before all tests.", "Global setup: once")],
      [new("Create env dot spec dot T S.", "tests/env.spec.ts", chapter="Environment variables"),
       type_("The address and password come from outside, with safe public defaults for this demo site.",
             IMPORT + "\n\nconst url = process.env.SHOP_URL ?? 'https://www.saucedemo.com';\nconst password = process.env.SHOP_PASSWORD ?? 'secret_sauce';\n\ntest('login from settings', async ({ page }) => {\n  console.log('testing', url);\n  await page.goto(url);\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill(password);\n  await page.getByRole('button', { name: 'Login' }).click();\n  await expect(page).toHaveURL(/inventory/);\n});",
             [("process.env", "outside settings"), ("??", "default value")]),
       run("Passed, using the defaults.", cmd("env.spec.ts"), "1 passed"),
       run("Now give a wrong password from outside. The test fails, which proves the value really comes from the variable.", "$env:SHOP_PASSWORD='wrong'; " + cmd("env.spec.ts"), "1 failed", [("$env:NAME", "set in PowerShell")]),
       run("Remove the variable, and it passes again.", "Remove-Item Env:SHOP_PASSWORD; " + cmd("env.spec.ts"), "1 passed"),
       new("Global setup. Create global setup dot T S at the root.", "global-setup.ts", chapter="Global setup"),
       type_("It exports one function. Here it only prints, but real projects create test data or check the server here.",
             "async function globalSetup() {\n  console.log('GLOBAL SETUP: runs once before all tests');\n}\n\nexport default globalSetup;", [("export default", "Playwright calls it")]),
       show("Then register it in the config, above test directory.", "playwright.config.ts", "testDir", 1),
       edit("Add the global setup setting.", "testDir", "testDir: './tests', globalSetup: './global-setup.ts',"),
       run("The message appears once, before the tests.", cmd("env.spec.ts"), "GLOBAL SETUP")],
      ["Read settings from process.env.", "Keep real secrets in your CI secret store.", "Global setup runs once."], "print the environment name in global setup.")

video(43, "Playwright Reporters, Tags and Retries", "Reports and\nretries",
      ("PLAYWRIGHT", "REPORTS", "HTML + JUnit", "share results"), "playwright reporter, html report, junit, tags, retries, sharding",
      "Hi! Results are only useful if people can read them.",
      "Reporting", [("A reporter decides how results look.", "Reporter: the output"), ("Retries rerun a failed test.", "Retries: run again"), ("Tags choose which tests run.", "Tags: choose tests")],
      [part(19, 0, 6),
       run("The H T M L reporter builds a web page you can share.", "npx playwright test report.spec.ts --reporter=html; dir playwright-report", "index.html", [("--reporter=html", "web report")], "HTML report")],
      ["list and dot for the terminal.", "junit for build servers, html for people.", "Shards split a big run."], "run with two reporters at once.")

video(44, "Linting and Code Quality for Playwright Projects", "Clean\ncode",
      ("PLAYWRIGHT", "ESLINT", "Code Quality", "catch missing await"), "eslint playwright, linting, code quality, missing await",
      "Welcome! A missing await can make a test pass when it should fail. A linter catches that for you.",
      "Linting", [("A linter reads code and warns about mistakes without running it.", "Linter: finds mistakes"), ("ESLint is the common one for TypeScript.", "ESLint"), ("A Playwright plugin adds testing rules.", "Playwright rules")],
      [run("Install ESLint, TypeScript support, and the Playwright plugin as development tools.", "npm install -D eslint@9 typescript@5 typescript-eslint eslint-plugin-playwright", "added", [("eslint", "the linter"), ("eslint-plugin-playwright", "testing rules")], "Install"),
       new("Create the settings file.", "eslint.config.mjs"),
       type_("Use the TypeScript parser and the recommended Playwright rules for every test file.",
             "import playwright from 'eslint-plugin-playwright';\nimport ts from 'typescript-eslint';\n\nexport default [\n  {\n    ...playwright.configs['flat/recommended'],\n    files: ['tests/**/*.ts'],\n    languageOptions: { parser: ts.parser },\n  },\n];", [("recommended", "a ready set of rules")]),
       new("Now a test with a bug.", "tests/lint.spec.ts"),
       type_("Look carefully. The assertion has no await.",
             IMPORT + "\n\ntest('title', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  expect(page).toHaveTitle(/Playwright/);\n});", [("no await", "the bug")], "Find the bug"),
       run("ESLint points at the exact line. Missing playwright await.", "npx eslint tests/lint.spec.ts", "missing-playwright-await", [("npx eslint", "check the file")]),
       edit("Add the await.", "toHaveTitle", "await expect(page).toHaveTitle(/Playwright/);"),
       run("No output means no problems. We print a line to confirm.", "npx eslint tests/lint.spec.ts; echo CLEAN", "CLEAN"),
       run("And the test passes.", cmd("lint.spec.ts"), "1 passed")],
      ["Lint before you commit.", "missing await is the classic bug.", "Run the linter in CI too."], "leave test.only in a file and lint it.")

video(45, "Playwright CI/CD With GitHub Actions, Sharding and Docker", "CI/CD",
      ("PLAYWRIGHT", "GITHUB ACTIONS", "CI / CD", "run on every push"), "playwright github actions, ci cd, docker playwright, pipeline",
      "Hi! Tests on your laptop protect only you. Let a server run them on every change.",
      "Pipeline words", [("CI means a server runs checks on every change.", "CI: automatic checks"), ("A workflow is the list of steps.", "Workflow: the steps"), ("A runner is the machine that runs them.", "Runner: the machine")],
      [part(19, 7, 12)], ["The workflow file lives in .github/workflows.", "npm ci installs exactly.", "Upload the report even on failure."], "push to GitHub and read the run.")

_files, _purchase = part(21, 15)
video(46, "Real-World Playwright Project: End to End Without AI", "A real\nproject",
      ("PLAYWRIGHT", "REAL PROJECT", "End To End", "start to finish"), "playwright project, end to end testing, real time project, automation framework",
      "Welcome! Time to put everything together on one application, by hand, the way you'd do it at work.",
      "The plan", [("Understand the journey we must protect.", "Understand the journey"), ("Build a page object and tests.", "Build pages and tests"), ("Include negative cases, then run, trace and report.", "Negative cases, run, report")],
      [window("First, know the application. Codegen shows the shop and suggests locators.", "npx playwright codegen https://www.saucedemo.com", r".*Playwright Inspector.*", 14, [("explore first", "know the app")], "Explore"),
       close("Our journey: log in, add a product, check out, finish, and see the thank you message."),
       note("This site marks elements with a data test attribute, so we tell Playwright to use it as the test id.", [("data-test", "testing attribute")]),
       show("Inside use, we add the test id attribute.", "playwright.config.ts", "use: {", 1),
       edit("Get by test id now reads data test.", "// baseURL:", "testIdAttribute: 'data-test',"),
       (_files, [dict(s, say="It failed. Read the error. We expected thank you for your order, but the site adds an exclamation mark. The application is right, and our expected text was wrong.") if s["do"] == "note" and "AI or a human" in s["say"] else s for s in _purchase])],
      ["Requirement first, code second.", "Page objects plus clear assertions.", "Check stability, browsers and reports."], "automate logout and a two item order.")
