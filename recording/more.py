"""Version 2 of the course: missing topics, line-by-line read-throughs, a break-and-fix exercise and a longer real project."""
import re

import content_more_b  # noqa: F401
import content_sample  # noqa: F401
from content import edit, new, note, run, show, type_
from content_more_a import IMPORT, LESSONS as A, SLOW, close, cmd, watch, window
from extras import COMMENT, EXTRAS
from plan import PLAN, part, video


# ------------------------------------------------------------ plain-language reading of one line
def words(name):
    return re.sub(r"([a-z])([A-Z])", r"\1 \2", name).replace("_", " ").lower()


def spoken(value):
    return re.sub(r"https?://(www\.)?", "", value.strip("'\"`/")).rstrip("/")


def target(code):
    name = None
    if m := re.search(r"getByRole\('(\w+)'(?:, \{ name: ['/]([^'/]*)['/])?", code):
        name = f"the {m[2]} {m[1]}" if m[2] else f"the {m[1]}"
    for pattern, text in ((r"getByLabel\('([^']*)'", "the field labelled {}"), (r"getByPlaceholder\('([^']*)'", "the {} box"),
                          (r"getByText\('([^']*)'", "the text {}"), (r"getByTestId\('([^']*)'", "the element with test id {}"),
                          (r"getByAltText\('([^']*)'", "the image described as {}"), (r"getByTitle\('([^']*)'", "the element titled {}"),
                          (r"\.?locator\('([^']*)'", "the element matched by the selector {}")):
        if not name and (m := re.search(pattern, code)):
            name = text.format(m[1])
    if not name:
        m = re.match(r"\s*(?:await )?(?:expect(?:\.soft|\.poll)?\()?([A-Za-z]\w*)", code)
        name = "the page" if not m or m[1] == "page" else words(m[1])
    if m := re.search(r"filter\(\{ (has\w*): '([^']*)'", code):
        name += f", keeping the one {'without' if 'Not' in m[1] else 'with'} the text {m[2]}"
    for suffix, text in ((".first()", "the first of "), (".last()", "the last of ")):
        if suffix in code:
            name = text + name
    return name


CHECKS = {"toBeVisible": "is visible", "toBeHidden": "is hidden", "toHaveText": "has the text {}", "toContainText": "contains {}",
          "toHaveCount": "matches exactly {} elements", "toHaveValue": "has the value {}", "toHaveValues": "has the chosen values",
          "toHaveURL": "has an address matching {}", "toHaveTitle": "has a title matching {}", "toBeChecked": "is ticked",
          "toBeEnabled": "is enabled", "toBeDisabled": "is disabled", "toHaveAttribute": "has the expected attribute",
          "toHaveClass": "has the expected class", "toBe": "equals {}", "toEqual": "equals the expected list", "toBeNull": "is empty",
          "toBeTruthy": "is true", "toBeFalsy": "is false", "toBeAttached": "exists on the page"}
ACTIONS = {"click": "Click {t}.", "dblclick": "Double click {t}.", "check": "Tick {t}.", "uncheck": "Untick {t}.", "hover": "Move the mouse over {t}.",
           "fill": "Type {v} into {t}.", "pressSequentially": "Type {v} into {t}, one key at a time.", "press": "Press {v}.",
           "selectOption": "Choose from {t}.", "clear": "Empty {t}.", "setInputFiles": "Attach a file to {t}.", "dragTo": "Drag {t} onto the target.",
           "screenshot": "Take a screenshot.", "setContent": "Build a small practice page inside the browser.", "close": "Close {t}.",
           "goBack": "Go back one page.", "goForward": "Go forward again.", "reload": "Reload the page."}


def explain(line):
    code = line.strip()
    if m := re.match(r"test(?:\.(\w+))?\(['`]([^'`]*)['`]", code):
        kind = {"skip": "This test is skipped", "fixme": "This test is marked to be repaired", "fail": "This test is expected to fail",
                "only": "Only this test will run", "describe": "This group is called"}.get(m[1], "This test is called")
        return f"{kind}, {m[2]}."
    if code.startswith("test.beforeEach"):
        return "Everything in this block runs before each test."
    if m := re.match(r"await expect.*?\)\.(not\.)?(to\w+)\((.*?)\)?(?:, \{ timeout.*)?\);", code):
        value = spoken(m[3].split("', ")[0]) if m[3] else ""
        check = CHECKS.get(m[2])
        return check and f"Check that {target(code)} {'does not pass this: it ' if m[1] else ''}{check.format(value)}."
    if m := re.match(r"expect\((.*)\)\.(to\w+)\((.*)\);", code):
        check = CHECKS.get(m[2])
        return check and f"Check that {words(m[1].split('.')[-1].split('(')[0] or 'the result')} {check.format(spoken(m[3]))}."
    if m := re.match(r"await page\.goto\((.*)\);", code):
        return f"Open {spoken(m[1]) if m[1][0] in chr(39) + chr(96) else 'the address'}, and wait for it to load."
    if m := re.match(r"await .*?\.(\w+)\((.*)\);", code):
        if m[1] in ACTIONS:
            return ACTIONS[m[1]].format(t=target(code), v=spoken(m[2].split("', ")[0]) or "the value")
    if m := re.match(r"(const|let) (\w+)(?::[^=]+)? = (.+?);?$", code):
        if "getBy" in m[3] or "locator(" in m[3]:
            return f"Remember {target(m[3])}, under the name {words(m[2])}."
        if m[3].startswith("await "):
            return f"Wait for the result, and store it as {words(m[2])}."
        return f"Store a value under the name {words(m[2])}."
    if m := re.match(r"console\.log\((.*)\);", code):
        return "Print the result in the terminal."
    if code.startswith("return "):
        return "Hand the result back to whoever called this."
    return None


