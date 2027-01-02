"""Lessons 15-21: API, sessions, projects, framework design, CI, tooling and the agentic capstone."""

from content import edit, new, note, run, show, type_
from content_more_a import IMPORT, SLOW, close, cmd, lesson, watch, window  # lesson() registers into content_more_a.LESSONS

LOGIN = ("  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n"
         "  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n")

# ------------------------------------------------------------------ 15
lesson(15, "Playwright API Testing and Network Mocking Explained (Course #15)",
       ("PLAYWRIGHT", "API TESTING", "+ Mocking", "fast and reliable"), ["request.get()", "status()", "page.route()", "route.fulfill()"],
       "Test REST APIs with Playwright's request fixture, check status and JSON, then mock and block network calls in the browser.",
       "playwright api testing, api request context, playwright mock api, route fulfill, network interception, rest api testing",
       "API testing and\nmocking",
       "Welcome back! Not everything needs a browser. Behind every screen there's an API, and testing it directly is faster and more stable. We'll do that today, and then we'll learn to fake server answers.",
       "Words first", [
           ("An API is a way for programs to talk to each other.", "API: programs talking to each other"),
           ("A request asks for something, and the response is the answer.", "Request and response"),
           ("The status code says how it went. Two hundred means OK, two oh one means created, four oh four means not found.", "200 OK, 201 Created, 404 Not found"),
           ("JSON is the text format most APIs use for data.", "JSON: data as text"),
       ], None,
       [
           new("Create api dot spec dot T S.", "tests/api.spec.ts", chapter="GET a resource"),
           type_("We use a free practice API called JSON placeholder. Notice there's no page here. The request fixture sends calls without any browser.",
                 IMPORT + "\n\nconst API = 'https://jsonplaceholder.typicode.com';\n\ntest('read one post', async ({ request }) => {\n  const response = await request.get(`${API}/posts/1`);\n  expect(response.status()).toBe(200);",
                 [("request", "sends HTTP calls"), ("get()", "read data"), ("status()", "the status code")]),
           type_("Then we turn the answer into an object with json, and check its fields. To match object checks only the fields we name.",
                 "\n\n  const post = await response.json();\n  expect(post).toMatchObject({ id: 1, userId: 1 });\n  expect(post.title.length).toBeGreaterThan(0);\n});", [("json()", "body as an object"), ("toMatchObject", "check some fields")]),
           run("One passed, in a fraction of a second.", cmd("api.spec.ts"), "1 passed"),
           type_("Post sends new data. Data is the body we send. This service answers with two oh one, created, and gives the new record an id.",
                 "\n\ntest('create a post', async ({ request }) => {\n  const response = await request.post(`${API}/posts`, {\n    data: { title: 'Hello', body: 'From Playwright', userId: 7 },\n  });\n  expect(response.status()).toBe(201);\n  expect(await response.json()).toMatchObject({ title: 'Hello', userId: 7 });\n});",
                 [("post()", "create data"), ("data", "the request body")], "POST"),
           type_("Negative tests matter too. Asking for a record that doesn't exist should give four oh four.",
                 "\n\ntest('missing post returns 404', async ({ request }) => {\n  const response = await request.get(`${API}/posts/999999`);\n  expect(response.status()).toBe(404);\n  expect(response.ok()).toBeFalsy();\n});",
                 [("ok()", "true for 2xx codes"), ("toBeFalsy()", "should be false")]),
           run("Three passed.", cmd("api.spec.ts"), "3 passed"),
           note("A common real world pattern is to create test data with the API, which is quick, and then check it in the user interface. Best of both worlds.", [("API to set up, UI to verify", "a common pattern")]),
           type_("Now mocking. Page route catches requests that match a pattern. Route fulfill answers them ourselves, without ever touching the server. Here our tiny page asks for users, and we reply with fake data.",
                 "\n\ntest('mock the users API', async ({ page }) => {\n  await page.route('**/users', (route) => route.fulfill({ json: [{ name: 'Mocked Asha' }] }));\n  await page.setContent(`<h1></h1><script>\n    fetch('https://jsonplaceholder.typicode.com/users').then((r) => r.json())\n      .then((list) => document.querySelector('h1').textContent = list[0].name);\n  </script>`);\n  await expect(page.getByRole('heading')).toHaveText('Mocked Asha');\n});",
                 [("page.route", "intercept requests"), ("**/users", "any address ending in /users"), ("fulfill", "send our own answer")], "Mocking"),
           run("Four passed. The page showed our fake name, not the server's.", cmd("api.spec.ts"), "4 passed"),
           type_("You can also make the server fail, to check your app shows a friendly message.",
                 "\n\ntest('server error shows a message', async ({ page }) => {\n  await page.route('**/users', (route) => route.fulfill({ status: 500 }));\n  await page.setContent(`<p></p><script>\n    fetch('https://jsonplaceholder.typicode.com/users')\n      .then((r) => document.querySelector('p').textContent = r.ok ? 'OK' : 'Something went wrong');\n  </script>`);\n  await expect(page.getByText('Something went wrong')).toBeVisible();\n});",
                 [("status: 500", "pretend the server crashed")]),
           type_("And you can block requests, like images, to make a test faster. Abort cancels the request.",
                 "\n\ntest('block images', async ({ page }) => {\n  await page.route('**/*.{png,jpg,jpeg}', (route) => route.abort());\n  await page.goto('https://www.saucedemo.com/');\n  await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();\n});",
                 [("route.abort()", "cancel the request")], "Blocking requests"),
           run("All six pass.", cmd("api.spec.ts"), "6 passed"),
       ],
       [("Recap.", None), ("request tests APIs without a browser.", "request.get / post"), ("Check status and JSON.", "status() and json()"), ("route fulfill mocks, route abort blocks.", "fulfill and abort"),
        ("Practice. Write a test that updates a post with put, and check the status.", "Practice: request.put")])

