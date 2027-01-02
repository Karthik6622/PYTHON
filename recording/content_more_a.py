"""Lessons 8-14: Playwright fundamentals, elements, runner and debugging."""

from content import edit, new, note, run, show, type_

LESSONS = {}
IMPORT = "import { test, expect } from '@playwright/test';"
SLOW = "\n\ntest.use({ launchOptions: { slowMo: 800 } });"


def cmd(file, extra=""):
    return f"npx playwright test {file} --project=chromium --reporter=list{extra}"


def watch(say, file, expect, card=None):
    step = run(say, cmd(file, " --headed"), expect, card)
    step["zoom"] = "screen"
    return step


def window(say, command, title, seconds=10, card=None, chapter=None):
    return dict(do="window", say=say, command=command, title=title, seconds=seconds, card=card, chapter=chapter)


def close(say):
    return dict(do="window_close", say=say, card=None, chapter=None)


def lesson(number, title, thumb, code, about, tags, opening, hook, heading, points, walk, steps, recap, question=None, **more):
    deck = [("title", opening, [(hook, None)]), ("bullets", heading, points)]
    if walk:
        deck.append(("code", "Read it before we type it", walk[1], walk[0]))
    outro = [("bullets", "What you learned", recap)]
    if question:
        outro.append(("question", "Your turn", question))
    LESSONS[number] = dict(title=title, thumb=thumb, thumb_code=code, about=about, tags=tags, intro=deck, outro=outro, steps=steps, **more)


# ------------------------------------------------------------------ 8
lesson(8, "Playwright Browser, Context, Page and Navigation Explained (Course #8)",
       ("PLAYWRIGHT", "BROWSER", "Context + Page", "and navigation"), ["browser", "  context", "    page", "page.goto(url)"],
       "What browser, context and page really are, how tests stay isolated, and every navigation command with assertions.",
       "playwright browser context page, playwright navigation, goto, goback, browser context isolation, playwright fundamentals",
       "Browser, context\nand page",
       "Welcome back! Now that TypeScript feels familiar, we return to Playwright and look underneath. Every test you write uses three things: a browser, a context, and a page. Once you understand these three, a lot of Playwright suddenly makes sense.",
       "Think of it like this", [
           ("The browser is the whole application, like Chrome itself.", "Browser: the program, like Chrome"),
           ("A context is like a fresh private window. It has its own cookies and storage, and shares nothing with other contexts.", "Context: a private window with its own data"),
           ("A page is one tab inside that window. That's the thing you click and type in.", "Page: one tab you interact with"),
           ("For every test, Playwright gives you a brand new context and page. That's why one test can't disturb another.", "Every test gets a fresh context"),
       ],
       (IMPORT + "\n\ntest('open a page', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  await expect(page).toHaveTitle(/Playwright/);\n});", [
           ("Here's the smallest useful test. Read it with me before we type it.", ([], None)),
           ("The import gives us test, to create a test, and expect, to check things.", ([1], ("import", "bring in test and expect"))),
           ("The curly braces around page mean, Playwright, please hand me a fresh page for this test.", ([3], ("{ page }", "a new tab, made for this test"))),
           ("Go to loads the address. Await means we wait until it has loaded.", ([4], ("page.goto(url)", "open an address"))),
           ("And to have title checks the tab title. The slashes make a pattern, so any title containing the word Playwright passes.", ([5], ("/Playwright/", "a pattern: contains this word"))),
       ]),
       [
           new("Let's build this. In the tests folder, I create a new file called navigation dot spec dot T S. Remember, dot spec tells Playwright this file contains tests.", "tests/navigation.spec.ts", chapter="Your first navigation test"),
           type_("First the import line. Every Playwright test file starts with it.", IMPORT, [("test", "creates a test"), ("expect", "checks a result")]),
           type_("Now I add a special line. Launch options, slow motion eight hundred. It makes Playwright pause eight hundred milliseconds between actions, so we can actually watch it work. You'd remove this in a real project.",
                 SLOW, [("slowMo: 800", "pause between actions, to watch")]),
           type_("Here's the test. A name that says what we check, then the async function that receives a page.",
                 "\n\ntest('open the home page', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  await expect(page).toHaveTitle(/Playwright/);\n});",
                 [("page", "your browser tab"), ("toHaveTitle", "check the tab title")]),
           watch("Let's watch it. Headed shows the browser window. There it is. It opens the site, checks the title, and closes.", "navigation.spec.ts", "1 passed", [("--headed", "show the browser")]),
           type_("Next, moving around. We open the site and click Get started. Then we check the address contains intro.",
                 "\n\ntest('move around the site', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  await page.getByRole('link', { name: 'Get started' }).click();\n  await expect(page).toHaveURL(/intro/);",
                 [("toHaveURL", "check the address")], "Back, forward and reload"),
           type_("Go back is the browser's back button. Go forward is the forward button. Reload is the refresh button. After each one we check where we landed.",
                 "\n\n  await page.goBack();\n  await expect(page).toHaveURL('https://playwright.dev/');\n  await page.goForward();\n  await expect(page).toHaveURL(/intro/);\n  await page.reload();\n  await expect(page).toHaveURL(/intro/);\n});",
                 [("goBack()", "back button"), ("goForward()", "forward button"), ("reload()", "refresh")]),
           watch("Watch the browser go forward, back, forward and reload, just like your own hand on the mouse.", "navigation.spec.ts", "2 passed"),
           note("Notice something important. We never wrote wait for two seconds. Playwright's assertions keep checking for a few seconds until the condition becomes true. That's called auto retrying, and it's why Playwright tests are stable.",
                [("auto retry", "expect keeps checking until true")]),
           type_("Now let's prove contexts are isolated. This time the test asks for browser instead of page, and creates two contexts itself, like two separate private windows.",
                 "\n\ntest('two users never share data', async ({ browser }) => {\n  const first = await browser.newContext();\n  const second = await browser.newContext();\n  const pageOne = await first.newPage();\n  const pageTwo = await second.newPage();",
                 [("browser.newContext()", "a fresh private window"), ("context.newPage()", "a tab inside it")], "Contexts are isolated"),
           type_("In the first window we save a value in local storage. Page evaluate runs a little JavaScript inside the page. Then we read the same key in the second window.",
                 "\n\n  await pageOne.goto('https://playwright.dev/');\n  await pageTwo.goto('https://playwright.dev/');\n  await pageOne.evaluate(() => localStorage.setItem('user', 'Asha'));\n  const other = await pageTwo.evaluate(() => localStorage.getItem('user'));",
                 [("evaluate()", "run code inside the page"), ("localStorage", "the browser's small storage")]),
           type_("The second window should know nothing about it, so we expect null, which means, nothing there. Then we close both contexts.",
                 "\n\n  expect(other).toBeNull();\n  await first.close();\n  await second.close();\n});", [("toBeNull()", "nothing was found")]),
           run("Run all three. Three passed. The second user saw nothing from the first. That's how you test two users in one test, like a buyer and a seller.", cmd("navigation.spec.ts"), "3 passed"),
       ],
       [("Let's put it together.", None), ("A browser holds contexts, and a context holds pages.", "browser > context > page"), ("Each test gets its own fresh context.", "Fresh context per test"),
        ("goto, goBack, goForward and reload move around.", "goto, goBack, goForward, reload"), ("Practice. Write a test that opens playwright dot dev, clicks the Docs link, and checks the address. See you in the next lesson, about locators.", "Practice: open Docs and check the URL")])