# ------------------------------------------------------------ add the read-through and the break-and-fix exercise
def enrich(spec):
    files, current, out, read_before = dict(spec.get("files", {})), None, [], False
    for step in spec["steps"]:
        out.append(step)
        do = step["do"]
        if do == "new":
            current, files[step["path"]] = step["path"], ""
        elif do == "show":
            current = step["path"]
        elif do == "edit" and current in files:
            lines = files[current].split("\n")
            i = next(i for i, line in enumerate(lines) if step["needle"] in line)
            lines[i] = lines[i][:len(lines[i]) - len(lines[i].lstrip())] + step["text"]
            files[current] = "\n".join(lines)
        elif do == "type" and current:
            start = files.get(current, "").count("\n")
            files[current] = files.get(current, "") + step["code"]
            if not current.endswith(".ts"):
                continue
            found = [(n, explain(line)) for n, line in enumerate(files[current].split("\n")[start:], start + 1)]
            found = [(n, text) for n, text in found if text]
            if len(found) < 2:
                continue
            for i, (n, text) in enumerate(found[:9]):
                if not i:
                    text = ("Let's read it back slowly, line by line. " if not read_before else "Reading it back. ") + text
                out.append(dict(do="show", say=text, path=current, needle=None, line=n, lines=1, card=None, chapter=None))
            read_before = True
    if not any(s.get("expect") == "1 failed" or "failed" in s.get("expect", "") for s in out):
        out = break_and_fix(out, files)
    return out


def break_and_fix(steps, files):
    runs = [s for s in steps if s["do"] == "run" and re.search(r"([\w-]+\.spec\.ts)", s["command"]) and " -g " not in s["command"]]
    for command in reversed(runs):
        path = "tests/" + re.search(r"([\w-]+\.spec\.ts)", command["command"])[1]
        inside = False
        for n, line in enumerate(files.get(path, "").split("\n"), 1):
            if line.lstrip().startswith("test"):
                inside = bool(re.match(r"\s*test\(", line))
            if not inside or ".not." in line or "expect" not in line or files[path].index(line.strip()) < files[path].index(line):
                continue
            for pattern, wrong in ((r"(to(?:Have|Contain)Text\(')[^']*'", r"\g<1>Something else'"), (r"(toHaveValue\(')[^']+'", r"\g<1>Something else'"),
                                   (r"(toHaveCount\()[1-9]\d*", r"\g<1>99"), (r"(toHaveTitle\()/[^/]*/", r"\g<1>/Something else/")):
                broken = re.sub(pattern, wrong, line.strip(), count=1)
                if broken == line.strip():
                    continue
                name = path.split("/")[-1]
                exercise = [
                    dict(do="show", say="Now let's break it on purpose, so you know what a failure looks like. This is the check I'll change.", path=path, needle=None, line=n, lines=1, card=None, chapter="Break it, read it, fix it"),
                    edit("I deliberately expect something that is wrong.", line.strip(), broken),
                    run("Run it. It fails, as it should. Read the message from the top. It names the test, shows what was expected, what was really there, and points to the line.", cmd(name), "failed", [("Expected / Received", "wanted vs actual")]),
                    edit("The application was right, and our expectation was wrong. So we put the correct value back.", broken, line.strip()),
                    run("Run it once more, and it's green again. Read, understand, then fix. Never change code before reading the error.", cmd(name), "passed"),
                ]
                end = len(steps) - 1 if steps[-1]["do"] == "slides" else len(steps)
                return steps[:end] + exercise + steps[end:]
    return steps


# ------------------------------------------------------------ missing topics
HEAD = IMPORT + "\nimport { pathToFileURL } from 'url';" + SLOW
OPEN = "\n\ntest.beforeEach(async ({{ page }}) => {{\n  await page.goto(pathToFileURL('{}').href);\n}});"


def topic(key, title, name, big, tags, hook, points, steps, recap, practice, mistakes, question, **more):
    EXTRAS[key] = (*mistakes, *question)
    video(key, title, name, ("PLAYWRIGHT", big, "Step by step", "explained slowly"), tags, hook, "Key ideas", points, steps, recap, practice, **more)


def spec_file(say, path, chapter, *chunks):
    return [new(say, path, chapter=chapter)] + [type_(text, code, card) for text, code, card in chunks]


topic(101, "Playwright Locator Methods: count, all, filter, and, or and More", "Every locator\nmethod", "ALL LOCATORS",
      "playwright locator methods, count, all, allTextContents, filter, and or locator",
      "Welcome! You can find elements now. Today we learn everything a locator can do once you have it.",
      [("Some methods count and collect elements.", "Count and collect"), ("Some read information from an element.", "Read text and attributes"), ("Some combine locators.", "Combine: filter, and, or")],
      spec_file("Create methods dot spec dot T S.", "tests/methods.spec.ts", "Count and collect",
                ("A small product list of our own, so you can see every result clearly.", IMPORT + "\n\ntest.beforeEach(async ({ page }) => {\n  await page.setContent(`<ul>\n    <li data-id=\"1\"><span>Apple</span> <button>Buy</button></li>\n    <li data-id=\"2\"><span>Banana</span> <b>Sold out</b></li>\n    <li data-id=\"3\"><span>Cherry</span> <button>Buy</button></li>\n  </ul>`);\n});", [("setContent", "our practice page")]),
                ("Count gives the number of matches. All text contents reads every one. And all gives a list of locators that we can loop over.", "\n\ntest('count and collect', async ({ page }) => {\n  const items = page.getByRole('listitem');\n  expect(await items.count()).toBe(3);\n  expect(await page.locator('li span').allTextContents()).toEqual(['Apple', 'Banana', 'Cherry']);\n  for (const item of await items.all()) {\n    console.log(await item.innerText());\n  }\n});", [("count()", "how many"), ("allTextContents()", "text of all"), ("all()", "loop over them")]))
      + [run("Run it. The loop printed every product.", cmd("methods.spec.ts"), "1 passed")]
      + [type_("Now reading one element. Text content, inner text, get attribute, and is visible.", "\n\ntest('read one element', async ({ page }) => {\n  const first = page.getByRole('listitem').first();\n  expect(await first.locator('span').textContent()).toBe('Apple');\n  expect(await first.getAttribute('data-id')).toBe('1');\n  expect(await first.isVisible()).toBeTruthy();\n  await expect(page.getByRole('listitem').nth(1)).toContainText('Banana');\n});", [("textContent()", "read text"), ("getAttribute()", "read an attribute"), ("isVisible()", "true or false")], "Read from an element"),
         type_("Filter can ask what an item has inside, or does not have. And combines two conditions on the same element. Or accepts either one.", "\n\ntest('combine locators', async ({ page }) => {\n  const items = page.getByRole('listitem');\n  const buy = page.getByRole('button', { name: 'Buy' });\n  await expect(items.filter({ has: buy })).toHaveCount(2);\n  await expect(items.filter({ hasNot: buy })).toContainText('Banana');\n  await expect(items.filter({ hasNotText: 'Sold out' })).toHaveCount(2);\n  await expect(page.getByRole('button').and(page.getByText('Buy'))).toHaveCount(2);\n  await expect(page.getByText('Sold out').or(page.getByText('Coming soon'))).toBeVisible();\n});", [("has / hasNot", "by inner element"), ("and()", "both must match"), ("or()", "either may match")], "filter, and, or"),
         type_("Last, wait for, which waits for a state, and highlight, which draws a box around a locator while you debug.", "\n\ntest('wait and highlight', async ({ page }) => {\n  const cherry = page.getByText('Cherry');\n  await cherry.waitFor({ state: 'visible' });\n  await cherry.highlight();\n  await expect(cherry).toBeVisible();\n});", [("waitFor()", "wait for a state"), ("highlight()", "see what it matches")], "waitFor and highlight"),
         run("All three new tests pass, four in total.", cmd("methods.spec.ts"), "4 passed")],
      ["count, all and allTextContents work on many elements.", "textContent, getAttribute and isVisible read one.", "filter, and, or narrow or widen a locator."], "list only the products you can buy.",
      ("Reading text and comparing it yourself, when a web assertion would retry for you.", "Using all before the list has finished loading."), ("What is the difference between count and to have count?", "Count returns a number immediately. To have count keeps retrying until it matches."))