# ------------------------------------------------------------------ 16
lesson(16, "Playwright Authentication with storageState and Custom Fixtures (Course #16)",
       ("PLAYWRIGHT", "LOGIN ONCE", "+ Fixtures", "faster test suites"), ["storageState()", "test.use()", "base.extend()", "await use(page)"],
       "Log in once and reuse the session with storageState, then build your own fixtures to remove repeated setup.",
       "playwright authentication, storagestate, playwright fixtures, custom fixtures, test extend, login once",
       "Log in once,\nuse everywhere",
       "Hi! Imagine two hundred tests, and each one logs in first. That's minutes of waiting every single run. Today we log in once and reuse it, and then we'll create our own fixtures.",
       "Two ideas", [
           ("When you log in, the site stores cookies. Playwright can save them to a file and load them later.", "storageState: save the logged-in session"),
           ("A fixture is something a test asks for, like page. You can create your own.", "Fixture: ready-made setup a test asks for"),
       ], None,
       [
           new("First, a test whose only job is to log in and save the session. Create save login dot spec dot T S.", "tests/save-login.spec.ts", chapter="Save the session"),
           type_("It logs in the normal way, waits until the products page is shown, and then writes the cookies and local storage to a file called auth dot json.",
                 IMPORT + "\n\ntest('log in once', async ({ page }) => {\n" + LOGIN + "  await expect(page).toHaveURL(/inventory/);\n  await page.context().storageState({ path: 'auth.json' });\n});",
                 [("page.context()", "the page's browser context"), ("storageState", "save cookies and storage")]),
           run("Passed, and auth dot json now exists.", cmd("save-login.spec.ts"), "1 passed"),
           run("Never commit that file to Git, because it holds a live session. Add it to your git ignore list.", "Add-Content .gitignore 'auth.json'; Get-Content .gitignore", "auth.json", [("auth.json", "secret: never commit it")]),
           new("Now a second file that reuses it.", "tests/session.spec.ts", chapter="Reuse the session"),
           type_("Test use with storage state starts every test in this file already logged in. Look, there are no login steps. We go straight to the inventory page.",
                 IMPORT + "\n\ntest.use({ storageState: 'auth.json' });" + SLOW.replace("\n\ntest.use(", "\ntest.use(") + "\n\ntest('already logged in', async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/inventory.html');\n  await expect(page.getByText('Products')).toBeVisible();\n});",
                 [("test.use", "settings for this file"), ("storageState: 'auth.json'", "start logged in")]),
           watch("Watch. It lands directly on products, no login form.", "session.spec.ts", "1 passed"),
           note("In bigger projects you'd put the login in a setup project in the config, so it runs automatically before the other tests. The idea is exactly the same.", [("setup project", "runs first, saves the state")]),
           new("Now custom fixtures. Create fixtures dot spec dot T S.", "tests/fixtures.spec.ts", chapter="Custom fixtures"),
           type_("We import test as base, and extend it. Our new fixture is called shop page. Everything before use is the setup. Use hands the page to the test. Anything after use is the cleanup.",
                 "import { test as base, expect } from '@playwright/test';\n\nconst test = base.extend<{ shopPage: import('@playwright/test').Page }>({\n  shopPage: async ({ page }, use) => {\n" + LOGIN.replace("  await", "    await") + "    await use(page);\n    console.log('cleanup after the test');\n  },\n});",
                 [("base.extend", "add our own fixtures"), ("use(page)", "give it to the test"), ("test as base", "rename on import")]),
           type_("Now any test that asks for shop page gets a logged in page. Just like asking for page.",
                 "\n\ntest('add to cart', async ({ shopPage }) => {\n  await shopPage.getByRole('button', { name: 'Add to cart' }).first().click();\n  await expect(shopPage.locator('.shopping_cart_badge')).toHaveText('1');\n});\n\ntest('open the cart', async ({ shopPage }) => {\n  await shopPage.locator('.shopping_cart_link').click();\n  await expect(shopPage).toHaveURL(/cart/);\n});",
                 [("shopPage", "our fixture, ready to use")]),
           run("Two passed, and the cleanup message printed after each one. That's a fixture. Setup and cleanup in one place, and only for the tests that ask.", cmd("fixtures.spec.ts"), "2 passed"),
           note("Hooks or fixtures? A hook runs for every test in a file. A fixture runs only for tests that ask for it, and can be shared across files. As your project grows, prefer fixtures.", [("fixtures", "on demand and reusable")]),
       ],
       [("Recap.", None), ("storageState saves the session.", "storageState({ path })"), ("test.use loads it.", "test.use({ storageState })"), ("test.extend creates fixtures.", "base.extend + use()"),
        ("Keep session files out of Git.", "never commit auth.json"), ("Practice. Create a fixture that also adds one item to the cart.", "Practice: a cart fixture")])