# ------------------------------------------------------------------ 9
lesson(9, "Playwright Locators Complete Guide: getByRole, Text, Label, CSS, XPath, Filter (Course #9)",
       ("PLAYWRIGHT", "LOCATORS", "Complete Guide", "find any element"), ["getByRole()", "getByLabel()", "getByTestId()", ".filter()"],
       "How to find any element: the recommended locators, CSS and XPath, filtering and chaining, on a real practice shop.",
       "playwright locators, getbyrole, getbytext, getbylabel, getbytestid, playwright css selector, xpath, locator filter",
       "Locators:\nfinding elements",
       "Hi everyone! Ask any automation tester what breaks their tests, and most will say, the locators. A locator is simply how you point at an element on the page. Today we'll learn to point at things in a way that doesn't break every week.",
       "Which locator should I use?", [
           ("First choice, get by role. It finds elements the way a person sees them, a button called Login, a link called Cart.", "1. getByRole: what the user sees"),
           ("For form fields, get by label or get by placeholder.", "2. getByLabel / getByPlaceholder"),
           ("Get by text for messages, and get by test id when developers add a special attribute for testing.", "3. getByText / getByTestId"),
           ("CSS and XPath are the last resort, because they depend on the page's internal structure.", "Last: CSS and XPath"),
       ],
       (IMPORT + "\n\ntest('login', async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n});", [
           ("We'll use a practice shop called Swag Labs. It's made for automation learners, and its login details are printed on the page.", ([], None)),
           ("This finds the box that shows the grey word Username, and types into it.", ([5], ("getByPlaceholder", "find a field by its grey hint"))),
           ("Same for the password.", ([6], ("fill()", "type into a field"))),
           ("And this finds the button named Login, and clicks it.", ([7], ("getByRole('button')", "find a button by its name"))),
       ]),
       [
           new("In the tests folder, a new file called locators dot spec dot T S.", "tests/locators.spec.ts", chapter="Log in with locators"),
           type_("The import, as always.", IMPORT),
           type_("Before each is a hook. It runs before every test in this file, so we don't repeat the login in each one. We'll learn hooks properly later. Look at each locator as I type it.",
                 "\n\ntest.beforeEach(async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n});",
                 [("beforeEach", "runs before every test"), ("fill()", "type into a field")]),
           type_("Our first test. Get by text finds the page heading that says Products.",
                 "\n\ntest('the products page is shown', async ({ page }) => {\n  await expect(page).toHaveURL(/inventory/);\n  await expect(page.getByText('Products')).toBeVisible();\n});",
                 [("getByText", "find by visible text")]),
           run("Run it. One passed, which means the login locators all worked.", cmd("locators.spec.ts"), "1 passed"),
           type_("Now CSS selectors. The dot means, a class name. Inventory item is the class of each product card, and there are six on this page.",
                 "\n\ntest('six products are listed', async ({ page }) => {\n  await expect(page.locator('.inventory_item')).toHaveCount(6);\n});",
                 [("locator('.class')", "CSS: find by class name"), ("toHaveCount", "how many matched")], "CSS selectors"),
           run("Two passed. Six products found.", cmd("locators.spec.ts"), "2 passed"),
           note("How would you find that class yourself? In your browser, right click the element, choose Inspect, and read the class attribute in the developer tools. That's a skill you'll use every day.",
                [("right click > Inspect", "see an element's attributes")]),
           type_("Here's the most useful trick in this lesson. There are six Add to cart buttons. Which one is for the backpack? First we take all the cards, filter them to the one containing the backpack's name, and only then look for the button inside it.",
                 "\n\ntest('add the backpack', async ({ page }) => {\n  const card = page.locator('.inventory_item').filter({ hasText: 'Sauce Labs Backpack' });\n  await card.getByRole('button', { name: 'Add to cart' }).click();",
                 [("filter({ hasText })", "keep only the matching card"), ("card.getByRole", "search inside the card")], "Filter and chain"),
           type_("Then we check the little cart badge shows one, and that the button inside that same card now says Remove.",
                 "\n\n  await expect(page.locator('.shopping_cart_badge')).toHaveText('1');\n  await expect(card.getByRole('button', { name: 'Remove' })).toBeVisible();\n});",
                 [("toHaveText", "exact text check")]),
           type_("I add slow motion at the end so you can watch it happen.", SLOW, [("slowMo", "slow down to watch")]),
           watch("Watch the browser. It logs in, and adds only the backpack. Three passed.", "locators.spec.ts", "3 passed"),
           type_("Sometimes many elements match. First takes the first one, nth takes one by position, starting at zero, and last takes the final one.",
                 "\n\ntest('first, nth and last', async ({ page }) => {\n  const names = page.locator('.inventory_item_name');\n  await expect(names.first()).toHaveText('Sauce Labs Backpack');\n  await expect(names.nth(1)).toHaveText('Sauce Labs Bike Light');\n  await expect(names.last()).toContainText('T-Shirt');\n});",
                 [("first() nth(1) last()", "pick one of many"), ("toContainText", "part of the text")], "first, nth, last"),
           type_("Finally, XPath. It walks the page like folders. Two slashes mean, anywhere, and the square brackets add a condition. It works, but look how much harder it is to read than get by role.",
                 "\n\ntest('XPath also works', async ({ page }) => {\n  const button = page.locator(\"//button[@data-test='add-to-cart-sauce-labs-onesie']\");\n  await button.click();\n  await expect(page.locator('.shopping_cart_badge')).toHaveText('1');\n});",
                 [("//button[...]", "XPath: any button with this attribute"), ("data-test", "an attribute added for testing")], "CSS and XPath"),
           run("All five pass.", cmd("locators.spec.ts"), "5 passed"),
           note("A quick rule to remember. If you'd describe the element to a friend as the Login button, write get by role, button, Login. Only when there's no good human description, reach for a test id, CSS, or XPath.",
                [("user-facing first", "role, label, text, then test id")]),
       ],
       [("Let's recap.", None), ("Prefer role, label, placeholder and text.", "getByRole, getByLabel, getByText"), ("locator takes CSS or XPath when you need it.", "locator('.class') or XPath"),
        ("filter and chaining narrow down to one element.", "filter({ hasText }) then search inside"), ("Practice. Add the bike light to the cart the same way, and check the badge. Next, actions and assertions.", "Practice: add the bike light")])