RADIO = """<h3>Delivery</h3>
<label><input type="radio" name="d" checked> Standard</label>
<label><input type="radio" name="d"> Express</label>
<label><input type="radio" name="d" disabled> Drone</label>
<h3>Extras</h3>
<label><input type="checkbox"> Gift wrap</label>
<label><input type="checkbox"> Insurance</label>
<label><input type="checkbox"> Newsletter</label>
"""
topic(102, "Playwright Radio Buttons and Checkboxes in Depth", "Radio buttons\nand checkboxes", "CHECKBOXES",
      "playwright radio button, checkbox, setChecked, isChecked, select all checkboxes",
      "Hi! Let's master radio buttons and checkboxes, including selecting all of them in a loop.",
      [("A radio group allows exactly one choice.", "Radio: one choice"), ("Checkboxes allow any number.", "Checkbox: many choices"), ("Disabled controls cannot be used.", "Disabled: not usable")],
      [show("Here is our practice form, three delivery radios, one of them disabled, and three checkboxes.", "choices.html", "<h3>Delivery", 8, None, "The practice form")]
      + spec_file("Create choices dot spec dot T S.", "tests/choices.spec.ts", "Radio buttons",
                  ("The imports, and open our page before every test.", HEAD + OPEN.format("choices.html"), None),
                  ("First check the default, then choose another, and confirm the first one is cleared.", "\n\ntest('radio buttons', async ({ page }) => {\n  await expect(page.getByLabel('Standard')).toBeChecked();\n  await page.getByLabel('Express').check();\n  await expect(page.getByLabel('Express')).toBeChecked();\n  await expect(page.getByLabel('Standard')).not.toBeChecked();\n  await expect(page.getByLabel('Drone')).toBeDisabled();\n});", [("check()", "choose"), ("toBeDisabled()", "cannot be used")]))
      + [watch("Watch the selection move.", "choices.spec.ts", "1 passed"),
         type_("Now every checkbox. We take all of them, tick each in a loop, and count the ticked ones with the checked selector.", "\n\ntest('tick all checkboxes', async ({ page }) => {\n  const boxes = page.getByRole('checkbox');\n  await expect(boxes).toHaveCount(3);\n  for (const box of await boxes.all()) {\n    await box.check();\n  }\n  await expect(page.locator('input[type=checkbox]:checked')).toHaveCount(3);\n});", [("all()", "every checkbox"), (":checked", "only the ticked ones")], "All checkboxes"),
         type_("Set checked takes true or false, which is handy when the value comes from test data. Is checked returns the current state.", "\n\ntest('set from data', async ({ page }) => {\n  const wanted = { 'Gift wrap': true, Insurance: false, Newsletter: true };\n  for (const [name, value] of Object.entries(wanted)) {\n    await page.getByLabel(name).setChecked(value);\n    expect(await page.getByLabel(name).isChecked()).toBe(value);\n  }\n});", [("setChecked()", "true or false"), ("isChecked()", "read the state")], "Data driven"),
         watch("Watch the boxes being ticked.", "choices.spec.ts", "3 passed")],
      ["check works for radios and checkboxes.", "Loop over all to tick every box.", "setChecked follows your test data."], "untick every box and assert none are checked.",
      ("Using click twice and toggling the box off again.", "Trying to uncheck a radio button. Choose another one instead."), ("How do you verify only one radio is selected?", "Assert that the chosen one is checked and the checked count in the group is one."), files={"choices.html": RADIO})

SELECT = """<label>Country
  <select>
    <option value="">Choose</option>
    <option value="au">Australia</option>
    <option value="in">India</option>
    <option value="jp">Japan</option>
    <option value="us">United States</option>
  </select>
</label>
<label>Languages
  <select multiple>
    <option>English</option>
    <option>Hindi</option>
    <option>Tamil</option>
    <option>French</option>
  </select>
</label>
"""
topic(103, "Playwright Dropdowns: Single Select and Multi Select", "Single and multi\nselect", "SELECT MENUS",
      "playwright select dropdown, multi select, selectOption, dropdown options, automation",
      "Welcome! The select element is the classic dropdown. Today we cover every way to use and verify it.",
      [("A single select holds one value.", "Single: one value"), ("A multiple select holds several.", "Multiple: several values"), ("A good test also checks the list of options.", "Verify the options too")],
      [show("Our page has one single select for the country, and one multiple select for languages.", "select.html", "<label>Country", 9, None, "The practice page")]
      + spec_file("Create select dot spec dot T S.", "tests/select.spec.ts", "Single select",
                  ("Imports and setup first.", HEAD + OPEN.format("select.html"), None),
                  ("We can choose by visible text, by the hidden value, or by position.", "\n\ntest('three ways to choose', async ({ page }) => {\n  const country = page.getByLabel('Country');\n  await country.selectOption('India');\n  await expect(country).toHaveValue('in');\n  await country.selectOption({ value: 'jp' });\n  await expect(country).toHaveValue('jp');\n  await country.selectOption({ index: 1 });\n  await expect(country).toHaveValue('au');\n});", [("label, value, index", "three ways")]))
      + [watch("Watch the value change three times.", "select.spec.ts", "1 passed"),
         type_("Now verify the options themselves. Count them, read all their texts, and check they are in alphabetical order.", "\n\ntest('check the option list', async ({ page }) => {\n  const options = page.getByLabel('Country').locator('option');\n  await expect(options).toHaveCount(5);\n  const names = (await options.allTextContents()).slice(1);\n  expect(names).toEqual([...names].sort());\n  await page.getByLabel('Country').selectOption('India');\n  await expect(page.locator('option:checked').first()).toHaveText('India');\n});", [("allTextContents()", "every option"), ("sort()", "expected order"), ("option:checked", "the chosen one")], "Verify options"),
         type_("For multi select, pass a list. To have values checks all chosen ones, and an empty list clears the selection.", "\n\ntest('multi select', async ({ page }) => {\n  const languages = page.getByLabel('Languages');\n  await languages.selectOption(['English', 'Tamil']);\n  await expect(languages).toHaveValues(['English', 'Tamil']);\n  await expect(languages.locator('option:checked')).toHaveCount(2);\n  await languages.selectOption([]);\n  await expect(languages.locator('option:checked')).toHaveCount(0);\n});", [("['a', 'b']", "choose several"), ("[]", "clear all")], "Multi select"),
         watch("Two languages get highlighted, then cleared.", "select.spec.ts", "3 passed")],
      ["selectOption accepts text, value or index.", "Verify the option list, not just the choice.", "Multi select takes an array."], "select three languages and verify them.",
      ("Clicking the options of a select one by one. Use select option.", "Forgetting that the placeholder option counts too."), ("How do you get the selected text?", "Read the checked option inside the select."), files={"select.html": SELECT})