# ------------------------------------------------------------------ 17
lesson(17, "Playwright Projects, Mobile Emulation, Visual and Accessibility Testing (Course #17)",
       ("PLAYWRIGHT", "BEYOND", "Clicks", "mobile, visual, a11y"), ["devices['Pixel 5']", "toHaveScreenshot()", "AxeBuilder", "--project"],
       "Run across browsers with projects, emulate a phone, catch visual changes with screenshots, and check accessibility with axe.",
       "playwright mobile testing, device emulation, visual testing, tohavescreenshot, playwright accessibility, axe core, cross browser",
       "Browsers, phones,\nlooks and access",
       "Welcome! A test can pass while the page looks broken, or works badly on a phone, or can't be used with a screen reader. Today we cover all of that.",
       "Four checks", [
           ("Projects run the same tests in different browsers.", "Cross-browser with projects"), ("Emulation imitates a phone's screen and touch.", "Mobile emulation"),
           ("Visual tests compare screenshots.", "Visual comparison"), ("Accessibility tests find problems for people using assistive technology.", "Accessibility"),
       ], None,
       [
           new("Create beyond dot spec dot T S.", "tests/beyond.spec.ts", chapter="Across browsers"),
           type_("A simple test first.", IMPORT + "\n\ntest('title is right', async ({ page, browserName }) => {\n  await page.goto('https://playwright.dev/');\n  console.log('running in', browserName);\n  await expect(page).toHaveTitle(/Playwright/);\n});",
                 [("browserName", "which engine is running")]),
           run("Without a project flag it runs in all three configured browsers. Chromium, Firefox and WebKit. Three passed.", "npx playwright test beyond.spec.ts --reporter=list", "3 passed"),
           new("Mobile next. Create mobile dot spec dot T S.", "tests/mobile.spec.ts", chapter="Mobile emulation"),
           type_("Devices is a list of ready profiles. Pixel five sets the screen size, touch, and the user agent. Then we check the width is a phone width. Remember, it's emulation, not a real phone.",
                 "import { test, expect, devices } from '@playwright/test';\n\ntest.use({ ...devices['Pixel 5'] });\ntest.use({ launchOptions: { slowMo: 800 } });\n\ntest('phone layout', async ({ page }) => {\n  await page.goto('https://playwright.dev/');\n  expect(page.viewportSize()?.width).toBeLessThan(500);\n  await expect(page).toHaveTitle(/Playwright/);\n});",
                 [("devices['Pixel 5']", "a phone profile"), ("viewportSize()", "window size")]),
           watch("See how narrow the window is. The site switches to its mobile layout.", "mobile.spec.ts", "1 passed"),
           new("Now visual testing. Create visual dot spec dot T S.", "tests/visual.spec.ts", chapter="Visual comparison"),
           type_("To have screenshot compares the page with a saved picture. We draw a simple box so the result is predictable.",
                 IMPORT + "\n\ntest('the card looks the same', async ({ page }) => {\n  await page.setContent('<div style=\"width:300px;height:120px;background:green;color:white;font-size:32px\">Pay now</div>');\n  await expect(page.locator('div')).toHaveScreenshot('card.png');\n});",
                 [("toHaveScreenshot", "compare with a saved image")]),
           run("The first run fails on purpose, because there's no saved picture yet. Playwright saves one as the reference.", cmd("visual.spec.ts"), "1 failed"),
           run("Run it again. Now there's a reference, and it matches.", cmd("visual.spec.ts"), "1 passed"),
           edit("Someone changes the colour to red, by mistake.", "background:green", "await page.setContent('<div style=\"width:300px;height:120px;background:red;color:white;font-size:32px\">Pay now</div>');"),
           run("The test catches it. The report even gives you expected, actual and a difference image.", cmd("visual.spec.ts"), "1 failed", [("visual diff", "what changed, highlighted")]),
           note("When a design change is intended, update the reference with the update snapshots flag, and review the new image before committing it.", [("--update-snapshots", "accept the new look")]),
           run("Finally accessibility. We add the axe library, made by Deque.", "npm install -D @axe-core/playwright", "added", [("@axe-core/playwright", "accessibility checker")], "Accessibility"),
           new("Create a11y dot spec dot T S.", "tests/a11y.spec.ts"),
           type_("Axe scans the page and lists violations. Our image has no alt text, so a screen reader can't describe it.",
                 IMPORT + "\nimport AxeBuilder from '@axe-core/playwright';\n\ntest('no accessibility violations', async ({ page }) => {\n  await page.setContent('<html lang=\"en\"><head><title>Shop</title></head><body><main><h1>Shop</h1><img src=\"cart.png\"></main></body></html>');\n  const results = await new AxeBuilder({ page }).analyze();\n  expect(results.violations.map((v) => v.id)).toEqual([]);\n});",
                 [("AxeBuilder", "runs the accessibility scan"), ("violations", "problems found")]),
           run("It fails, and names the rule, image alt. That's a real problem for real users.", cmd("a11y.spec.ts"), "image-alt"),
           edit("Add a short description to the image.", "<img src=", "await page.setContent('<html lang=\"en\"><head><title>Shop</title></head><body><main><h1>Shop</h1><img src=\"cart.png\" alt=\"Shopping cart\"></main></body></html>');"),
           run("Passed. Automated checks find many issues, but not all of them, so human testing still matters.", cmd("a11y.spec.ts"), "1 passed"),
       ],
       [("Recap.", None), ("Projects give cross browser coverage.", "projects: chromium, firefox, webkit"), ("devices emulates phones.", "devices['Pixel 5']"), ("toHaveScreenshot catches visual changes.", "toHaveScreenshot"),
        ("AxeBuilder finds accessibility issues.", "AxeBuilder().analyze()"), ("Practice. Scan the Swag Labs login page with axe and read the results.", "Practice: scan a real page")])