# ------------------------------------------------------------------ 10
TODO = "https://demo.playwright.dev/todomvc/"
lesson(10, "Playwright Actions, Auto-Waiting and Assertions (Course #10)",
       ("PLAYWRIGHT", "ACTIONS", "+ Assertions", "with auto-wait"), [".fill()", ".press('Enter')", "toHaveText()", "toHaveCount()"],
       "Click, type, press keys, check and double-click, how auto-waiting works, and the assertions you'll use every day.",
       "playwright assertions, playwright click, playwright fill, auto waiting, tohavetext, tohavecount, soft assertions, todomvc",
       "Actions and\nassertions",
       "Hello again! A test does two things. It acts, like a user, and then it checks. Today we practise both on a real to do app, and you'll see why Playwright rarely needs manual waits.",
       "Act, then check", [
           ("Actions are things a user does. Click, type, press a key, tick a box.", "Actions: click, fill, press, check"),
           ("Assertions are your expectations. This should be visible, this should say that.", "Assertions: expect(...)"),
           ("Before every action, Playwright waits until the element is visible, stable and enabled. That's auto waiting.", "Auto-waiting before every action"),
       ],
       (IMPORT + "\n\ntest('add a todo', async ({ page }) => {\n  await page.goto('https://demo.playwright.dev/todomvc/');\n  const input = page.getByPlaceholder('What needs to be done?');\n  await input.fill('Learn Playwright');\n  await input.press('Enter');\n});", [
           ("Our app is the classic to do list, hosted by the Playwright team.", ([], None)),
           ("We save the input box in a constant, so we can use it many times.", ([5], ("const input", "reuse the same locator"))),
           ("Fill types the text in one go.", ([6], ("fill()", "set the field's text"))),
           ("And press Enter submits it, exactly like your keyboard.", ([7], ("press('Enter')", "press a key"))),
       ]),
       [
           new("A new file, actions dot spec dot T S.", "tests/actions.spec.ts", chapter="Fill and press"),
           type_("The import, and slow motion so we can watch.", IMPORT + SLOW),
           type_("A before each hook opens the app, so every test starts with an empty list.", "\n\ntest.beforeEach(async ({ page }) => {\n  await page.goto('https://demo.playwright.dev/todomvc/');\n});"),
           type_("Add one to do, then check the list shows it. Get by test id finds the element that developers marked as todo title.",
                 "\n\ntest('add a todo', async ({ page }) => {\n  const input = page.getByPlaceholder('What needs to be done?');\n  await input.fill('Learn Playwright');\n  await input.press('Enter');\n  await expect(page.getByTestId('todo-title')).toHaveText('Learn Playwright');\n  await expect(input).toHaveValue('');\n});",
                 [("getByTestId", "find by test id"), ("toHaveValue('')", "the box is empty again")]),
           watch("Watch it type and press Enter. One passed.", "actions.spec.ts", "1 passed"),
           type_("Now two items, and we tick one off. Check ticks a checkbox, and then the counter at the bottom should say one item left.",
                 "\n\ntest('complete a todo', async ({ page }) => {\n  const input = page.getByPlaceholder('What needs to be done?');\n  for (const task of ['Write tests', 'Run tests']) {\n    await input.fill(task);\n    await input.press('Enter');\n  }\n  const items = page.getByTestId('todo-item');\n  await expect(items).toHaveCount(2);",
                 [("for ... of", "add each task in turn"), ("toHaveCount(2)", "two items listed")], "Check boxes and counts"),
           type_("Check the first one, then verify the counter, and that the first item now has the completed class. The checkbox assertion reads almost like English.",
                 "\n\n  await items.first().getByRole('checkbox').check();\n  await expect(items.first().getByRole('checkbox')).toBeChecked();\n  await expect(items.first()).toHaveClass('completed');\n  await expect(page.getByTestId('todo-count')).toHaveText('1 item left');\n});",
                 [("check()", "tick a checkbox"), ("toBeChecked()", "is it ticked?"), ("toHaveClass", "check the style class")]),
           watch("Two tasks are added, one is ticked, and the counter updates. Two passed.", "actions.spec.ts", "2 passed"),
           type_("Double click edits an item in this app. We change the text and press Enter.",
                 "\n\ntest('edit with double click', async ({ page }) => {\n  const input = page.getByPlaceholder('What needs to be done?');\n  await input.fill('Buy milk');\n  await input.press('Enter');\n  await page.getByTestId('todo-title').dblclick();\n  const editBox = page.getByRole('textbox', { name: 'Edit' });\n  await editBox.fill('Buy oat milk');\n  await editBox.press('Enter');\n  await expect(page.getByTestId('todo-title')).toHaveText('Buy oat milk');\n});",
                 [("dblclick()", "double click")], "Double click"),
           run("Three passed.", cmd("actions.spec.ts"), "3 passed"),
           type_("Now let's really see auto waiting. This test builds a tiny page where a button appears only after three seconds. Set content writes our own page, which is handy for practice.",
                 "\n\ntest('waits for a slow button', async ({ page }) => {\n  await page.setContent(`<script>\n    setTimeout(() => { document.body.innerHTML = '<button>Ready</button>'; }, 3000);\n  </script>`);\n  await page.getByRole('button', { name: 'Ready' }).click();\n});",
                 [("setContent()", "build a practice page"), ("setTimeout 3000", "button appears after 3 s")], "Auto-waiting"),
           run("It passes. We never told it to wait. Click kept looking until the button appeared, up to a time limit.", cmd("actions.spec.ts", ' -g "slow button"'), "1 passed"),
           type_("What about a soft assertion? Normally a failed check stops the test at once. Soft assertions record the failure and carry on, so you see every problem in one run. I'll make both wrong on purpose.",
                 "\n\ntest('soft assertions report everything', async ({ page }) => {\n  await page.setContent('<h1>Welcome</h1><p>Total: 10</p>');\n  await expect.soft(page.getByRole('heading')).toHaveText('Hello', { timeout: 1000 });\n  await expect.soft(page.getByText('Total')).toHaveText('Total: 12', { timeout: 1000 });\n});",
                 [("expect.soft", "record failure, keep going"), ("timeout: 1000", "wait only one second here")], "Soft assertions"),
           run("Look at the output. One test failed, and both problems are listed, the heading and the total, each with expected and received.", cmd("actions.spec.ts", ' -g "soft"'), "1 failed"),
           edit("Let's fix the first expected value.", "toHaveText('Hello'", "await expect.soft(page.getByRole('heading')).toHaveText('Welcome', { timeout: 1000 });"),
           edit("And the second.", "toHaveText('Total: 12'", "await expect.soft(page.getByText('Total')).toHaveText('Total: 10', { timeout: 1000 });"),
           run("Now it passes.", cmd("actions.spec.ts", ' -g "soft"'), "1 passed"),
       ],
       [("Quick recap.", None), ("Actions: fill, press, click, check and double click.", "fill, press, click, check, dblclick"), ("Playwright auto waits before acting.", "Auto-waiting, no sleep needed"),
        ("Assertions retry until true or time out.", "toHaveText, toHaveCount, toBeChecked"), ("Soft assertions collect many failures.", "expect.soft"),
        ("Practice. Add three to dos, delete the completed ones with the Clear completed button, and check the count.", "Practice: Clear completed")])