BOOT = """<!doctype html>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<div class="p-5 d-flex gap-5">
  <div class="dropdown">
    <button class="btn btn-primary dropdown-toggle" data-bs-toggle="dropdown">Choose fruit</button>
    <ul class="dropdown-menu">
      <li><a class="dropdown-item" href="#" onclick="picked.textContent = this.textContent">Mango</a></li>
      <li><a class="dropdown-item" href="#" onclick="picked.textContent = this.textContent">Orange</a></li>
      <li><a class="dropdown-item" href="#" onclick="picked.textContent = this.textContent">Grapes</a></li>
    </ul>
  </div>
  <div class="dropdown">
    <button class="btn btn-success dropdown-toggle" data-bs-toggle="dropdown" data-bs-auto-close="outside">Skills</button>
    <div class="dropdown-menu p-3">
      <label class="d-block"><input type="checkbox"> Java</label>
      <label class="d-block"><input type="checkbox"> Python</label>
      <label class="d-block"><input type="checkbox"> TypeScript</label>
    </div>
  </div>
</div>
<h4 class="px-5">Picked: <span id="picked">none</span></h4>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
"""
topic(104, "Playwright Bootstrap and Custom Dropdowns, Single and Multi", "Bootstrap\ndropdowns", "BOOTSTRAP",
      "playwright bootstrap dropdown, custom dropdown, multi select checkbox dropdown",
      "Hi! Many modern dropdowns are not select elements at all. Select option fails on them. Here's what works.",
      [("A Bootstrap dropdown is a button plus a hidden list.", "Button plus hidden list"), ("You open it, then click the item.", "Open, then click"), ("A multi select version keeps checkboxes inside.", "Multi: checkboxes inside")],
      [show("This page uses the real Bootstrap library. Notice the button and the hidden menu. There is no select element.", "bootstrap.html", "btn-primary", 6, None, "The Bootstrap page")]
      + spec_file("Create bootstrap dot spec dot T S.", "tests/bootstrap.spec.ts", "Single choice",
                  ("Imports and setup.", HEAD + OPEN.format("bootstrap.html"), None),
                  ("Open the menu with the button, check the items are visible, click one, and verify the menu closed.", "\n\ntest('pick one fruit', async ({ page }) => {\n  const items = page.locator('.dropdown-item');\n  await expect(items.first()).toBeHidden();\n  await page.getByRole('button', { name: 'Choose fruit' }).click();\n  await expect(items).toHaveCount(3);\n  await items.filter({ hasText: 'Orange' }).click();\n  await expect(page.locator('#picked')).toHaveText('Orange');\n});", [("click to open", "then click the item"), ("filter", "find by name")]))
      + [watch("Watch the menu open and close.", "bootstrap.spec.ts", "1 passed"),
         type_("For the checkbox dropdown, open it once, tick what you need, and press Escape to close.", "\n\ntest('pick many skills', async ({ page }) => {\n  await page.getByRole('button', { name: 'Skills' }).click();\n  await page.getByLabel('Java').check();\n  await page.getByLabel('TypeScript').check();\n  await expect(page.locator('input:checked')).toHaveCount(2);\n  await page.keyboard.press('Escape');\n  await expect(page.getByLabel('Java')).toBeHidden();\n});", [("stays open", "auto close outside"), ("Escape", "close the menu")], "Multi choice"),
         watch("Two skills ticked, then the menu closes.", "bootstrap.spec.ts", "2 passed")],
      ["selectOption works only on select elements.", "Open the dropdown before using its items.", "Checkbox dropdowns stay open until closed."], "pick all three skills in a loop.",
      ("Using select option on a Bootstrap dropdown.", "Clicking an item before opening the menu."), ("How do you automate a custom dropdown?", "Click the trigger, wait for the list, then click the option by role or text."), files={"bootstrap.html": BOOT})