# ------------------------------------------------------------------ 18
lesson(18, "Page Object Model, Test Data and Environments: Build a Framework (Course #18)",
       ("PLAYWRIGHT", "FRAMEWORK", "Page Objects", "data and env"), ["pages/", "LoginPage", "data/users.ts", "process.env"],
       "Build a small professional framework: page objects, component objects, test data files and environment settings.",
       "page object model playwright, playwright framework, component object, test data, environment variables, typescript framework",
       "Building a\nframework",
       "Welcome back! When the same locator appears in twenty tests, one small change means twenty edits. The page object model fixes that, and today we build a small, clean framework with it.",
       "The folders", [
           ("Pages hold one class per screen, with its locators and actions.", "pages/: one class per screen"), ("Data holds test users and values.", "data/: test data"),
           ("Tests only describe behaviour.", "tests/: behaviour only"), ("And environment variables switch between test and production sites.", "process.env: which site to test"),
       ], ("export class LoginPage {\n  constructor(private page: Page) {}\n\n  async login(user: string, password: string) {\n    await this.page.getByPlaceholder('Username').fill(user);\n    await this.page.getByPlaceholder('Password').fill(password);\n  }\n}", [
           ("This is what a page object looks like. Everything you learned about classes is here.", ([], None)),
           ("The constructor receives the page and keeps it, because of the word private.", ([2], ("private page: Page", "store the page inside the class"))),
           ("A method groups the steps of logging in. Tests call login, and don't care how it works.", ([4, 5, 6], ("async login()", "a reusable action"))),
       ]),
       [
           new("Test data first. Create users dot T S inside a data folder.", "data/users.ts", chapter="Test data"),
           type_("One place for our users. As const means these values never change.", "export const users = {\n  standard: { name: 'standard_user', password: 'secret_sauce' },\n  locked: { name: 'locked_out_user', password: 'secret_sauce' },\n} as const;", [("as const", "read-only values")]),
           new("Now the first page object, LoginPage dot T S in a pages folder.", "pages/LoginPage.ts", chapter="Page objects"),
           type_("We import the Page type. The base address comes from an environment variable, and if it isn't set, we use the practice site. The two question marks mean, use this instead if the left side is empty.",
                 "import type { Page } from '@playwright/test';\n\nexport const BASE = process.env.SHOP_URL ?? 'https://www.saucedemo.com';", [("process.env", "settings from the machine"), ("??", "fallback value"), ("import type", "only for type checking")]),
           type_("The class. Open goes to the login screen, and login fills the form and submits it.",
                 "\n\nexport class LoginPage {\n  constructor(private page: Page) {}\n\n  async open() {\n    await this.page.goto(BASE);\n  }\n\n  async login(user: { name: string; password: string }) {\n    await this.page.getByPlaceholder('Username').fill(user.name);\n    await this.page.getByPlaceholder('Password').fill(user.password);\n    await this.page.getByRole('button', { name: 'Login' }).click();\n  }\n}",
                 [("this.page", "the page kept by the class")]),
           new("A second one, InventoryPage.", "pages/InventoryPage.ts"),
           type_("It also has a small component, the product card, as a method that returns the card by name. Locators are built once and used everywhere.",
                 "import type { Page } from '@playwright/test';\n\nexport class InventoryPage {\n  constructor(private page: Page) {}\n\n  readonly title = () => this.page.getByText('Products');\n  readonly badge = () => this.page.locator('.shopping_cart_badge');\n\n  card(name: string) {\n    return this.page.locator('.inventory_item').filter({ hasText: name });\n  }\n\n  async add(name: string) {\n    await this.card(name).getByRole('button', { name: 'Add to cart' }).click();\n  }\n}",
                 [("readonly", "cannot be reassigned"), ("card(name)", "component: one product")]),
           new("Now the test, shop dot spec dot T S.", "tests/shop.spec.ts", chapter="Tests that read like English"),
           type_("Import the page objects and data. Each test reads like a short story.",
                 IMPORT + "\nimport { users } from '../data/users';\nimport { InventoryPage } from '../pages/InventoryPage';\nimport { LoginPage } from '../pages/LoginPage';" + SLOW,
                 [("../", "go up one folder")]),
           type_("Open, log in, add two products, check the badge. No selectors in sight.",
                 "\n\ntest('add two products', async ({ page }) => {\n  const login = new LoginPage(page);\n  const shop = new InventoryPage(page);\n  await login.open();\n  await login.login(users.standard);\n  await shop.add('Sauce Labs Backpack');\n  await shop.add('Sauce Labs Bike Light');\n  await expect(shop.badge()).toHaveText('2');\n});",
                 [("new LoginPage(page)", "create the page object")]),
           watch("Watch the whole flow.", "shop.spec.ts", "1 passed"),
           type_("A negative case with the locked user, reusing the very same page object.",
                 "\n\ntest('locked user sees an error', async ({ page }) => {\n  const login = new LoginPage(page);\n  await login.open();\n  await login.login(users.locked);\n  await expect(page.getByText('locked out')).toBeVisible();\n});"),
           run("Two passed. If the login screen changes tomorrow, we fix one file.", cmd("shop.spec.ts"), "2 passed"),
           run("To test another environment, set the variable before running. Here we point it at the same site, just to show how.", "$env:SHOP_URL='https://www.saucedemo.com'; " + cmd("shop.spec.ts"), "2 passed", [("$env:SHOP_URL", "set a variable in PowerShell")]),
           note("For passwords in real projects, never put them in the code. Use environment variables or your CI secrets. These ones are public demo logins, printed on the practice site itself.", [("secrets", "never in source code")], "Keep secrets safe"),
       ],
       [("Recap.", None), ("Page objects hold locators and actions.", "pages/: locators + actions"), ("Data lives in its own files.", "data/: users"), ("Environment variables choose the target.", "process.env.SHOP_URL"),
        ("Practice. Add a cart page object with a method to remove an item.", "Practice: CartPage")])