# ------------------------------------------------------------------ 11
FORM = """<label>Name <input type="text"></label>
<label>Bio <textarea></textarea></label>
<label><input type="checkbox"> I agree</label>
<label><input type="radio" name="plan"> Free</label>
<label><input type="radio" name="plan"> Pro</label>
<label>Country <select><option>India</option><option>USA</option></select></label>
<label>Start <input type="date"></label>
<label>Resume <input type="file"></label>
<a href="data:text/plain,hello" download="report.txt">Download report</a>
"""
lesson(11, "Playwright Forms: Inputs, Checkbox, Radio, Dropdown, Date, Upload and Download (Course #11)",
       ("PLAYWRIGHT", "FORMS", "Every Input", "upload + download"), ["selectOption()", "check()", "setInputFiles()", "waitForEvent()"],
       "Every form control: text, textarea, checkbox, radio, dropdown, date picker, file upload and file download.",
       "playwright dropdown, selectoption, playwright checkbox, playwright radio button, playwright file upload, playwright download, date picker",
       "Handling every\nform element",
       "Welcome back! Almost every application has forms. Sign up, checkout, profile. Today we'll handle every kind of form control, one by one, on a practice form that we control completely.",
       "What we'll handle", [
           ("Text boxes and text areas.", "Inputs and textareas"), ("Checkboxes and radio buttons.", "Checkbox and radio"), ("Dropdowns and date fields.", "Dropdown and date"), ("And uploading and downloading files.", "Upload and download"),
       ], None,
       [
           show("I've prepared a small practice form in a file called form dot html. Look at it. Each control sits inside a label, and that label is what we'll search for.", "form.html", "<label>Name", 3,
                [("<label>", "the visible name of a field")], "Our practice form"),
           show("A radio button group shares one name, so only one can be chosen. And select is a dropdown with options.", "form.html", 'name="plan"', 3, [("select / option", "dropdown and its choices")]),
           new("Now the test file, forms dot spec dot T S.", "tests/forms.spec.ts", chapter="Text fields"),
           type_("We import test and expect, plus path to file URL, which turns a file name into a full file address.", IMPORT + "\nimport { pathToFileURL } from 'url';" + SLOW, [("pathToFileURL", "file name to file:// address")]),
           type_("Before each test we open our local file, form dot html.",
                 "\n\ntest.beforeEach(async ({ page }) => {\n  await page.goto(pathToFileURL('form.html').href);\n});", [("file://", "open a local file")]),
           type_("Fill works for both a text box and a text area. Get by label finds each by its visible name.",
                 "\n\ntest('text inputs', async ({ page }) => {\n  await page.getByLabel('Name').fill('Asha');\n  await page.getByLabel('Bio').fill('I test software.');\n  await expect(page.getByLabel('Name')).toHaveValue('Asha');\n});",
                 [("getByLabel", "find a field by its label")]),
           watch("Watch both fields fill in.", "forms.spec.ts", "1 passed"),
           type_("Checkboxes use check and uncheck. Radio buttons use check, and choosing Pro automatically clears Free.",
                 "\n\ntest('checkbox and radio', async ({ page }) => {\n  await page.getByLabel('I agree').check();\n  await expect(page.getByLabel('I agree')).toBeChecked();\n  await page.getByLabel('I agree').uncheck();\n  await expect(page.getByLabel('I agree')).not.toBeChecked();\n\n  await page.getByLabel('Free').check();\n  await page.getByLabel('Pro').check();\n  await expect(page.getByLabel('Free')).not.toBeChecked();\n});",
                 [("uncheck()", "untick"), ("not.toBeChecked", "the opposite check")], "Checkbox and radio"),
           watch("Tick, untick, Free, then Pro. Two passed.", "forms.spec.ts", "2 passed"),
           type_("A real dropdown, the select element, is handled with select option. You pass the visible text. Date inputs take the date as year, month, day, whatever your computer's format looks like.",
                 "\n\ntest('dropdown and date', async ({ page }) => {\n  await page.getByLabel('Country').selectOption('USA');\n  await expect(page.getByLabel('Country')).toHaveValue('USA');\n  await page.getByLabel('Start').fill('2027-03-15');\n  await expect(page.getByLabel('Start')).toHaveValue('2027-03-15');\n});",
                 [("selectOption()", "choose from a dropdown"), ("YYYY-MM-DD", "date format for fill")], "Dropdown and date"),
           watch("USA selected, and the date is set. Three passed.", "forms.spec.ts", "3 passed"),
           note("Many modern sites build their own fancy dropdowns from divs instead of select. For those, click to open it, then click the option by its role and name. Same locators you already know.", [("custom dropdown", "click open, then click the option")]),
           type_("Upload. Set input files puts a file into the file picker without opening a window. Here we create the file in memory with a name, a type, and some content.",
                 "\n\ntest('upload a file', async ({ page }) => {\n  await page.getByLabel('Resume').setInputFiles({\n    name: 'resume.txt',\n    mimeType: 'text/plain',\n    buffer: Buffer.from('My resume'),\n  });\n  await expect(page.getByLabel('Resume')).toHaveValue(/resume.txt/);\n});",
                 [("setInputFiles", "choose files for upload"), ("Buffer.from", "file content from text")], "Upload"),
           watch("The file name appears in the picker. Four passed.", "forms.spec.ts", "4 passed"),
           type_("Download is the reverse, and the order matters. First we start waiting for the download, then we click. If you click first, you might miss the event.",
                 "\n\ntest('download a file', async ({ page }) => {\n  const waiting = page.waitForEvent('download');\n  await page.getByRole('link', { name: 'Download report' }).click();\n  const download = await waiting;\n  expect(download.suggestedFilename()).toBe('report.txt');\n  await download.saveAs('downloads/report.txt');\n});",
                 [("waitForEvent", "listen before you click"), ("saveAs", "keep the downloaded file")], "Download"),
           run("Five passed.", cmd("forms.spec.ts"), "5 passed"),
           run("And here's proof the file was saved to our downloads folder.", "dir downloads", "report.txt", [("dir", "list files in a folder")]),
       ],
       [("Recap time.", None), ("fill for text, check for checkboxes and radios.", "fill, check, uncheck"), ("selectOption for dropdowns, YYYY-MM-DD for dates.", "selectOption, dates as YYYY-MM-DD"),
        ("setInputFiles to upload.", "setInputFiles"), ("waitForEvent before clicking a download.", "waitForEvent('download')"), ("Practice. Add a second option to the dropdown and select it.", "Practice: add a country")],
       files={"form.html": FORM})