PAGED = """<table>
  <thead><tr><th>Product</th><th>Price</th></tr></thead>
  <tbody></tbody>
</table>
<button id="prev">Previous</button> <span id="info"></span> <button id="next">Next</button>
<script>
  const data = [['Pen', 10], ['Book', 120], ['Bag', 450], ['Lamp', 300], ['Mouse', 250], ['Desk', 900], ['Chair', 700]];
  let page = 0;
  function draw() {
    document.querySelector('tbody').innerHTML = data.slice(page * 3, page * 3 + 3).map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('');
    info.textContent = `Page ${page + 1} of 3`;
    next.disabled = page === 2;
    prev.disabled = page === 0;
  }
  next.onclick = () => { page++; draw(); };
  prev.onclick = () => { page--; draw(); };
  draw();
</script>
"""
topic(105, "Playwright Dynamic Web Tables and Pagination", "Dynamic tables\nand pages", "PAGINATION",
      "playwright dynamic table, pagination, web table automation, loop pages",
      "Welcome! Real tables change and spread over many pages. Let's search and total them properly.",
      [("A dynamic table is built by code, so rows change.", "Rows change"), ("Pagination splits rows into pages.", "Pages of rows"), ("We loop until the next button is disabled.", "Loop until Next is disabled")],
      [show("This page builds a table with code, three rows per page, with previous and next buttons.", "paged.html", "const data", 3, None, "The paginated table")]
      + spec_file("Create paged dot spec dot T S.", "tests/paged.spec.ts", "Search all pages",
                  ("Imports and setup.", HEAD + OPEN.format("paged.html"), None),
                  ("To find a product on any page, check the current page, and if it is not there, click next.", "\n\ntest('find a product on any page', async ({ page }) => {\n  const row = page.getByRole('row', { name: 'Desk' });\n  while (await row.count() === 0) {\n    await page.getByRole('button', { name: 'Next' }).click();\n  }\n  await expect(row.getByRole('cell').nth(1)).toHaveText('900');\n});", [("while", "repeat until found"), ("count() === 0", "not on this page")]))
      + [watch("Watch it page forward until the desk appears.", "paged.spec.ts", "1 passed"),
         type_("Now total every price across all pages. Read the price cells, add them, and move on while next is enabled.", "\n\ntest('total of all prices', async ({ page }) => {\n  const next = page.getByRole('button', { name: 'Next' });\n  let total = 0;\n  while (true) {\n    const prices = await page.locator('tbody td:nth-child(2)').allTextContents();\n    total += prices.reduce((sum, price) => sum + Number(price), 0);\n    if (await next.isDisabled()) break;\n    await next.click();\n  }\n  expect(total).toBe(2730);\n});", [("reduce", "add the prices"), ("isDisabled()", "last page")], "Total across pages"),
         watch("All three pages are read.", "paged.spec.ts", "2 passed")],
      ["Loop through pages with the Next button.", "Stop when Next is disabled.", "Read columns with allTextContents."], "find the cheapest product across pages.",
      ("Reading only the first page and calling it complete.", "Using fixed row numbers in a table that changes."), ("How do you handle pagination?", "Loop: read the page, and click next until it is disabled."), files={"paged.html": PAGED})

topic(106, "Playwright Tabs, Popups and Multiple Windows", "Tabs, popups\nand windows", "TABS + POPUPS",
      "playwright tabs, popup window, multiple tabs, context pages, new window",
      "Hi! Links that open new tabs and popup windows confuse many testers. Let's make them easy.",
      [("Every tab or popup is its own page object.", "Each tab is a page"), ("They all belong to one context.", "One context holds them"), ("Start waiting before you click.", "Wait first, then click")],
      spec_file("Create tabs dot spec dot T S.", "tests/tabs.spec.ts", "A new tab",
                ("Our page has a link that opens a new tab, and a button that opens a popup window.", IMPORT + SLOW + "\n\ntest.beforeEach(async ({ page }) => {\n  await page.setContent(`<a href=\"https://playwright.dev/\" target=\"_blank\">Docs</a>\n    <button onclick=\"window.open('https://www.saucedemo.com/', 'shop', 'width=600,height=600')\">Shop</button>`);\n});", [("target=_blank", "opens a new tab")]),
                ("We start listening for a new page, click the link, and then use the new tab like any page.", "\n\ntest('work in the new tab', async ({ page, context }) => {\n  const waiting = context.waitForEvent('page');\n  await page.getByRole('link', { name: 'Docs' }).click();\n  const docs = await waiting;\n  await expect(docs).toHaveTitle(/Playwright/);\n  expect(context.pages().length).toBe(2);\n  await docs.close();\n  expect(context.pages().length).toBe(1);\n});", [("waitForEvent('page')", "catch the tab"), ("context.pages()", "all open tabs")]))
      + [watch("A second tab opens and closes.", "tabs.spec.ts", "1 passed"),
         type_("A popup window is caught with the popup event on the page that opened it. We log in inside the popup, then return.", "\n\ntest('use a popup window', async ({ page }) => {\n  const waiting = page.waitForEvent('popup');\n  await page.getByRole('button', { name: 'Shop' }).click();\n  const shop = await waiting;\n  await shop.getByPlaceholder('Username').fill('standard_user');\n  await shop.getByPlaceholder('Password').fill('secret_sauce');\n  await shop.getByRole('button', { name: 'Login' }).click();\n  await expect(shop.getByText('Products')).toBeVisible();\n  await shop.close();\n  await page.bringToFront();\n  await expect(page.getByRole('button', { name: 'Shop' })).toBeVisible();\n});", [("popup", "a new window"), ("bringToFront()", "switch back")], "A popup window"),
         watch("Watch the popup log in and close.", "tabs.spec.ts", "2 passed")],
      ["context.waitForEvent catches new tabs.", "page.waitForEvent popup catches popups.", "Each page is used independently."], "open both and assert three pages.",
      ("Clicking first and waiting afterwards.", "Using the old page object to find things in the new tab."), ("How do you switch between tabs?", "Keep a variable for each page. Bring to front only affects what is visible."))