# ------------------------------------------------------------------ 19
WORKFLOW = """name: Playwright Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: lts/*
      - run: npm ci
      - run: npx playwright install --with-deps
      - run: npx playwright test
      - uses: actions/upload-artifact@v4
        if: ${{ !cancelled() }}
        with:
          name: playwright-report
          path: playwright-report/"""
lesson(19, "Playwright Reports, GitHub Actions CI, Sharding and Docker (Course #19)",
       ("PLAYWRIGHT", "CI / CD", "Reports", "GitHub Actions"), ["--reporter=", "--shard=1/2", "playwright.yml", "docker run"],
       "Choose reporters, understand a GitHub Actions workflow line by line, split a run with sharding, and where Docker fits.",
       "playwright github actions, playwright ci, playwright reports, junit reporter, sharding, playwright docker",
       "Reports and\ncontinuous integration",
       "Hi! Tests that only run on your laptop don't protect the team. Today we look at reports, and at running tests automatically on every code change.",
       "Terms", [
           ("A reporter decides how results are shown.", "Reporter: how results look"), ("CI is a server that runs tests automatically.", "CI: automatic test runs"),
           ("Sharding splits one run across several machines.", "Sharding: split the work"), ("Docker packages an environment so it's the same everywhere.", "Docker: same environment everywhere"),
       ], None,
       [
           new("A couple of tests to report on.", "tests/report.spec.ts", chapter="Reporters"),
           type_("Four tiny tests.", IMPORT + "\n\nfor (const n of [1, 2, 3, 4]) {\n  test(`check ${n}`, async () => {\n    expect(n).toBeLessThan(5);\n  });\n}", [("for loop", "creates four tests")]),
           run("The list reporter prints one line per test.", cmd("report.spec.ts"), "4 passed"),
           run("Dot prints a single dot per test. Great for huge runs.", "npx playwright test report.spec.ts --project=chromium --reporter=dot", "4 passed", [("--reporter=dot", "compact output")]),
           run("J unit produces an XML file that CI tools understand.", "npx playwright test report.spec.ts --project=chromium --reporter=junit", "testsuites", [("junit", "XML for CI tools")]),
           run("Sharding. One of two runs the first half.", cmd("report.spec.ts", " --shard=1/2"), "2 passed", [("--shard=1/2", "part 1 of 2")], "Sharding"),
           run("And two of two runs the rest. On CI, each shard runs on its own machine, so the run finishes sooner.", cmd("report.spec.ts", " --shard=2/2"), "2 passed"),
           run("Now the pipeline. Create the folders GitHub expects.", "mkdir .github/workflows", "workflows", [(".github/workflows", "GitHub reads pipelines here")], "GitHub Actions"),
           new("Create the workflow file.", ".github/workflows/playwright.yml"),
           type_("On push and pull request, run the job on a fresh Ubuntu machine. Check out the code, and install Node.",
                 "\n".join(WORKFLOW.split("\n")[:11]), [("on:", "when to run"), ("runs-on", "the machine"), ("uses:", "a ready-made step")]),
           type_("N P M C I installs exactly what the lock file says. Install with deps downloads the browsers and the system libraries. Then we run the tests, and upload the report even if tests fail.",
                 "\n" + "\n".join(WORKFLOW.split("\n")[11:]), [("npm ci", "clean, exact install"), ("upload-artifact", "keep the report"), ("!cancelled()", "also when tests fail")]),
           note("To see it run, commit these files and push to GitHub, then open the Actions tab of your repository. A green tick means passed, a red cross means something failed, and the report is attached to the run.",
                [("Actions tab", "results on GitHub")]),
           note("Docker is the other half. Microsoft publishes a Playwright image with the browsers already installed, and you can run your tests inside it, so your laptop and the server behave the same. I'm describing it here rather than running it, because this recording machine can't run Linux containers.",
                [("mcr.microsoft.com/playwright", "official Docker image")], "Docker"),
       ],
       [("Recap.", None), ("Reporters shape the output.", "list, dot, junit, html"), ("Shards split the run.", "--shard=x/y"), ("A workflow runs tests on every push.", ".github/workflows/*.yml"),
        ("Docker keeps environments the same.", "official Playwright image"), ("Practice. Push your project to GitHub and watch the workflow run.", "Practice: run it on GitHub")])