# ------------------------------------------------------------------ 12
PAGE = """<h2>Team</h2>
<table>
  <tr><th>Name</th><th>Role</th><th></th></tr>
  <tr><td>Asha</td><td>Tester</td><td><button onclick="alert('Edit Asha')">Edit</button></td></tr>
  <tr><td>Ravi</td><td>Developer</td><td><button onclick="this.closest('tr').remove()">Delete</button></td></tr>
</table>
<iframe title="chat" srcdoc="<input placeholder='Message'><button>Send</button>"></iframe>
<a href="https://playwright.dev/" target="_blank">Open docs</a>
<div id="host"></div>
<div id="source" draggable="true" ondragstart="event.dataTransfer.setData('t', 'x')">Drag me</div>
<div id="target" ondragover="event.preventDefault()" ondrop="this.textContent = 'Dropped!'" style="border:2px solid;padding:30px">Drop here</div>
<script>document.getElementById('host').attachShadow({ mode: 'open' }).innerHTML = '<button>Shadow button</button>';</script>
"""
lesson(12, "Playwright Tables, iFrames, Alerts, New Tabs, Shadow DOM and Drag and Drop (Course #12)",
       ("PLAYWRIGHT", "TRICKY", "Elements", "tables, frames, popups"), ["frameLocator()", "on('dialog')", "waitForEvent(", "  'popup')", "dragTo()"],
       "The elements that confuse beginners: table rows, iframes, JavaScript dialogs, new tabs, shadow DOM and drag and drop.",
       "playwright iframe, playwright table, playwright alert, handle dialog, new tab playwright, shadow dom, drag and drop playwright",
       "The tricky\nelements",
       "Hi! Some elements make beginners want to give up. A button inside a table row, a box inside a frame, a popup window. Today we take them on, one at a time, and you'll see they're not scary at all.",
       "Today's challenges", [
           ("Finding the right row in a table.", "Table rows"), ("Working inside an iframe, a page inside a page.", "iframes"), ("Alerts and new tabs.", "Dialogs and new tabs"), ("Shadow DOM, and drag and drop.", "Shadow DOM and drag-drop"),
       ], None,
       [
           show("Here's our practice page. A table with a button in each row.", "page.html", "<table>", 5, [("tr / td", "table row and cell")], "Our practice page"),
           show("An iframe, which is a separate little page embedded inside this one. A link that opens a new tab. And a shadow DOM button, hidden inside its own private tree.", "page.html", "<iframe", 3, [("iframe", "a page inside a page")]),
           new("Create elements dot spec dot T S.", "tests/elements.spec.ts", chapter="Table rows"),
           type_("Imports, slow motion, and a before each that opens our page.", IMPORT + "\nimport { pathToFileURL } from 'url';" + SLOW + "\n\ntest.beforeEach(async ({ page }) => {\n  await page.goto(pathToFileURL('page.html').href);\n});"),
           type_("For tables, think in rows. Get the row that contains Ravi, then click the Delete button inside that row only. Then check Ravi's row is gone.",
                 "\n\ntest('delete one table row', async ({ page }) => {\n  const ravi = page.getByRole('row', { name: 'Ravi' });\n  await ravi.getByRole('button', { name: 'Delete' }).click();\n  await expect(ravi).toHaveCount(0);\n  await expect(page.getByRole('row')).toHaveCount(2);\n});",
                 [("getByRole('row')", "one table row"), ("toHaveCount(0)", "it is gone")]),
           watch("Ravi's row disappears, and the header plus Asha remain.", "elements.spec.ts", "1 passed"),
           type_("JavaScript dialogs, like alert. Playwright closes them automatically, so to check the message we listen first. Page on dialog runs our code when a dialog appears.",
                 "\n\ntest('handle an alert', async ({ page }) => {\n  let message = '';\n  page.on('dialog', async (dialog) => {\n    message = dialog.message();\n    await dialog.accept();\n  });\n  await page.getByRole('row', { name: 'Asha' }).getByRole('button').click();\n  expect(message).toBe('Edit Asha');\n});",
                 [("page.on('dialog')", "react when a dialog opens"), ("accept()", "press OK")], "Alerts"),
           run("Two passed. We read the alert text and accepted it.", cmd("elements.spec.ts"), "2 passed"),
           type_("iFrames. A normal locator cannot see inside a frame. Frame locator first steps into the frame, and then your usual locators work.",
                 "\n\ntest('type inside an iframe', async ({ page }) => {\n  const chat = page.frameLocator('iframe[title=\"chat\"]');\n  await chat.getByPlaceholder('Message').fill('Hello from Playwright');\n  await expect(chat.getByPlaceholder('Message')).toHaveValue(/Hello/);\n});",
                 [("frameLocator", "step inside an iframe")], "iFrames"),
           watch("The message is typed inside the frame. Three passed.", "elements.spec.ts", "3 passed"),
           type_("A link that opens a new tab. Same pattern as downloads. Start waiting for the popup, then click, then work with the new page.",
                 "\n\ntest('work in a new tab', async ({ page }) => {\n  const waiting = page.waitForEvent('popup');\n  await page.getByRole('link', { name: 'Open docs' }).click();\n  const tab = await waiting;\n  await expect(tab).toHaveTitle(/Playwright/);\n  await tab.close();\n});",
                 [("waitForEvent('popup')", "catch the new tab")], "New tabs"),
           watch("A new tab opens, we check its title, and close it. Four passed.", "elements.spec.ts", "4 passed"),
           type_("Shadow DOM sounds scary, but Playwright's locators look inside open shadow roots automatically. And drag and drop is a single call, drag to.",
                 "\n\ntest('shadow DOM and drag and drop', async ({ page }) => {\n  await expect(page.getByRole('button', { name: 'Shadow button' })).toBeVisible();\n  await page.locator('#source').dragTo(page.locator('#target'));\n  await expect(page.locator('#target')).toHaveText('Dropped!');\n});",
                 [("shadow DOM", "locators see inside it"), ("dragTo()", "drag onto a target"), ("#id", "CSS: find by id")], "Shadow DOM and drag-drop"),
           watch("The box is dragged onto the target, which now says Dropped. All five pass.", "elements.spec.ts", "5 passed"),
       ],
       [("Let's recap.", None), ("Find a row by its text, then act inside it.", "getByRole('row', { name })"), ("Listen for dialogs with page on.", "page.on('dialog')"), ("frameLocator for iframes.", "frameLocator()"),
        ("waitForEvent popup for new tabs.", "waitForEvent('popup')"), ("Practice. Add a third row to the table and delete it with a test.", "Practice: a new table row")],
       files={"page.html": PAGE})