topic(107, "Playwright Annotations and Tags: skip, fixme, fail, slow, only", "Annotations\nand tags", "ANNOTATIONS",
      "playwright annotations, tags, test.skip, test.fixme, test.fail, grep",
      "Welcome! Annotations tell Playwright how to treat a test, and tags let you choose which tests run.",
      [("Skip and fixme leave a test out.", "skip and fixme: do not run"), ("Fail expects a failure, slow gives more time.", "fail and slow"), ("Tags are labels that start with the at sign.", "Tags: @smoke, @regression")],
      spec_file("Create marks dot spec dot T S.", "tests/marks.spec.ts", "Annotations",
                ("A normal test first, then one that we skip only on firefox, with a reason.", IMPORT + "\n\ntest('normal test', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  await expect(page).toHaveTitle(/Playwright/);\n});\n\ntest('not for firefox', async ({ browserName }) => {\n  test.skip(browserName === 'firefox', 'feature not supported there');\n});", [("test.skip(condition)", "skip with a reason")]),
                ("Fixme is for a broken test you will repair. Fail says this one is expected to fail, for a known bug. Slow triples the timeout.", "\n\ntest.fixme('broken, repair later', async () => {});\n\ntest('known bug', async () => {\n  test.fail();\n  expect(1 + 1).toBe(3);\n});\n\ntest('big report', async () => {\n  test.slow();\n});", [("fixme", "to be repaired"), ("fail()", "expected failure"), ("slow()", "3x timeout")]))
      + [run("Read the summary. The fixme test is listed as skipped. The firefox rule does not apply here, because we are on chromium, so that test runs. And the known bug counts as passed, because it failed as expected.", cmd("marks.spec.ts"), "1 skipped"),
         type_("Now tags, and an annotation that links a ticket number into the report.", "\n\ntest('login works', { tag: '@smoke' }, async () => {});\n\ntest('search works', { tag: ['@smoke', '@regression'] }, async () => {});\n\ntest('export works', {\n  tag: '@regression',\n  annotation: { type: 'issue', description: 'BUG-42' },\n}, async () => {});", [("tag", "label the test"), ("annotation", "extra info in reports")], "Tags"),
         run("Grep runs only matching tags. Smoke has two tests.", cmd("marks.spec.ts", " --grep '@smoke'"), "2 passed", [("--grep", "only matching")]),
         run("Grep invert runs everything except that tag.", cmd("marks.spec.ts", " --grep-invert '@regression'"), "passed", [("--grep-invert", "all but these")]),
         type_("Finally only. It runs just this test, which is useful while writing it.", "\n\ntest.only('work in progress', async () => {});", [("test.only", "just this one")], "only"),
         run("Only one test ran.", cmd("marks.spec.ts"), "1 passed"),
         edit("Always remove only before committing. We turn it back into a normal test.", "test.only(", "test('work in progress', async () => {});"),
         run("Everything runs again.", cmd("marks.spec.ts"), "1 skipped")],
      ["skip, fixme, fail and slow change how a test runs.", "Tags with grep select tests.", "Never commit test.only."], "tag two tests as regression and run them.",
      ("Committing test only, so the rest never runs.", "Skipping tests without writing a reason."), ("What is the difference between skip and fixme?", "Both do not run. Fixme says the test is broken and needs repair."))

topic(108, "Playwright Parallel Execution: Workers, Parallel and Serial Mode", "Parallel and\nserial", "PARALLEL RUNS",
      "playwright parallel, workers, fullyParallel, serial mode, faster tests",
      "Hi! Running tests one by one is slow. Today we run them side by side, and learn when not to.",
      [("A worker is a separate process running tests.", "Worker: a test process"), ("Fully parallel lets tests in one file run together.", "fullyParallel"), ("Serial mode runs them in order, and stops after a failure.", "Serial: in order")],
      spec_file("Create parallel dot spec dot T S.", "tests/parallel.spec.ts", "Workers",
                ("Four tests, each waiting two seconds. The fixed wait is only to make the timing visible. Never do that in real tests.", IMPORT + "\n\nfor (const n of [1, 2, 3, 4]) {\n  test(`job ${n}`, async ({ page }, testInfo) => {\n    console.log('job', n, 'runs in worker', testInfo.workerIndex);\n    await page.waitForTimeout(2000);\n    expect(n).toBeGreaterThan(0);\n  });\n}", [("workerIndex", "which process"), ("waitForTimeout", "demo only")]))
      + [run("With one worker they run one after another. Note the total time.", cmd("parallel.spec.ts", " --workers=1"), "4 passed", [("--workers=1", "one at a time")]),
         run("With four workers they run together, and the total time drops sharply.", cmd("parallel.spec.ts", " --workers=4"), "4 passed", [("--workers=4", "four at once")])]
      + spec_file("Now serial mode. Create serial dot spec dot T S.", "tests/serial.spec.ts", "Serial mode",
                  ("Serial is for steps that truly depend on each other. Here the first one fails on purpose.", IMPORT + "\n\ntest.describe.configure({ mode: 'serial' });\n\ntest('step one', async () => {\n  expect('ready').toBe('done');\n});\n\ntest('step two', async () => {});\n\ntest('step three', async () => {});", [("mode: 'serial'", "in order")]))
      + [run("Step one failed, so the others did not run.", cmd("serial.spec.ts"), "did not run"),
         edit("Fix the first step.", "expect('ready')", "expect('ready').toBe('ready');"),
         run("Now all three run, in order.", cmd("serial.spec.ts"), "3 passed")],
      ["Workers run tests in parallel.", "Independent tests are safe to parallelise.", "Use serial only when unavoidable."], "compare two and three workers.",
      ("Sharing one user account between parallel tests.", "Using serial mode to hide dependencies."), ("How do you control parallelism?", "With the workers setting, fully parallel in the config, and describe configure."))

topic(109, "Playwright Flaky Tests and Retries: Find and Fix Them", "Flaky tests\nand retries", "FLAKY TESTS",
      "playwright flaky test, retries, repeat-each, fail on flaky tests",
      "Welcome! A flaky test passes sometimes and fails sometimes. Teams stop trusting them. Let's deal with it.",
      [("Flaky means the result changes without any code change.", "Flaky: random results"), ("A retry runs a failed test again.", "Retry: run again"), ("Retries reveal flakiness. They do not cure it.", "Retries do not fix it")],
      spec_file("Create flaky dot spec dot T S.", "tests/flaky.spec.ts", "See a flaky test",
                ("To show it reliably, this test fails on the first attempt and passes on a retry.", IMPORT + "\n\ntest('sometimes fails', async ({}, testInfo) => {\n  expect(testInfo.retry).toBeGreaterThan(0);\n});", [("testInfo.retry", "attempt number")]))
      + [run("Without retries it simply fails.", cmd("flaky.spec.ts"), "1 failed"),
         run("With two retries, Playwright calls it flaky. That is a warning.", cmd("flaky.spec.ts", " --retries=2"), "1 flaky", [("--retries=2", "up to two more tries")]),
         run("In a pipeline you can refuse flaky results.", cmd("flaky.spec.ts", " --retries=2 --fail-on-flaky-tests"), "1 flaky", [("--fail-on-flaky-tests", "treat as failure")])]
      + spec_file("Now a real cause. Create timing dot spec dot T S.", "tests/timing.spec.ts", "A real cause",
                  ("The text arrives after a delay. Reading it once and comparing is the typical mistake.", IMPORT + "\n\ntest.beforeEach(async ({ page }) => {\n  await page.setContent(`<h1>Loading</h1><script>\n    setTimeout(() => document.querySelector('h1').textContent = 'Ready', 1500);\n  </script>`);\n});\n\ntest('status is ready', async ({ page }) => {\n  expect(await page.getByRole('heading').textContent()).toBe('Ready');\n});", [("textContent()", "reads only once")]))
      + [run("It fails, because it read too early.", cmd("timing.spec.ts"), "1 failed"),
         edit("The fix is a web assertion, which keeps checking.", "textContent())", "await expect(page.getByRole('heading')).toHaveText('Ready');"),
         run("Green. Now prove it is stable by repeating it five times.", cmd("timing.spec.ts", " --repeat-each=5"), "5 passed", [("--repeat-each=5", "stability check")])],
      ["Flaky results point to a real problem.", "Fix timing with web assertions.", "Use repeat-each to prove stability."], "repeat your own test twenty times.",
      ("Raising retries until the pipeline turns green.", "Adding fixed sleeps as a cure."), ("What causes flaky tests?", "Timing, shared data, test order, and unstable environments."))