# ------------------------------------------------------------------ 20
lesson(20, "Playwright Codegen, VS Code Extension and Git for Testers (Course #20)",
       ("PLAYWRIGHT", "TOOLS", "Codegen + Git", "work like a pro"), ["codegen", "code --install-", "  extension", "git commit"],
       "Record tests with Codegen, install the Playwright VS Code extension, and save your work with Git.",
       "playwright codegen, record playwright test, playwright vs code extension, git for testers, git commit tutorial",
       "Tools that save\nyou time",
       "Welcome! Today is about tools. One that writes test code while you click, one that brings Playwright into the editor, and one that keeps your work safe.",
       "Three tools", [
           ("Codegen records your clicks and turns them into code.", "Codegen: record actions as code"), ("The VS Code extension runs and debugs tests with a click.", "Playwright extension for VS Code"), ("Git saves versions of your work.", "Git: version history"),
       ], None,
       [
           window("Codegen. It opens a browser and the Inspector. Everything I do in that browser is written as code in the Inspector.", "npx playwright codegen https://www.saucedemo.com", r".*Playwright Inspector.*", 12, [("codegen", "record a test")], "Codegen"),
           close("Codegen picks good locators, like get by placeholder and get by role. Treat its output as a first draft. Rename the test, add real assertions, and remove extra clicks."),
           run("The official extension is published by Microsoft. We can install it from the terminal.", "code --install-extension ms-playwright.playwright", "ms-playwright", [("ms-playwright.playwright", "official extension")], "VS Code extension"),
           note("After installing, a Testing icon appears in the side bar. There you can run or debug any test with one click, pick locators from the browser, and record new tests.", [("Testing view", "run and debug tests")]),
           run("Now Git. Check it's installed.", "git --version", "git version", chapter="Git basics"),
           run("Git init turns this folder into a repository.", "git init", "repository", [("git init", "start tracking")]),
           run("Status shows what changed. Notice node modules isn't listed, thanks to git ignore.", "git status", "Untracked", [("git status", "what changed?")]),
           run("Add stages the files, which means, these go into the next save.", "git add .; git status --short", "playwright.config.ts", [("git add .", "stage everything")]),
           run("Commit saves them with a message that says why.", "git commit -m 'Add first tests'", "Add first tests", [("git commit -m", "save with a message")]),
           run("And log shows the history.", "git log --oneline", "Add first tests"),
           note("To share it, create an empty repository on GitHub, add it as a remote, and push. From then on, commit small changes often, with clear messages.", [("git remote add", "connect to GitHub"), ("git push", "upload commits")]),
       ],
       [("Recap.", None), ("Codegen gives you a first draft.", "npx playwright codegen"), ("The extension runs tests inside VS Code.", "Testing view"), ("Git: add, commit, push.", "git add, commit, push"),
        ("Practice. Record a logout flow with Codegen, and commit it. Next is the big finale.", "Practice: record and commit")],
       setup=["git config --global user.name \"RK Learner\"", "git config --global user.email \"learner@example.com\""], files={"tests/home.spec.ts": IMPORT + "\n"})