# ------------------------------------------------------------------ 13
lesson(13, "Playwright Hooks, Describe, Config, Timeouts, Retries and Tags (Course #13)",
       ("PLAYWRIGHT", "TEST RUNNER", "Hooks + Config", "retries and tags"), ["test.describe()", "beforeEach", "retries: 2", "@smoke"],
       "Organise tests with describe and hooks, understand isolation, change the config, control timeouts and retries, and tag tests.",
       "playwright hooks, beforeeach, test describe, playwright config, baseurl, playwright timeout, retries, flaky tests, tags",
       "Organising and\ncontrolling tests",
       "Welcome! Writing one test is easy. Running five hundred of them, reliably, is the real job. Today you'll learn how to organise tests and how to control the way they run.",
       "What we'll cover", [
           ("Describe groups related tests.", "describe: group tests"), ("Hooks run code before or after tests.", "Hooks: setup and cleanup"),
           ("The config file holds settings for everything.", "Config: shared settings"), ("Timeouts, retries and tags control the run.", "Timeouts, retries, tags"),
       ], None,
       [
           show("Open the config file. Use is where shared settings live. Base U R L is commented out.", "playwright.config.ts", "use: {", 5, [("use", "settings for every test")], "baseURL in the config"),
           edit("Let's switch it on. Now tests can go to a short path, and if the site moves, we change one line.", "// baseURL:", "baseURL: 'https://demo.playwright.dev',"),
           new("Create runner dot spec dot T S.", "tests/runner.spec.ts", chapter="describe and hooks"),
           type_("Describe puts related tests under one heading. Inside it, before each opens the app for every test, and after each runs afterwards, which is where you'd clean up.",
                 IMPORT + "\n\ntest.describe('todo list', () => {\n  test.beforeEach(async ({ page }) => {\n    await page.goto('/todomvc/');\n  });\n\n  test.afterEach(async ({}, testInfo) => {\n    console.log(testInfo.title, '->', testInfo.status);\n  });",
                 [("describe", "a named group"), ("afterEach", "runs after every test"), ("testInfo", "facts about this test")]),
           type_("The first test adds a task. The tag at sign smoke marks it as a quick, important check.",
                 "\n\n  test('can add', { tag: '@smoke' }, async ({ page }) => {\n    await page.getByPlaceholder('What needs to be done?').fill('one');\n    await page.keyboard.press('Enter');\n    await expect(page.getByTestId('todo-item')).toHaveCount(1);\n  });",
                 [("@smoke", "a tag to filter by"), ("keyboard.press", "press a key")]),
           type_("The second test proves isolation. Even though the first one added a task, this one starts with an empty list, because it has a fresh context.",
                 "\n\n  test('starts empty', async ({ page }) => {\n    await expect(page.getByTestId('todo-item')).toHaveCount(0);\n  });\n});",
                 [("fresh context", "nothing carries over")]),
           run("Both pass, and after each printed each result. Look, the second test really did start empty.", cmd("runner.spec.ts"), "2 passed"),
           run("Run only smoke tests with grep and the tag. One test.", cmd("runner.spec.ts", " --grep '@smoke'"), "1 passed", [("--grep @smoke", "run tagged tests")], ),
           type_("Timeouts. Each test gets thirty seconds by default, and each assertion five. Test set timeout changes it for one slow test. Skip leaves a test out, and fixme marks one you still need to repair.",
                 "\n\ntest('a slow report', async ({ page }) => {\n  test.setTimeout(60_000);\n  await page.goto('/todomvc/');\n  await expect(page.getByRole('heading')).toHaveText('todos', { timeout: 10_000 });\n});\n\ntest.skip('not ready yet', async () => {});",
                 [("setTimeout(60_000)", "one test may take 60 s"), ("60_000", "same as 60000, easier to read"), ("test.skip", "do not run")], "Timeouts and skip"),
           run("Three passed and one skipped.", cmd("runner.spec.ts"), "1 skipped"),
           type_("Retries. A flaky test fails sometimes and passes sometimes. This one is built to fail the first time, and pass on the retry, so you can see what Playwright calls it.",
                 "\n\ntest('flaky on purpose', async ({}, testInfo) => {\n  expect(testInfo.retry).toBe(1);\n});", [("testInfo.retry", "0 first run, 1 on first retry")], "Retries and flaky tests"),
           run("With retries equals one, the report says one flaky. Flaky is a warning, not a success. Find the cause, don't just add retries.", cmd("runner.spec.ts", " --retries=1"), "1 flaky", [("--retries=1", "try a failed test once more")]),
           edit("Remove that demonstration so the file is healthy again.", "expect(testInfo.retry).toBe(1);", "expect(testInfo.title).toContain('flaky');"),
           run("All green again.", cmd("runner.spec.ts"), "4 passed"),
           note("Other useful config settings you've seen: workers, which controls how many tests run in parallel, and projects, one per browser. Put shared behaviour in the config, and keep tests focused on what they check.",
                [("workers", "parallel test processes"), ("projects", "browser setups")]),
       ],
       [("Let's recap.", None), ("describe groups tests, hooks set up and clean up.", "describe, beforeEach, afterEach"), ("baseURL and shared settings live in the config.", "use: { baseURL }"),
        ("Timeouts limit waiting, retries rerun failures.", "timeouts and retries"), ("Tags let you run a subset.", "--grep @smoke"), ("Practice. Tag another test regression and run only those.", "Practice: @regression")])