topic(110, "Record Playwright Tests With Codegen and Record Video", "Record your\ntests", "CODEGEN + VIDEO",
      "playwright codegen, record test, record video, test generator",
      "Hi! Playwright can write code while you click, and it can film your test run. Let's use both.",
      [("Codegen records your actions as code.", "Codegen: actions become code"), ("It can imitate a phone or a screen size.", "Devices and sizes"), ("Video recording films the test itself.", "Video: film the run")],
      [window("Codegen opens a browser and the Inspector. Whatever you do in the browser appears as code.", "npx playwright codegen https://demo.playwright.dev/todomvc", r".*Playwright Inspector.*", 14, [("codegen", "record a test")], "Record with codegen"),
       close("In the Inspector toolbar you can also add assertions, for visibility, text and value, by clicking the element."),
       window("The same, but as a phone. The device option sets the screen and touch.", "npx playwright codegen --device='iPhone 13' https://playwright.dev", r".*Playwright Inspector.*", 12, [("--device", "record as a phone")], "Record as a phone"),
       close("Recorded code is a first draft. Rename the test, add assertions, and remove extra clicks.")]
      + spec_file("Here is a cleaned up recording, with video switched on. Create recorded dot spec dot T S.", "tests/recorded.spec.ts", "Record video",
                  ("Video on films every test in this file.", IMPORT + "\n\ntest.use({ video: 'on', launchOptions: { slowMo: 800 } });\n\ntest('add two todos', async ({ page }) => {\n  await page.goto('https://demo.playwright.dev/todomvc');\n  const box = page.getByPlaceholder('What needs to be done?');\n  await box.fill('Buy milk');\n  await box.press('Enter');\n  await box.fill('Call home');\n  await box.press('Enter');\n  await expect(page.getByTestId('todo-title')).toHaveCount(2);\n});", [("video: 'on'", "film the test")]))
      + [run("Run it.", cmd("recorded.spec.ts"), "1 passed"),
         run("And there is the video file inside test results.", "Get-ChildItem test-results -Recurse -Filter *.webm", "video.webm", [("*.webm", "the recorded video")]),
         note("In the config you would normally use retain on failure, so that only failed tests keep their video.", [("retain-on-failure", "keep only failures")])],
      ["Codegen writes a first draft.", "Clean it and add assertions.", "Video can be on, off or kept on failure."], "record a login and clean the code.",
      ("Keeping recorded code without assertions.", "Recording video for every run on the server."), ("Codegen or hand written?", "Start with codegen for locators, then structure it by hand."))

topic(111, "Playwright Browser Settings: Viewport, Locale, Location and Cookies", "Browser\nsettings", "CONTEXT OPTIONS",
      "playwright viewport, geolocation, permissions, locale, cookies, color scheme",
      "Welcome! Users have different screens, languages, places and themes. Playwright can imitate all of them.",
      [("Context options change how the browser behaves.", "Context options"), ("Permissions decide what a site may access.", "Permissions"), ("Cookies are small pieces of data the site stores.", "Cookies")],
      spec_file("Create settings dot spec dot T S.", "tests/settings.spec.ts", "Screen, language and theme",
                ("Set the window size, the language and dark mode, then ask the page what it sees.", IMPORT + "\n\ntest.use({ viewport: { width: 800, height: 600 }, locale: 'de-DE', colorScheme: 'dark' });\n\ntest('page sees our settings', async ({ page }) => {\n  await page.goto('https://example.com/');\n  expect(page.viewportSize()).toEqual({ width: 800, height: 600 });\n  expect(await page.evaluate(() => navigator.language)).toBe('de-DE');\n  expect(await page.evaluate(() => matchMedia('(prefers-color-scheme: dark)').matches)).toBe(true);\n});", [("viewport", "window size"), ("locale", "language"), ("colorScheme", "dark mode")]))
      + [run("Passed.", cmd("settings.spec.ts"), "1 passed"),
         type_("Location needs permission. We grant it, set a position, and read it back from the page.", "\n\ntest('fake location', async ({ page, context }) => {\n  await context.grantPermissions(['geolocation']);\n  await context.setGeolocation({ latitude: 12.97, longitude: 77.59 });\n  await page.goto('https://example.com/');\n  const latitude = await page.evaluate(() => new Promise<number>((done) =>\n    navigator.geolocation.getCurrentPosition((p) => done(p.coords.latitude))));\n  expect(latitude).toBe(12.97);\n});", [("grantPermissions", "allow location"), ("setGeolocation", "pretend to be there")], "Location and permissions"),
         type_("Cookies can be added before a visit, read, and cleared.", "\n\ntest('cookies', async ({ context }) => {\n  await context.addCookies([{ name: 'theme', value: 'blue', url: 'https://example.com' }]);\n  const cookies = await context.cookies();\n  expect(cookies[0].value).toBe('blue');\n  await context.clearCookies();\n  expect(await context.cookies()).toHaveLength(0);\n});", [("addCookies", "set"), ("cookies()", "read"), ("clearCookies", "remove")], "Cookies"),
         run("Three passed.", cmd("settings.spec.ts"), "3 passed")],
      ["test.use sets options for a file.", "Grant permissions before using them.", "Cookies belong to the context."], "run a page in French with a light theme.",
      ("Forgetting to grant the permission.", "Setting options after the page is already open."), ("How do you test another language?", "Set the locale option for the context."))

