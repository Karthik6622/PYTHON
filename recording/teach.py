"""Teaching flow added to every lesson: look at the page first, say what comes next, comment the code, read the output."""

import re

STARTS = ("import ", "await ", "const ", "let ", "test(", "test.", "expect(", "function ", "async function ", "class ", "interface ", "for (", "type ")

WHY = {
    "goto": "The go to method opens the address and waits until the page has loaded.",
    "fill": "We use the fill method. It waits for the box, clears it, and then puts the whole value in.",
    "click": "We use the click method. Playwright first waits until the element is visible, enabled and not covered.",
    "check": "We use the check method. It ticks the control, and does nothing if it is already ticked.",
    "selectOption": "Select option is made for drop down lists. It accepts the visible text, the value or the position.",
    "hover": "Hover moves the mouse over the element without clicking.",
    "press": "Press sends one real key, such as Enter.",
    "expect": "Expect is how we verify. It keeps retrying until the condition is true, or the time runs out.",
    "filter": "Filter narrows many matches down to the one we mean.",
    "route": "Route catches a network request before it leaves the browser.",
    "request": "The request fixture talks to the server directly, without a browser page.",
    "evaluate": "Evaluate runs a small piece of code inside the page itself.",
    "waitFor": "We wait for a real condition, never for a fixed number of seconds.",
}


def intent(line, explain):
    """What the next line will do, in plain words."""
    code = line.strip()
    for pattern, text in (
            (r"^import ", "Import the tools this file needs"),
            (r"^test\.use\(", "Choose settings for every test in this file"),
            (r"^await page\.route", "Catch matching network requests"),
            (r"request\.(get|post|put|patch|delete)\(", "Send a {0} request to the server"),
            (r"^await page\.waitFor(\w+)", "Wait for the {0}"),
            (r"^await test\.step\('([^']*)'", "Open a report step named {0}"),
            (r"^await testInfo\.attach|^await info\.attach", "Attach evidence to the report"),
            (r"^(?:async )?function (\w+)", "Write a function named {0}"),
            (r"^class (\w+)", "Create a class named {0}"),
            (r"^interface (\w+)", "Describe a data shape named {0}"),
            (r"^type (\w+)", "Create a type named {0}"),
            (r"^for \(", "Loop through the items one at a time")):
        if m := re.search(pattern, code):
            return text.format(*[g.upper() if g in ("get", "post", "put", "patch", "delete") else g for g in m.groups()])
    text = explain(line)
    if not text:
        return None
    text = text.rstrip(".")
    for old, new in (("This test is called, ", "Start a test named "), ("This test is skipped, ", "Mark as skipped the test "),
                     ("This test is marked to be repaired, ", "Mark for repair the test "), ("This test is expected to fail, ", "Mark as expected to fail the test "),
                     ("Only this test will run, ", "Run only the test "), ("This group is called, ", "Start a group named "),
                     ("Everything in this block runs before each test", "Add steps that run before each test")):
        text = text.replace(old, new)
    return text


def announce(line, explain, taught):
    text = intent(line, explain)
    sentence = "Now we are going to " + text[0].lower() + text[1:] + "."
    for method, why in WHY.items():
        if method not in taught and re.search(rf"\b{method}(For\w+)?\b[\.\(]", line):
            taught.add(method)
            return f"{sentence} {why}"
    return sentence


def comment(line, explain):
    text = re.sub(r"[()\[\]{}'\"`<>]", "", intent(line, explain))
    return re.match(r"\s*", line)[0] + "// " + re.sub(r"\s+", " ", text).strip()


def split_typing(step, explain, taught):
    """One long typing step becomes: the idea, then each statement announced before it is typed, with a comment."""
    pieces, current, ticks = [], [], 0
    for line in step["code"].split("\n"):
        starts = ticks % 2 == 0 and line.strip().startswith(STARTS) and intent(line, explain) is not None
        if starts and any(x.strip() for x in current):
            pieces.append(current)
            current = []
        current.append(line)
        ticks += line.count("`")
    pieces.append(current)
    typed, inside = [], False
    for number, lines in enumerate(pieces):
        first, ticks = None, int(inside)
        for i, line in enumerate(lines):
            if ticks % 2 == 0 and line.strip().startswith(STARTS) and intent(line, explain) is not None:
                first = i
                break
            ticks += line.count("`")
        inside = (int(inside) + sum(x.count("`") for x in lines)) % 2 == 1
        say = "And the rest of this block."
        if first is not None:
            say = announce(lines[first], explain, taught)
            lines = lines[:first] + [comment(lines[first], explain)] + lines[first:]
        typed.append(dict(do="type", say=say, code=("\n" if number else "") + "\n".join(lines), card=None, chapter=None))
    if all(s["say"] == "And the rest of this block." for s in typed):
        return [step]
    return [dict(do="note", say=step["say"], card=step.get("card"), chapter=step.get("chapter"))] + typed