# ------------------------------------------------------------------ 14
lesson(14, "Debug Playwright Tests: Errors, Inspector, Trace Viewer, Screenshots (Course #14)",
       ("PLAYWRIGHT", "DEBUGGING", "Fix Any Test", "inspector and trace"), ["--debug", "--trace on", "show-trace", "screenshot()"],
       "Read failures properly, step through a test with the Inspector, replay it in the Trace Viewer, and take screenshots.",
       "playwright debugging, playwright inspector, trace viewer, playwright screenshot, playwright error, debug test",
       "Debugging\nfailed tests",
       "Hi everyone! Every tester stares at a red test and thinks, why? The good news is Playwright gives you fantastic tools to find the answer. Today we break a test and then investigate it like detectives.",
       "A debugging routine", [
           ("First, read the error message. It usually tells you what was expected and what happened.", "1. Read the error"), ("Second, step through the test with the Inspector.", "2. Inspector: step by step"),
           ("Third, replay it with the Trace Viewer.", "3. Trace Viewer: replay"), ("And use screenshots to capture the moment.", "4. Screenshots"),
       ], None,
       [
           new("Create debug dot spec dot T S.", "tests/debug.spec.ts", chapter="A failing test"),
           type_("This test logs into the shop and expects two items in the cart, but only adds one. That's our bug.",
                 IMPORT + "\n\ntest('cart', async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n  await page.getByRole('button', { name: 'Add to cart' }).first().click();\n  await expect(page.locator('.shopping_cart_badge')).toHaveText('2');\n});"),
           run("It fails. Read from the top. Expected string two, received string one. It even shows the exact line. Nine times out of ten, the error already tells you the story.", cmd("debug.spec.ts"), "1 failed", [("Expected / Received", "what you wanted vs what happened")]),
           window("Now the Inspector. Add dash dash debug. The browser opens, and the Inspector window lets you step through each line.", "npx playwright test debug.spec.ts --project=chromium --reporter=list --debug", r".*Playwright Inspector.*", 10,
                  [("--debug", "open the Inspector")], "Playwright Inspector"),
           close("You can press the step button to run one line at a time and watch the page change. I'll close it for now."),
           run("Next, the trace. Dash dash trace on records everything while the test runs.", cmd("debug.spec.ts", " --trace on"), "1 failed", [("--trace on", "record a replay")], "Trace Viewer"),
           window("Then open it with show trace. This command just finds the trace file in the test results folder. Now we have a full replay, with every action, a snapshot of the page, network calls, and console messages.",
                  "npx playwright show-trace (Get-ChildItem test-results -Recurse -Filter trace.zip)[0].FullName", r".*Trace Viewer.*", 12, [("show-trace", "replay a recorded test")]),
           close("Click on any step on the left to see the page at that exact moment. That's the quickest way to understand a failure that happened on a server at night."),
           type_("Screenshots. One line saves a picture, and full page captures everything, not only what's visible.",
                 "\n\ntest('take a screenshot', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  await page.screenshot({ path: 'shots/home.png', fullPage: true });\n});", [("screenshot()", "save a picture")], "Screenshots"),
           run("It passed, and the picture is saved.", cmd("debug.spec.ts", " -g screenshot"), "1 passed"),
           run("There it is in the shots folder. You can also set screenshot and video to only on failure in the config, so you get evidence automatically.", "dir shots", "home.png"),
           edit("Now fix the bug. The test adds one item, so one is the correct expectation.", "toHaveText('2')", "await expect(page.locator('.shopping_cart_badge')).toHaveText('1');"),
           run("Both tests pass. Notice the order we followed. Read, investigate, understand, and only then change the code.", cmd("debug.spec.ts"), "2 passed"),
       ],
       [("Recap.", None), ("Read the error before touching code.", "Read Expected vs Received"), ("--debug opens the Inspector.", "--debug"), ("Traces replay everything.", "--trace on, then show-trace"),
        ("Screenshots capture evidence.", "page.screenshot()"), ("Practice. Break a locator name on purpose, then find it with the Inspector.", "Practice: break and fix a locator")],
       [("Which debugging tool do you like most? Tell me in the comments.", "Your favourite debugging tool?"), ("And subscribe so you don't miss the next lesson.", "Subscribe for the next lesson")])