# ------------------------------------------------------------------ 21
lesson(21, "Agentic Test Automation: Real Website with Playwright MCP, VS Code and Copilot (Final)",
       ("AGENTIC", "PLAYWRIGHT", "MCP + Copilot", "real project"), ["mcp.json", "@playwright/mcp", "init-agents", "agent: generator"],
       "A full real project on Swag Labs: explore the site, choose locators, set up the Playwright MCP server and test agents in VS Code, prompt an agent, then build, run, debug and report a purchase test.",
       "playwright mcp, mcp server, github copilot playwright, agentic testing, playwright agents, planner generator healer, ai test automation, vs code mcp",
       "The agentic way:\na real project",
       "Welcome to the final lesson. This is where everything comes together. We'll take a real practice shop, find its elements, connect an AI assistant to a real browser using M C P, and build a complete purchase test. Take your time. This one's worth it.",
       "Agentic testing in plain words", [
           ("A normal AI chat only writes text. An agent can also take actions with tools.", "Agent: an AI that can use tools"),
           ("M C P, the Model Context Protocol, is a standard way to give an AI those tools.", "MCP: a standard plug for AI tools"),
           ("The Playwright M C P server gives the AI a real browser. It can open pages, read them, click and type.", "Playwright MCP: a browser for the AI"),
           ("You stay the engineer. You give the goal, review the code, and decide if the test is right.", "You review and decide"),
       ], None,
       [
           window("Before asking any AI, know the site yourself. I open Codegen on the shop, so we can see the screen and the locators Playwright suggests.", "npx playwright codegen https://www.saucedemo.com", r".*Playwright Inspector.*", 14, [("explore first", "know what you are testing")], "Understand the application"),
           close("The journey we want to test is: log in, add a product, open the cart, check out, fill in details, finish, and see the thank you message. That's our requirement."),
           note("For locators, this site gives its elements a data test attribute, which is ideal. Right click an element, choose Inspect, and you'll see it. We tell Playwright that our test id attribute is data test.", [("data-test", "the site's testing attribute")]),
           show("In the config, inside use, we add test id attribute.", "playwright.config.ts", "use: {", 1, [("use", "settings for all tests")], "Locator strategy"),
           edit("Now get by test id reads data test.", "// baseURL:", "testIdAttribute: 'data-test',"),
           run("Make the folder VS Code reads its M C P settings from.", "mkdir .vscode", ".vscode", chapter="Set up the MCP server"),
           new("Inside it, create mcp dot json.", ".vscode/mcp.json"),
           type_("This tells VS Code there is a server named playwright. To start it, run n p x with the Playwright M C P package, at the latest version.",
                 "{\n  \"servers\": {\n    \"playwright\": {\n      \"command\": \"npx\",\n      \"args\": [\"-y\", \"@playwright/mcp@latest\"]\n    }\n  }\n}",
                 [("servers", "MCP servers VS Code can start"), ("@playwright/mcp", "Microsoft's Playwright MCP server")]),
           dict(do="mcp_start", say="Above the server name, VS Code shows a Start button. I click it. VS Code downloads and starts the server, and then shows Running, with the number of tools it offers. Those tools are what an agent uses, such as navigate, click, type and take a snapshot.",
                card=[("Start", "launch the MCP server"), ("tools", "actions the AI may use")], chapter=None),
           note("A word on safety. An M C P server runs programs on your machine and lets an AI act in a browser. Only add servers you trust, read what each tool does before approving it, and never let an agent loose on a production site with real accounts.", [("trust and review", "before you approve")], "Security first"),
           run("Playwright also ships ready made test agents. This command adds their instructions to the project, for VS Code.", "npx playwright init-agents --loop=vscode", "Done", [("init-agents", "add the official test agents"), ("--loop=vscode", "for VS Code")], "Playwright test agents"),
           run("Here are the three agent files it created.", "dir .github/agents", "planner", [(".github/agents", "the agents' instructions")]),
           note("There are three. The planner explores the site and writes a test plan. The generator turns the plan into test code. The healer runs failing tests and suggests repairs. Suggests. It can't guarantee they're correct, so you always review.", [("planner", "writes the plan"), ("generator", "writes the tests"), ("healer", "suggests fixes")]),
           show("In VS Code's Copilot Chat, you choose Agent mode, pick the planner, and write your goal clearly. Here's a good prompt. Name the site, the login, the journey, and what proves success.", "prompts.md", "Planner prompt", 5, [("good prompt", "site, data, steps, expected result")], "Prompting the agents"),
           show("Then the generator prompt, with rules for the code. And a healer prompt for failures. Keep this file, and reuse it in your projects.", "prompts.md", "Generator prompt", 6, [("rules", "locators, page objects, assertions")]),
           new("Whatever the agent writes, it should look like this when you're done reviewing. A page object first.", "pages/Shop.ts", chapter="The reviewed solution"),
           type_("One class for the journey. Each method is a step a user would take, built with test ids.",
                 "import type { Page } from '@playwright/test';\n\nexport class Shop {\n  constructor(private page: Page) {}\n\n  async login(user: string, password: string) {\n    await this.page.goto('https://www.saucedemo.com/');\n    await this.page.getByTestId('username').fill(user);\n    await this.page.getByTestId('password').fill(password);\n    await this.page.getByTestId('login-button').click();\n  }\n\n  async addBackpack() {\n    await this.page.getByTestId('add-to-cart-sauce-labs-backpack').click();\n  }",
                 [("getByTestId", "reads data-test")]),
           type_("Check out opens the cart, starts checkout, fills the details and continues.",
                 "\n\n  async checkout(first: string, last: string, zip: string) {\n    await this.page.getByTestId('shopping-cart-link').click();\n    await this.page.getByTestId('checkout').click();\n    await this.page.getByTestId('firstName').fill(first);\n    await this.page.getByTestId('lastName').fill(last);\n    await this.page.getByTestId('postalCode').fill(zip);\n    await this.page.getByTestId('continue').click();\n  }\n}"),
           new("And the test.", "tests/purchase.spec.ts"),
           type_("It reads like the requirement we wrote at the start. The two assertions are the proof. The price shown before finishing, and the thank you message at the end.",
                 IMPORT + "\nimport { Shop } from '../pages/Shop';" + SLOW + "\n\ntest('a customer can buy the backpack', async ({ page }) => {\n  const shop = new Shop(page);\n  await shop.login('standard_user', 'secret_sauce');\n  await shop.addBackpack();\n  await shop.checkout('Asha', 'Rao', '560001');\n  await expect(page.getByTestId('subtotal-label')).toContainText('29.99');\n  await page.getByTestId('finish').click();\n  await expect(page.getByTestId('complete-header')).toHaveText('Thank you for your order');\n});",
                 [("toContainText('29.99')", "the price is right"), ("complete-header", "proof the order finished")]),
           watch("Watch the whole purchase happen in a real browser.", "purchase.spec.ts", "Expected", [("review", "compare expected and received")]),
           note("It failed, and this is exactly why we review. Read the error. Expected thank you for your order, but received the same words with an exclamation mark. The app is right. Our expected text was slightly wrong. This is the kind of small mistake an AI or a human can make.",
                [("Expected vs Received", "the difference is one character")], "Investigate a real failure"),
           edit("Fix the assertion to match what the site really says.", "toHaveText('Thank you", "await expect(page.getByTestId('complete-header')).toHaveText('Thank you for your order!');"),
           watch("Run it again. Green.", "purchase.spec.ts", "1 passed"),
           run("A test that passes once isn't proven. Run it three times in a row to check it's stable.", cmd("purchase.spec.ts", " --repeat-each=3"), "3 passed", [("--repeat-each=3", "check stability")], "Prove it is stable"),

           new("Now let's get hands on with finding elements on this site. Create locators dot spec dot T S.", "tests/locators.spec.ts", chapter="Locating elements, hands on"),
           type_("The same screen can be searched in different ways. By test id, which reads the data test attribute. By placeholder, which is the grey hint inside the box. By role, which means, a button with this name. And by a CSS selector, where the hash sign means id.",
                 IMPORT + SLOW + "\n\ntest('find elements in different ways', async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n\n  await expect(page.getByTestId('username')).toBeVisible();\n  await expect(page.getByPlaceholder('Password')).toBeVisible();\n  await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();\n  await expect(page.locator('#login-button')).toBeVisible();",
                 [("getByTestId", "the data-test attribute"), ("getByRole", "what the user sees"), ("#login-button", "CSS: element with this id")]),
           type_("After logging in there are six products. To click the button of one particular product, first filter the cards by its name, then search for the button inside that card only.",
                 "\n\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n  await expect(page.getByTestId('inventory-item')).toHaveCount(6);\n\n  const light = page.getByTestId('inventory-item').filter({ hasText: 'Bike Light' });\n  await light.getByRole('button', { name: 'Add to cart' }).click();\n  await expect(page.getByTestId('shopping-cart-badge')).toHaveText('1');\n});",
                 [("toHaveCount(6)", "six matches"), ("filter({ hasText })", "keep the card with this text")]),
           watch("Watch each locator find its element in the browser.", "locators.spec.ts", "1 passed"),

           new("Good testing also checks what should not work. Create negative dot spec dot T S.", "tests/negative.spec.ts", chapter="Negative tests"),
           type_("This site has a locked out demo user. The test expects an error message, and expects us to stay on the login page.",
                 IMPORT + "\nimport { Shop } from '../pages/Shop';" + SLOW + "\n\ntest('a locked out user cannot log in', async ({ page }) => {\n  const shop = new Shop(page);\n  await shop.login('locked_out_user', 'secret_sauce');\n  await expect(page.getByTestId('error')).toContainText('locked out');\n  await expect(page).toHaveURL('https://www.saucedemo.com/');\n});",
                 [("locked_out_user", "a demo user that must fail"), ("toHaveURL", "we did not move on")]),
           type_("Second negative case. We leave the first name empty at checkout. Our page object already accepts any value, so we simply pass an empty string.",
                 "\n\ntest('checkout needs a first name', async ({ page }) => {\n  const shop = new Shop(page);\n  await shop.login('standard_user', 'secret_sauce');\n  await shop.addBackpack();\n  await shop.checkout('', 'Rao', '560001');\n  await expect(page.getByTestId('error')).toContainText('First Name is required');\n});",
                 [("''", "an empty value"), ("getByTestId('error')", "the error message")]),
           watch("Both errors appear, exactly as the tests expect.", "negative.spec.ts", "2 passed"),

           new("One more journey. Sorting, and removing from the cart. Create cart dot spec dot T S.", "tests/cart.spec.ts", chapter="Sorting and cart tests"),
           type_("Before each test we log in with the page object, so the login steps are written only once.",
                 IMPORT + "\nimport { Shop } from '../pages/Shop';" + SLOW + "\n\ntest.beforeEach(async ({ page }) => {\n  await new Shop(page).login('standard_user', 'secret_sauce');\n});",
                 [("beforeEach", "runs before every test")]),
           type_("To test sorting, choose low to high in the dropdown, then check that the first price is the cheapest one.",
                 "\n\ntest('sort by price, low to high', async ({ page }) => {\n  await page.getByTestId('product-sort-container').selectOption('lohi');\n  await expect(page.getByTestId('inventory-item-price').first()).toHaveText('$7.99');\n});",
                 [("selectOption", "choose from a dropdown"), ("first()", "the top result")]),
           type_("And add a product, remove it, and confirm the cart badge is gone.",
                 "\n\ntest('remove a product from the cart', async ({ page }) => {\n  await new Shop(page).addBackpack();\n  await page.getByTestId('remove-sauce-labs-backpack').click();\n  await expect(page.getByTestId('shopping-cart-badge')).toHaveCount(0);\n});",
                 [("toHaveCount(0)", "it is no longer there")]),
           watch("Two more passes.", "cart.spec.ts", "2 passed"),

           run("When something fails on another machine, a trace helps. Run the purchase test with trace on.", cmd("purchase.spec.ts", " --trace on"), "1 passed", [("--trace on", "record every step")], "Inspect the trace"),
           window("Open the trace file. On the left is every action. Click one, and you see the page at that moment, the locator used, and how long it took.",
                  "npx playwright show-trace (Get-ChildItem test-results -Recurse -Filter trace.zip)[0].FullName", r".*Trace Viewer.*", 12, [("show-trace", "replay a recorded test")]),
           close("This is also what you attach when you report a bug, because your teammate can replay exactly what happened."),
           run("Now run the whole project together, the way your team would before a release.", "npx playwright test --project=chromium --reporter=list", "passed", [("all files", "the full regression")], "Full regression run"),
           run("Then across all three browsers.", "npx playwright test purchase.spec.ts --reporter=list", "3 passed"),
           run("Finally, a report you can share with your team.", "npx playwright test purchase.spec.ts --reporter=html", "3 passed", [("--reporter=html", "shareable report")], "Report"),
           dict(do="report_open", say="Open it. Every browser, every step, and how long it took.", card=[("show-report", "open the HTML report")], chapter=None),
           dict(do="report_close", say="That's a complete project. Understand, plan, connect the tools, generate, review, run, fix, and report.", card=None, chapter=None),
       ],
       [("Let's recap the whole agentic workflow.", None), ("Know the application and write the requirement.", "1. Understand and define"), ("Connect the MCP server and agents.", "2. MCP server and agents"),
        ("Prompt clearly, then review everything.", "3. Prompt, then review"), ("Run, investigate, fix, and repeat for stability.", "4. Run, fix, repeat"),
        ("Your assignment. Automate logout, and buying two products in one order.", "Assignment: logout, two products")],
       [("You've reached the end of the course. Tell me in the comments what you want to learn next.", "What should we teach next?"), ("And subscribe to R K Tech Learning. Thank you, and happy testing!", "Subscribe to RK Tech Learning")],
       ai=True, files={"prompts.md": """# Prompts for the Playwright agents

## Planner prompt
Explore https://www.saucedemo.com with the Playwright tools.
Log in as standard_user / secret_sauce (public demo login).
Plan tests for: add a product, check out, and finish the order.
Include the expected result of every step and one negative case.

## Generator prompt
Generate TypeScript tests from the approved plan.
Use getByRole, getByLabel or getByTestId (data-test). No XPath.
Put page actions in a page object in pages/.
Every test needs a meaningful assertion and no fixed waits.
Run the tests and show me the real results.

## Healer prompt
Run the failing test, explain the root cause, and suggest a fix.
Do not weaken assertions or skip tests to make them pass.
"""})