topic(112, "Playwright test.step, expect.poll, toPass and Custom Matchers", "Advanced\nassertions", "STEPS + POLL",
      "playwright test step, expect poll, toPass, custom matcher, attachments",
      "Hi! These are the tools experienced testers use to make reports readable and to wait for tricky conditions.",
      [("A step groups actions under a readable name.", "test.step: readable reports"), ("Poll and to pass retry your own code.", "Retry custom checks"), ("A custom matcher is your own assertion.", "Your own expect")],
      spec_file("Create advanced dot spec dot T S.", "tests/advanced.spec.ts", "Steps and attachments",
                ("Each step gets a name in the report, and we attach a note to it.", IMPORT + "\n\ntest('checkout in steps', async ({ page }, testInfo) => {\n  await test.step('open the shop', async () => {\n    await page.goto('https://www.saucedemo.com/');\n  });\n  await test.step('log in', async () => {\n    await page.getByPlaceholder('Username').fill('standard_user');\n    await page.getByPlaceholder('Password').fill('secret_sauce');\n    await page.getByRole('button', { name: 'Login' }).click();\n  });\n  await testInfo.attach('note', { body: 'logged in', contentType: 'text/plain' });\n  await expect(page.getByText('Products')).toBeVisible();\n});", [("test.step", "name a group of actions"), ("attach()", "add to the report")]))
      + [run("Passed.", cmd("advanced.spec.ts"), "1 passed"),
         type_("Poll calls a function again and again until the value is right. To pass repeats a whole block.", "\n\ntest('wait for your own condition', async () => {\n  let calls = 0;\n  const status = () => (++calls < 3 ? 'pending' : 'done');\n  await expect.poll(status).toBe('done');\n  await expect(async () => {\n    expect(++calls).toBeGreaterThan(5);\n  }).toPass({ timeout: 5000 });\n});", [("expect.poll", "retry a value"), ("toPass", "retry a block")], "Poll and toPass"),
         type_("And a custom matcher, here one that checks a price format.", "\n\nconst myExpect = expect.extend({\n  toBePrice(received: string) {\n    const pass = /^\\$\\d+\\.\\d{2}$/.test(received);\n    return { pass, message: () => `${received} should look like a price` };\n  },\n});\n\ntest('custom matcher', async () => {\n  myExpect('$29.99').toBePrice();\n});", [("expect.extend", "add a matcher"), ("pass / message", "result and reason")], "Custom matcher"),
         run("Three passed.", cmd("advanced.spec.ts"), "3 passed")],
      ["Steps make reports readable.", "expect.poll and toPass retry your logic.", "expect.extend adds your own checks."], "write a matcher for an email address.",
      ("Using poll where a normal web assertion is enough.", "Steps that are so large they explain nothing."), ("When would you use expect poll?", "When the value comes from your own function or an API, not from a locator."))

COMMENT.pop(33, None)
COMMENT[109] = "How do you deal with flaky tests?"

# ------------------------------------------------------------ the real project, extended to a full walk through
FINAL = PLAN[46]
PLAN_DOC = """# Test plan: Swag Labs

## Journey
Log in, add a product, check out, finish the order.

## Positive
1. A customer can buy the backpack.
2. Products can be sorted by price.

## Negative
1. A locked out user cannot log in.
2. Checkout needs a first name.
"""
_git = part(20, 4, 9)
extra = [
    new("Before automating, we write the test plan, as a real team would. Create test plan dot M D in a docs folder.", "docs/test-plan.md", chapter="Write the test plan"),
    type_("The journey, the positive cases, and the negative cases. Everything we automate comes from this list.", PLAN_DOC, [("test plan", "what, before how")]),
]
later = [
    new("The tests repeat the login. A fixture removes that. Create fixtures dot T S.", "tests/fixtures.ts", chapter="Add a fixture"),
    type_("Our fixture logs in and hands the shop object to the test.", "import { test as base, expect } from '@playwright/test';\nimport { Shop } from '../pages/Shop';\n\nexport const test = base.extend<{ shop: Shop }>({\n  shop: async ({ page }, use) => {\n    const shop = new Shop(page);\n    await shop.login('standard_user', 'secret_sauce');\n    await use(shop);\n  },\n});\n\nexport { expect };", [("base.extend", "our own fixture"), ("use(shop)", "give it to the test")]),
    new("Now a test that uses it.", "tests/fixture-demo.spec.ts"),
    type_("No login lines. The test asks for shop, and it is already signed in.", "import { test, expect } from './fixtures';\n\ntest('a signed in customer sees six products', async ({ shop, page }) => {\n  await expect(page.getByTestId('inventory-item')).toHaveCount(6);\n  await shop.addBackpack();\n  await expect(page.getByTestId('shopping-cart-badge')).toHaveText('1');\n});", [("({ shop, page })", "ask for fixtures")]),
    run("Passed.", cmd("fixture-demo.spec.ts"), "1 passed"),
    new("One test for many users. Create users dot spec dot T S.", "tests/users.spec.ts", chapter="Data driven login"),
    type_("A list of demo users, and a loop that creates a test for each.", IMPORT + "\nimport { Shop } from '../pages/Shop';\n\nfor (const user of ['standard_user', 'problem_user', 'performance_glitch_user']) {\n  test(`${user} can log in`, async ({ page }) => {\n    await new Shop(page).login(user, 'secret_sauce');\n    await expect(page).toHaveURL(/inventory/);\n  });\n}", [("for ... of", "one test per user")]),
    run("Three users, three tests.", cmd("users.spec.ts"), "3 passed"),
    *[dict(s) for s in A[19]["steps"][7:11]],
    note("This workflow runs on every push, installs the project, runs the tests, and keeps the report.", [("CI", "runs on every push")]),
    *_git[1],
]
body = [dict(s) for s in FINAL["steps"][:-1]]
first = next(i for i, s in enumerate(body) if s["do"] == "show")
FINAL["steps"] = body[:first] + extra + body[first:] + later + [FINAL["steps"][-1]]
FINAL["setup"] = ["git config --global user.name \"RK Learner\"", "git config --global user.email \"[REDACTED_EMAIL_ADDRESS_3]\""]

# ------------------------------------------------------------ order and numbering
PLAN[14] = dict(A[22])
ORDER = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 101, 20, 21, 22, 23, 24, 102, 103, 104, 25, 26, 105, 27, 106, 28, 29,
         30, 107, 31, 108, 109, 32, 33, 110, 34, 35, 36, 37, 38, 111, 39, 112, 40, 41, 42, 43, 44, 45, 46]
FINAL_COURSE = {}
for number, key in enumerate(ORDER, 5):
    spec = dict(PLAN[key])
    spec["title"] = re.sub(r"\(Course #\d+\)", f"(Course #{number})", spec["title"])
    thumb = tuple(f"Lesson {number}" if t.startswith("Lesson ") else t for t in spec["thumb"])
    spec.update(thumb=thumb, typing=0.12, steps=enrich(spec))
    FINAL_COURSE[number] = spec