# ------------------------------------------------------------ look at the real page before writing code
LOCATOR = re.compile(r"\bpage\.(getByRole|getByPlaceholder|getByLabel|getByText|getByTestId|locator)\('((?:\\.|[^'\\])*)'(?:, \{ name: '([^']*)')?")
NAMES = {"getByRole": "role", "getByPlaceholder": "placeholder", "getByLabel": "label", "getByText": "text", "getByTestId": "testid", "locator": "css"}
REASON = {
    "role": "get by role, with its name, because that is what a user sees, and it survives design changes",
    "placeholder": "get by placeholder, because the grey hint inside the box identifies it clearly",
    "label": "get by label, because the field has a visible label that users read",
    "text": "get by text, because the visible words identify it",
    "testid": "the test id, because that attribute exists only for testing and rarely changes",
    "css": "a CSS selector, because there is no clearer user facing way to name it here",
}
LOGIN_PAGE = ("Username", "Password", "Login", "username", "password", "login-button", "#login-button", "#user-name", "#password", "error")


def page_source(code, base):
    if m := re.search(r"goto\(pathToFileURL\('([^']+)'\)", code):
        return {"file": m[1]}
    if m := re.search(r"goto\('(https?://[^']+)'\)", code):
        return {"url": m[1]}
    if base and (m := re.search(r"goto\('(/[^']*)'\)", code)):
        return {"url": base + m[1]}
    if m := re.search(r"setContent\(\s*(`[^`]*`|'(?:\\.|[^'\\])*')", code):
        if "${" not in m[1]:
            return {"html": m[1][1:-1].replace("\\'", "'")}
    return None


def inspection(code, seen, base, count):
    source = page_source(code, base) or ({"url": "https://www.saucedemo.com/"} if "saucedemo.com" in code else None)
    if not source or count[0] >= 4:
        return []
    shop = "saucedemo" in source.get("url", "")
    found = []
    for method, first, name in LOCATOR.findall(code):
        key = (method, first, name)
        if key in seen or "${" in first or count[0] + len(found) >= 4 or len(found) >= 3:
            continue
        seen.add(key)
        how, args = NAMES[method], [first] + ([name] if name else [])
        if how == "testid" and shop:
            how, args = "css", [f'[data-test="{first}"]']
        written = f"{method}('{first}'" + (f", {{ name: '{name}' }}" if name else "") + ")"
        inside = shop and (name or first) not in LOGIN_PAGE
        found.append((how, args, written, NAMES[method], inside, name or first))
    out = []
    for inside in (False, True):
        group = [f for f in found if f[4] == inside]
        if not group:
            continue
        out.append(dict(do="web_open", say="Before writing any code, let's open the real page in the browser and look at what we are going to automate.",
                        source=source, login=inside, card=[["Step 1", "open the page"], ["Step 2", "inspect the element"]], chapter="Inspect the page first"))
        for how, args, written, kind, _, label in group:
            count[0] += 1
            target = f"{written}#{count[0]}"
            spoken = label if re.fullmatch(r"[\w .?\-]+", label) else "this one"
            out.append(dict(do="web_show", say=f"Look at the element outlined on the screen. This is {spoken}. Our test has to work with it.",
                            target=target, how=how, args=args, card=None, chapter=None))
            out.append(dict(do="web_inspect", say="I press Control Shift C, which is the same as right click and Inspect, move over the element, and click. "
                            "The small tooltip shows its tag, its accessible name and role. Developer tools then highlights its HTML. "
                            "Read the tag name, and the attributes such as i d, name, class and data test.",
                            target=target, card=[["Ctrl+Shift+C", "inspect an element"]], chapter=None))
            proofs = ("css", "xpath") if count[0] == 1 else ("css",)
            for selector in proofs:
                say = ("In the search box of the Elements panel, I type a CSS selector for it. The number beside the box says how many elements match. "
                       "One of one means it is unique." if selector == "css" else
                       "The same element can be found with XPath, which is a path through the HTML. Again we check the number of matches.")
                if selector == proofs[-1]:
                    say += f" In our test we will write {REASON[kind]}."
                out.append(dict(do="web_prove", say=say, target=target, kind=selector, chosen=written, card=None, chapter=None))
        out.append(dict(do="web_close", say="Now we know exactly what to target, and why. Let's go back to VS Code and write it.", card=None, chapter=None))
    return out


def add_inspections(steps, base=None, files=None):
    out, seen, count, done = [], set(), [0], set()
    for i, step in enumerate(steps):
        out.append(step)
        path = step.get("path", "")
        if step["do"] in ("new", "show") and path.endswith(".ts") and not path.startswith("basics/") and path not in done:
            done.add(path)
            code = (files or {}).get(path, "") if step["do"] == "show" else ""
            for later in steps[i + 1:]:
                if later["do"] in ("new", "show"):
                    break
                code += later.get("code", "") if later["do"] == "type" else ""
            out[-1:-1] = inspection(code, seen, base, count)
    return out


def teach(steps, explain, base=None, files=None):
    out, current, taught, read_output = [], None, set(), False
    for step in add_inspections(steps, base, files):
        do = step["do"]
        if do in ("new", "show"):
            current = step["path"]
        if do == "type" and current and current.endswith(".ts"):
            out += split_typing(step, explain, taught)
            continue
        out.append(step)
        if do == "run" and not read_output and "playwright test" in step["command"] and "passed" in step["expect"]:
            read_output = True
            out.append(dict(do="note", say="Let's read that output properly. The first line says how many tests are running, and on how many workers. "
                            "Each line with a tick is one test, with the browser, the file, the line number and the test name, then the time taken. "
                            "The last line is the summary.", card=[["✓", "test passed"], ["[chromium]", "which browser"], ["file:line", "where the test is"]], chapter=None))
    return out
