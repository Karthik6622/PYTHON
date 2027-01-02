"""The 52-video roadmap, videos 5-46: recorded material merged per lesson, plus the requested new sections."""
import re

from content import edit, new, note, run, show, type_
from content_more_a import IMPORT, SLOW, cmd, watch
from detailed import SECTIONS
from extras import EXTRAS
from more import FINAL_COURSE, HEAD, OPEN, ORDER, enrich


def section(heading, points, steps, recap, files=None, **more):
    return dict(heading=heading, points=points, steps=steps, recap=recap, files=files or {}, more=more)


def file(say, path, chapter, *chunks):
    return [new(say, path, chapter=chapter)] + [type_(text, code, card) for text, code, card in chunks]


def node(say, name, expect, card=None):
    return run(say, f"node basics/{name}", expect, card)


def tsc(say, expect, card=None):
    return run(say, "npx tsc --noEmit", expect, card)


NEW = {}

# ------------------------------------------------------------ TypeScript
NEW[7] = section("More about values", [("var is the old way to declare. Read it, but write const and let.", "var: the old way"), ("Null means deliberately empty, undefined means not set yet.", "null and undefined"), ("TypeScript can often work out the type itself. That is inference.", "Inference and annotation")],
    file("Create more values dot T S.", "basics/more-values.ts", "var, null and undefined",
         ("Var ignores blocks, so the value leaks out of the braces. That surprise is why we use let and const.", "if (true) {\n  var leaked = 'I escaped the block';\n}\nconsole.log(leaked);\n", [("var", "ignores blocks")]),
         ("Undefined is a variable with no value yet. Null is an empty value we chose. The vertical bar means either type is allowed.", "\nlet coupon: string | undefined;\nlet selected: string | null = null;\nconsole.log(coupon, selected);\n", [("undefined", "not set"), ("null", "empty on purpose")]),
         ("Inference and annotation. The first type is worked out for us, the second we write ourselves. Then typical test data.", "\nlet retries = 2;\nconst baseUrl: string = 'https://www.saucedemo.com';\nconst isHeadless: boolean = true;\nconsole.log(typeof retries, baseUrl, isHeadless);", [("inferred", "TypeScript decides"), (": type", "you decide")]))
    + [node("Run it. The escaped value, the two empty values, then the type number that TypeScript inferred.", "more-values.ts", "number"),
       type_("Now a mistake. Retries was inferred as a number, so giving it text is wrong.", "\nretries = 'three';", None),
       tsc("The checker catches it, even though we never wrote the type.", "TS2322", [("TS2322", "wrong type")]),
       edit("Use a number.", "retries = 'three';", "retries = 3;"), tsc("No output means no errors. We print a word to confirm.", "", None)],
    ["var ignores blocks, prefer const.", "Inferred types are still checked."])

NEW[8] = section("Functions for automation", [("A return type says what comes back.", "Return type"), ("A question mark makes a parameter optional.", "Optional parameter"), ("Test frameworks are mostly small reusable functions.", "Reusable helpers")],
    file("Create helpers dot T S.", "basics/helpers-demo.ts", "Reusable automation functions",
         ("A helper that builds an address. The type after the brackets is the return type. The query is optional.", "function buildUrl(path: string, query?: string): string {\n  const url = `https://shop.example.com/${path}`;\n  return query ? `${url}?q=${query}` : url;\n}\n\nconsole.log(buildUrl('cart'));\nconsole.log(buildUrl('search', 'bag'));\n", [("?:", "optional"), ("): string", "return type")]),
         ("A second helper with a default value, which makes a unique user name for tests.", "\nconst uniqueName = (prefix = 'user'): string => `${prefix}_${Date.now()}`;\nconsole.log(uniqueName());\nconsole.log(uniqueName('buyer'));", [("prefix = 'user'", "default"), ("Date.now()", "a changing number")]))
    + [node("Run it. Two addresses, and two unique names.", "helpers-demo.ts", "search?q=bag")],
    ["Optional parameters use a question mark.", "Return types document what comes back."], ts=True)

NEW[9] = section("Handling test data", [("Array methods search and check lists.", "find, some, every, reduce"), ("Destructuring pulls values out in one line.", "Destructuring"), ("Optional chaining reads safely when something is missing.", "Optional chaining ?.")],
    file("Create data dot T S.", "basics/data.ts", "Array methods",
         ("Product test data. Find returns one match, some asks if any match, every asks if all match, and reduce adds them up.", "const products = [\n  { name: 'Bag', price: 30, tags: ['sale'] },\n  { name: 'Lamp', price: 15, tags: [] as string[] },\n];\n\nconsole.log(products.find((p) => p.price < 20)?.name);\nconsole.log(products.some((p) => p.price > 25));\nconsole.log(products.every((p) => p.price > 20));\nconsole.log(products.reduce((total, p) => total + p.price, 0));\n", [("find / some / every", "search and check"), ("reduce", "combine into one")]),
         ("Destructuring takes values out of an object or an array. Three dots collect the rest.", "\nconst [first, ...others] = products;\nconst { name, price } = first;\nconsole.log(name, price, others.length);\n", [("{ name, price }", "from an object"), ("[first]", "from an array")]),
         ("Optional chaining stops safely at a missing value, and two question marks give a fallback.", "\nconst order: { coupon?: { code: string } } = {};\nconsole.log(order.coupon?.code ?? 'no coupon');", [("?.", "read safely"), ("??", "fallback")]))
    + [node("Run it and match every line of output with its code.", "data.ts", "no coupon")],
    ["find, some, every and reduce work on lists.", "Optional chaining avoids crashes on missing data."], ts=True)

NEW[10] = section("Generics and readonly", [("A generic is a type you fill in later.", "Generics"), ("Readonly stops a property being changed.", "readonly"), ("Frameworks use both for safe test data and responses.", "Safe framework types")],
    file("Create generics dot T S.", "basics/generics.ts", "Generics and readonly",
         ("The letter T stands for whatever type we pass in. One interface now fits every kind of response.", "interface ApiResponse<T> {\n  readonly status: number;\n  data: T;\n}\n\nfunction first<T>(items: T[]): T {\n  return items[0];\n}\n\nconst reply: ApiResponse<string[]> = { status: 200, data: ['Asha', 'Ravi'] };\nconsole.log(first(reply.data), reply.status);", [("<T>", "type filled in later"), ("readonly", "cannot change")]))
    + [node("Run it.", "generics.ts", "Asha 200"),
       type_("Try to change a readonly property.", "\nreply.status = 500;", None),
       tsc("The checker refuses, and says it is read only.", "read-only", [("TS2540", "read-only property")]),
       edit("Remove the change.", "reply.status = 500;", "// status stays as received")],
    ["Generics keep types when reusing code.", "readonly protects values."], ts=True)

NEW[11] = section("Access and inheritance", [("Public is open to all, private only inside the class, protected also in child classes.", "public, private, protected"), ("A child class reuses the parent.", "extends"), ("This is exactly the shape of page objects.", "Page object shape")],
    file("Create pages dot T S.", "basics/page-shapes.ts", "Page object shape",
         ("A base page keeps the address. Protected lets child pages use it.", "class BasePage {\n  protected readonly url: string;\n  constructor(url: string) {\n    this.url = url;\n  }\n  open(): string {\n    return `open ${this.url}`;\n  }\n}\n", [("protected", "children may use it")]),
         ("The login page extends it. Super calls the parent's constructor, and the counter is private.", "\nclass LoginPage extends BasePage {\n  private attempts = 0;\n  constructor() {\n    super('/login');\n  }\n  login(user: string): string {\n    this.attempts++;\n    return `${this.open()} as ${user}, attempt ${this.attempts}`;\n  }\n}\n\nconst page = new LoginPage();\nconsole.log(page.login('asha'));", [("extends", "inherit"), ("super()", "parent setup"), ("private", "only inside")]))
    + [node("Run it. The child used the parent's open method.", "page-shapes.ts", "attempt 1"),
       type_("Now reach for the private counter from outside.", "\nconsole.log(page.attempts);", None),
       tsc("Refused, because the property is private.", "private", [("private", "not visible outside")]),
       edit("Use only public methods.", "console.log(page.attempts);", "console.log(page.open());")],
    ["private and protected hide details.", "extends and super reuse a parent class."], ts=True)

NEW[13] = section("Errors and concurrency", [("Try and catch handle a failed promise.", "try / catch"), ("Promise all runs tasks together and fails fast. All settled waits for every one.", "Promise.all / allSettled"), ("Order matters when one step depends on another.", "Sequential or concurrent")],
    file("Create concurrency dot T S.", "basics/concurrency.ts", "Sequential and concurrent",
         ("A fake task that takes time, and can fail. First we run two of them one after another.", "const task = (name: string, ms: number, fail = false) =>\n  new Promise<string>((resolve, reject) => setTimeout(() => (fail ? reject(new Error(name + ' failed')) : resolve(name)), ms));\n\nasync function main() {\n  let start = Date.now();\n  await task('login', 500);\n  await task('search', 500);\n  console.log('one by one', Date.now() - start > 900);\n", [("await, await", "one after another")]),
         ("Promise all starts both together, so the total is about half.", "\n  start = Date.now();\n  await Promise.all([task('users', 500), task('orders', 500)]);\n  console.log('together', Date.now() - start < 900);\n", [("Promise.all", "run together")]),
         ("All settled reports every result, even the failures. And try catch handles an error that a function throws upward.", "\n  const results = await Promise.allSettled([task('a', 100), task('b', 100, true)]);\n  console.log(results.map((r) => r.status));\n\n  try {\n    await task('payment', 100, true);\n  } catch (error) {\n    console.log('caught:', (error as Error).message);\n  }\n}\n\nmain();", [("allSettled", "wait for all"), ("try / catch", "handle the error")]))
    + [node("Run it. Then remember the Playwright rule. Steps on one page, like fill then click, must be one after another. Only independent work should run together. And never forget await.", "concurrency.ts", "caught: payment failed")],
    ["Use Promise.all only for independent work.", "Errors travel up until something catches them."], ts=True)

# ------------------------------------------------------------ locators and waiting
NEW[16] = section("When a locator fails", [("A locator can match nothing.", "No match: timeout"), ("Or it can match more than one element.", "Many matches: strict mode"), ("The error message tells you which.", "Read the call log")],
    file("Create locator debug dot spec dot T S.", "tests/locator-debug.spec.ts", "Debug a locator",
         ("Two Delete buttons on purpose, and a locator that matches both.", IMPORT + "\n\ntest('delete the draft', async ({ page }) => {\n  await page.setContent('<ul><li>Draft <button>Delete</button></li><li>Final <button>Delete</button></li></ul>');\n  await page.getByRole('button', { name: 'Delete' }).click({ timeout: 3000 });\n});", [("two matches", "ambiguous")]))
    + [run("It fails with a strict mode violation, and lists both elements it found. Playwright refuses to guess.", cmd("locator-debug.spec.ts"), "strict mode violation", [("strict mode", "needs exactly one")]),
       edit("Narrow it. Take the row that says Draft, then its button.", "name: 'Delete'", "await page.getByRole('listitem').filter({ hasText: 'Draft' }).getByRole('button').click({ timeout: 3000 });"),
       run("Passed. One element, one click.", cmd("locator-debug.spec.ts"), "1 passed")],
    ["Strict mode needs exactly one match.", "Narrow by a row or a section, not by position."])

DYNAMIC = """<h3>Orders</h3>
<button id="load">Load users</button> <div id="spinner" hidden>Loading...</div>
<ul id="list"></ul>
<button id="pay" disabled>Pay</button>
<script>
  document.querySelector('ul').id = 'list_' + Math.floor(Math.random() * 100000);
  load.onclick = async () => {
    spinner.hidden = false;
    const users = await (await fetch('https://jsonplaceholder.typicode.com/users')).json();
    setTimeout(() => {
      spinner.hidden = true;
      document.querySelector('ul').innerHTML = users.slice(0, 3).map(u => `<li>${u.name}</li>`).join('');
      pay.disabled = false;
    }, 1500);
  };
</script>
"""
NEW[21] = section("Dynamic elements", [("Ids can change on every load.", "Dynamic ids"), ("Content can arrive after a server call.", "Late content"), ("Wait for a condition, never for a fixed time.", "No fixed waits")],
    [show("This page gives the list a random id, shows a spinner, calls a server, and only then fills the list and enables Pay.", "dynamic.html", "<h3>Orders", 12, None, "A dynamic page")]
    + file("Create dynamic dot spec dot T S.", "tests/dynamic.spec.ts", "Wait for conditions",
           ("Imports and setup.", HEAD + OPEN.format("dynamic.html"), None),
           ("We never use the random id. We wait for the server response, then for the spinner to hide, then for three items.", "\n\ntest('load users', async ({ page }) => {\n  await expect(page.getByRole('button', { name: 'Pay' })).toBeDisabled();\n  const reply = page.waitForResponse('**/users');\n  await page.getByRole('button', { name: 'Load users' }).click();\n  expect((await reply).status()).toBe(200);\n  await expect(page.getByText('Loading...')).toBeHidden();\n  await expect(page.getByRole('listitem')).toHaveCount(3);\n  await expect(page.getByRole('button', { name: 'Pay' })).toBeEnabled();\n});", [("waitForResponse", "wait for the server"), ("toBeHidden", "spinner gone")]),
           ("Elements can be replaced, which detaches the old one. A locator searches again every time, so it stays valid. Wait for U R L handles navigation.", "\n\ntest('replaced elements and navigation', async ({ page }) => {\n  const first = page.getByRole('listitem').first();\n  await page.getByRole('button', { name: 'Load users' }).click();\n  await first.waitFor();\n  await page.getByRole('button', { name: 'Load users' }).click();\n  await expect(first).toContainText('Leanne');\n  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n  await page.waitForURL('**/inventory.html');\n});", [("locator", "searches again"), ("waitForURL", "wait for the address")]))
    + [watch("Watch the spinner, the list, and the login.", "dynamic.spec.ts --workers=1", "2 passed"),
       note("Why not wait for five thousand milliseconds? If the page is faster, you waste time. If it is slower, the test still fails. Wait for the thing you need instead.", [("waitForTimeout", "discouraged")])],
    ["Never rely on random ids.", "waitForResponse, waitForURL and assertions replace sleeps."], files={"dynamic.html": DYNAMIC})

NEW[26] = section("Sorting and filtering", [("A sort must be verified, not assumed.", "Verify sorting"), ("A filter must remove what does not match.", "Verify filtering"), ("Read the whole column and compare.", "Compare lists")],
    file("Create sorting dot spec dot T S.", "tests/sorting.spec.ts", "Sort and filter",
         ("The shop sorts products by price. We read every price and compare with our own sorted copy.", IMPORT + "\n\ntest.beforeEach(async ({ page }) => {\n  await page.goto('https://www.saucedemo.com/');\n  await page.getByPlaceholder('Username').fill('standard_user');\n  await page.getByPlaceholder('Password').fill('secret_sauce');\n  await page.getByRole('button', { name: 'Login' }).click();\n});\n\ntest('sorted by price', async ({ page }) => {\n  await page.locator('.product_sort_container').selectOption('lohi');\n  const texts = await page.locator('.inventory_item_price').allTextContents();\n  const prices = texts.map((t) => Number(t.replace('$', '')));\n  expect(prices).toEqual([...prices].sort((a, b) => a - b));\n});", [("selectOption('lohi')", "low to high"), ("sort((a,b)=>a-b)", "numeric order")]),
         ("Filtering on our side: keep only cards that mention Sauce Labs, and count them.", "\n\ntest('filter cards by name', async ({ page }) => {\n  const cards = page.locator('.inventory_item');\n  await expect(cards.filter({ hasText: 'Sauce Labs Bike' })).toHaveCount(1);\n});", [("filter", "matching cards")]))
    + [watch("The products reorder, and both tests pass.", "sorting.spec.ts --workers=1", "2 passed")],
    ["Compare the column with a sorted copy.", "Sort numbers with a compare function."])

# ------------------------------------------------------------ API, network, auth, fixtures
NEW[34] = section("Real API workflow", [("Headers carry extra information, such as a token.", "Headers and tokens"), ("Query parameters filter results.", "Query parameters"), ("A good test creates its data and cleans it up.", "Set up and clean up")],
    file("Create booking dot spec dot T S. We use restful booker, a public practice API.", "tests/booking.spec.ts", "Headers, query and PATCH",
         ("Query parameters go in params, and headers in headers. Patch changes only the fields we send.", IMPORT + "\n\nconst API = 'https://restful-booker.herokuapp.com';\n\ntest('query, headers and patch', async ({ request }) => {\n  const posts = await request.get('https://jsonplaceholder.typicode.com/posts', {\n    params: { userId: 1 },\n    headers: { Accept: 'application/json' },\n  });\n  expect((await posts.json()).length).toBe(10);\n  const patched = await request.patch('https://jsonplaceholder.typicode.com/posts/1', { data: { title: 'Updated' } });\n  expect((await patched.json()).title).toBe('Updated');\n});", [("params", "?userId=1"), ("headers", "extra information"), ("patch()", "partial update")]),
         ("Now the full life cycle. Log in for a token, create a booking, read it, delete it with the token, and confirm it is gone.", "\n\ntest('create, read and delete a booking', async ({ request }) => {\n  const auth = await request.post(`${API}/auth`, { data: { username: 'admin', password: 'password123' } });\n  const { token } = await auth.json();\n  expect(token).toBeTruthy();\n\n  const created = await request.post(`${API}/booking`, {\n    data: { firstname: 'Asha', lastname: 'Rao', totalprice: 100, depositpaid: true, bookingdates: { checkin: '2027-05-01', checkout: '2027-05-03' } },\n  });\n  const { bookingid } = await created.json();\n  const read = await request.get(`${API}/booking/${bookingid}`, { headers: { Accept: 'application/json' } });\n  expect((await read.json()).firstname).toBe('Asha');\n\n  const removed = await request.delete(`${API}/booking/${bookingid}`, { headers: { Cookie: `token=${token}` } });\n  expect(removed.status()).toBe(201);\n  expect((await request.get(`${API}/booking/${bookingid}`)).status()).toBe(404);\n});", [("token", "proof of login"), ("cleanup", "delete what you created")]))
    + [run("Both pass. These demo credentials are published by the practice site. Real ones never go in code.", cmd("booking.spec.ts"), "2 passed")],
    ["Send tokens in headers.", "Delete the data your test created."])

APP = """import http from 'http';

export function startApp() {
  const items: string[] = [];
  const server = http.createServer((req, res) => {
    if (req.url === '/api/items' && req.method === 'POST') {
      let body = '';
      req.on('data', (part) => (body += part));
      req.on('end', () => { items.push(JSON.parse(body).name); res.writeHead(201).end(); });
    } else if (req.url === '/api/items' && req.method === 'DELETE') {
      items.length = 0;
      res.writeHead(204).end();
    } else {
      res.setHeader('Content-Type', 'text/html');
      res.end(`<h1>Items</h1><ul>${items.map((i) => `<li>${i}</li>`).join('')}</ul>`);
    }
  });
  return new Promise<{ url: string; stop: () => void }>((done) => server.listen(0, () => {
    const port = (server.address() as { port: number }).port;
    done({ url: `http://localhost:${port}`, stop: () => server.close() });
  }));
}
"""
NEW[35] = section("More network control", [("Continue lets a request pass, possibly changed.", "continue"), ("We can fetch the real answer and modify it.", "Modify responses"), ("A HAR file records real traffic and replays it.", "HAR recording")],
    file("Create network dot spec dot T S.", "tests/network.spec.ts", "Continue, modify and delay",
         ("A small page that shows the first user. Then three tests: continue with an extra header, modify the real answer, and delay it.", IMPORT + "\n\nconst PAGE = `<h1>Loading</h1><script>\n  fetch('https://jsonplaceholder.typicode.com/users')\n    .then((r) => r.json()).then((u) => document.querySelector('h1').textContent = u[0].name);\n</script>`;\n\ntest('continue with a header', async ({ page }) => {\n  await page.route('**/users', (route) => route.continue({ headers: { ...route.request().headers(), 'x-test': 'yes' } }));\n  await page.setContent(PAGE);\n  await expect(page.getByRole('heading')).toHaveText('Leanne Graham');\n});", [("route.continue", "let it pass")]),
         ("Route fetch gets the real response, which we change before the page sees it. The delay simulates a slow server.", "\n\ntest('modify the real response', async ({ page }) => {\n  await page.route('**/users', async (route) => {\n    const response = await route.fetch();\n    const users = await response.json();\n    users[0].name = 'Modified Name';\n    await route.fulfill({ response, json: users });\n  });\n  await page.setContent(PAGE);\n  await expect(page.getByRole('heading')).toHaveText('Modified Name');\n});\n\ntest('slow server shows loading', async ({ page }) => {\n  await page.route('**/users', async (route) => {\n    await new Promise((done) => setTimeout(done, 2000));\n    await route.fulfill({ json: [{ name: 'Late' }] });\n  });\n  await page.setContent(PAGE);\n  await expect(page.getByRole('heading')).toHaveText('Loading');\n  await expect(page.getByRole('heading')).toHaveText('Late');\n});", [("route.fetch", "real answer"), ("setTimeout", "simulated delay")]),
         ("HAR. With update on, real traffic is saved to a file. With update off, the file answers instead of the server.", "\n\ntest('replay from a HAR file', async ({ page }) => {\n  await page.routeFromHAR('hars/users.har', { url: '**/users', update: process.env.UPDATE_HAR === '1' });\n  await page.setContent(PAGE);\n  await expect(page.getByRole('heading')).toHaveText('Leanne Graham');\n});", [("routeFromHAR", "record and replay")]))
    + [run("First we record the HAR.", "$env:UPDATE_HAR='1'; " + cmd("network.spec.ts"), "4 passed"),
       run("Then replay it. The same result, without depending on the server.", "Remove-Item Env:UPDATE_HAR; " + cmd("network.spec.ts"), "4 passed")]
    + [show("Now API and UI together. This small application of our own has an API to add and delete items, and a page that lists them.", "app/server.ts", "export function startApp", 12, None, "API plus UI on a local app")]
    + file("Create api ui dot spec dot T S.", "tests/api-ui.spec.ts", "Set up by API, check in UI",
           ("Start the app, add data through the API, check it in the browser, and delete it through the API afterwards.", IMPORT + "\nimport { startApp } from '../app/server';\n\nlet app: Awaited<ReturnType<typeof startApp>>;\ntest.beforeAll(async () => { app = await startApp(); });\ntest.afterAll(() => app.stop());\ntest.afterEach(async ({ request }) => { await request.delete(`${app.url}/api/items`); });\n\ntest('item created by API appears in the UI', async ({ page, request }) => {\n  const created = await request.post(`${app.url}/api/items`, { data: { name: 'Backpack' } });\n  expect(created.status()).toBe(201);\n  await page.goto(app.url);\n  await expect(page.getByRole('listitem')).toHaveText('Backpack');\n});", [("API setup", "fast"), ("UI check", "what users see"), ("API cleanup", "leave nothing behind")]))
    + [run("Passed. API testing checks the server directly. Interception changes what the browser receives. They are different jobs.", cmd("api-ui.spec.ts"), "1 passed")],
    ["continue, fetch and fulfill give full control.", "Create and clean data by API, verify in the UI."], files={"app/server.ts": APP})

LOGIN_SETUP = "import { test as setup, expect } from '@playwright/test';\n\nfor (const role of ['standard_user', 'visual_user']) {\n  setup(`log in ${role}`, async ({ page }) => {\n    await page.goto('https://www.saucedemo.com/');\n    await page.getByPlaceholder('Username').fill(role);\n    await page.getByPlaceholder('Password').fill(process.env.SHOP_PASSWORD ?? 'secret_sauce');\n    await page.getByRole('button', { name: 'Login' }).click();\n    await expect(page).toHaveURL(/inventory/);\n    await page.context().storageState({ path: `playwright/.auth/${role}.json` });\n  });\n}"
NEW[36] = section("Setup project and roles", [("A setup project runs before the tests that depend on it.", "Setup project"), ("Each role gets its own saved session.", "Multiple roles"), ("Sessions expire, and tests must cope.", "Session expiry")],
    file("Create a second config for this demonstration.", "playwright.auth.config.ts", "Setup project",
         ("Two projects. The first runs the setup file. The second depends on it.", "import { defineConfig } from '@playwright/test';\n\nexport default defineConfig({\n  testDir: './auth',\n  projects: [\n    { name: 'setup', testMatch: /.*\\.setup\\.ts/ },\n    { name: 'shop', dependencies: ['setup'] },\n  ],\n});", [("dependencies", "run setup first")]))
    + file("The setup file logs in once for each role.", "auth/login.setup.ts", "Two roles",
           ("The password is read from an environment variable, with the public demo value as fallback.", LOGIN_SETUP, [("process.env", "no secret in code")]))
    + file("And the tests.", "auth/roles.spec.ts", "Use the sessions",
           ("Each block loads one saved session. The last test clears cookies, to imitate an expired session.", "import { test, expect } from '@playwright/test';\n\ntest.describe('standard user', () => {\n  test.use({ storageState: 'playwright/.auth/standard_user.json' });\n  test('is already signed in', async ({ page }) => {\n    await page.goto('https://www.saucedemo.com/inventory.html');\n    await expect(page.getByText('Products')).toBeVisible();\n  });\n});\n\ntest.describe('visual user', () => {\n  test.use({ storageState: 'playwright/.auth/visual_user.json' });\n  test('expired session goes back to login', async ({ page, context }) => {\n    await context.clearCookies();\n    await page.goto('https://www.saucedemo.com/inventory.html');\n    await expect(page.getByText('You can only access')).toBeVisible();\n  });\n});", [("storageState", "per role"), ("clearCookies", "expired session")]))
    + [run("Four pass: two setups, then two tests. Keep the auth folder in git ignore.", "npx playwright test -c playwright.auth.config.ts --reporter=list", "4 passed")],
    ["Setup projects log in before dependent tests.", "Keep one session file per role."])

NEW[37] = section("Fixture scopes and dependencies", [("A fixture can use another fixture.", "Dependencies"), ("Test scope runs for each test, worker scope once per worker.", "Test and worker scope"), ("Browser and context are built-in fixtures too.", "browser, context, page")],
    file("Create scopes dot spec dot T S.", "tests/scopes.spec.ts", "Scopes and dependencies",
         ("The account is created once per worker. The greeting depends on it, and is created for each test.", "import { test as base, expect } from '@playwright/test';\n\nconst test = base.extend<{ greeting: string }, { account: string }>({\n  account: [async ({}, use, workerInfo) => {\n    console.log('worker setup');\n    await use(`user_${workerInfo.workerIndex}`);\n    console.log('worker teardown');\n  }, { scope: 'worker' }],\n  greeting: async ({ account }, use) => {\n    console.log('test setup');\n    await use(`Hello ${account}`);\n    console.log('test teardown');\n  },\n});", [("scope: 'worker'", "once per worker"), ("({ account })", "depends on it")]),
         ("Two tests use them. The second also uses the built-in browser fixture to open its own context.", "\n\ntest('first', async ({ greeting }) => {\n  expect(greeting).toContain('user_');\n});\n\ntest('second, own context', async ({ greeting, browser }) => {\n  const context = await browser.newContext();\n  const page = await context.newPage();\n  await page.setContent(`<h1>${greeting}</h1>`);\n  await expect(page.getByRole('heading')).toContainText('Hello');\n  await context.close();\n});", [("browser", "built-in fixture")]))
    + [run("With one worker, read the order: worker setup once, test setup and teardown twice.", cmd("scopes.spec.ts", " --workers=1"), "2 passed")],
    ["Worker fixtures are shared by tests in a worker.", "Fixtures can build on each other."])

# ------------------------------------------------------------ framework and CI
USERS = '[\n  { "user": "standard_user", "shows": "Products" },\n  { "user": "locked_out_user", "shows": "locked out" }\n]\n'
NEW[41] = section("Managing test data", [("Keep data in files, and describe its shape with a type.", "Typed JSON data"), ("Generate unique values to avoid clashes.", "Unique data"), ("Never share changeable data between tests.", "No shared state")],
    [show("Our data lives in a JSON file, away from the test logic.", "data/logins.json", "standard_user", 2, None, "JSON test data")]
    + file("Create json data dot spec dot T S.", "tests/json-data.spec.ts", "Typed data",
           ("Read the file, give it a type, and create one test per row.", IMPORT + "\nimport { readFileSync } from 'fs';\n\ninterface Login { user: string; shows: string }\nconst logins: Login[] = JSON.parse(readFileSync('data/logins.json', 'utf-8'));\n\nfor (const data of logins) {\n  test(`login as ${data.user}`, async ({ page }) => {\n    await page.goto('https://www.saucedemo.com/');\n    await page.getByPlaceholder('Username').fill(data.user);\n    await page.getByPlaceholder('Password').fill(process.env.SHOP_PASSWORD ?? 'secret_sauce');\n    await page.getByRole('button', { name: 'Login' }).click();\n    await expect(page.getByText(data.shows)).toBeVisible();\n  });\n}", [("interface", "shape of a row"), ("readFileSync", "load the file")]),
           ("And unique data, built from the time and the worker number, so parallel tests never collide.", "\n\ntest('unique email', async ({}, testInfo) => {\n  const email = `buyer_${testInfo.workerIndex}_${Date.now()}@example.com`;\n  console.log(email);\n  expect(email).toContain('@example.com');\n});", [("workerIndex", "differs per worker")]))
    + [run("Three pass. Add a row to the file, and you get a new test without touching code.", cmd("json-data.spec.ts"), "3 passed")],
    ["Data in files, logic in tests.", "Unique data keeps parallel tests independent."], files={"data/logins.json": USERS})

NEW[42] = section("Logging and error handling", [("A short log line says what the test is doing.", "Logging"), ("Catch an error to add information, then let the test fail.", "Add context, rethrow"), ("Attach evidence to the report.", "Attach evidence")],
    file("Create logging dot spec dot T S.", "tests/logging.spec.ts", "Logging and errors",
         ("A small helper logs each step. On error it attaches a screenshot and throws the error again, so the test still fails.", IMPORT + "\nimport type { Page, TestInfo } from '@playwright/test';\n\nasync function logged(page: Page, info: TestInfo, name: string, action: () => Promise<unknown>) {\n  console.log('STEP', name);\n  try {\n    await action();\n  } catch (error) {\n    await info.attach(name, { body: await page.screenshot(), contentType: 'image/png' });\n    throw error;\n  }\n}\n\ntest('logged login page', async ({ page }, info) => {\n  await logged(page, info, 'open shop', () => page.goto('https://www.saucedemo.com/'));\n  await logged(page, info, 'check button', () => expect(page.getByRole('button', { name: 'Login' })).toBeVisible());\n});", [("try / catch", "add evidence"), ("throw error", "still fail"), ("attach", "into the report")]))
    + [run("The log shows each step.", cmd("logging.spec.ts"), "STEP check button")],
    ["Log steps briefly.", "Never swallow an error in a test."])

MESSY = "import {test,expect} from '@playwright/test';\ntest('messy',async({page})=>{await page.setContent('<h1>Hi</h1>');\n      await expect(page.getByRole('heading')).toHaveText(\"Hi\")});\n"
NEW[44] = section("Formatting and structure", [("A formatter fixes layout automatically.", "Prettier"), ("Folders by purpose: tests, pages, fixtures, data.", "Folder structure"), ("Strict TypeScript catches more mistakes.", "strict mode")],
    [show("Here is a badly formatted test. It works, but nobody wants to review it.", "tests/messy.spec.ts", "import", 3, None, "Messy code")]
    + [run("Install Prettier.", "npm install -D prettier@3", "added", [("prettier", "code formatter")], "Prettier"),
       run("Check reports which files are not formatted.", "npx prettier --check tests/messy.spec.ts", "messy.spec.ts", [("--check", "report only")]),
       run("Write fixes them.", "npx prettier --write --single-quote tests/messy.spec.ts; Get-Content tests/messy.spec.ts", "async ({ page })", [("--write", "fix the file")]),
       run("It is now readable, and still passes.", cmd("messy.spec.ts"), "1 passed"),
       note("For structure, keep tests in a tests folder, page objects in pages, fixtures in fixtures, and data in data. For TypeScript, keep strict set to true, and run tsc in your pipeline, because Playwright itself does not type check.", [("strict: true", "in tsconfig"), ("tsc --noEmit", "check in CI")])],
    ["Format automatically.", "Organise folders by purpose."], files={"tests/messy.spec.ts": MESSY})

NEW[45] = section("A stronger pipeline", [("A matrix runs several shards at once.", "Matrix and shards"), ("Secrets come from the repository settings.", "Repository secrets"), ("Traces uploaded on failure explain what happened.", "Upload traces")],
    file("Create a second workflow with shards and a secret.", ".github/workflows/sharded.yml", "Sharded workflow",
         ("Two copies of the job run, each with half the tests. The password comes from a repository secret, and results are uploaded even on failure.", "name: Sharded tests\non: workflow_dispatch\njobs:\n  test:\n    runs-on: ubuntu-latest\n    strategy:\n      fail-fast: false\n      matrix:\n        shard: [1, 2]\n    env:\n      SHOP_PASSWORD: ${{ secrets.SHOP_PASSWORD }}\n    steps:\n      - uses: actions/checkout@v4\n      - uses: actions/setup-node@v4\n        with:\n          node-version: lts/*\n      - run: npm ci\n      - run: npx playwright install --with-deps\n      - run: npx playwright test --shard=${{ matrix.shard }}/2 --trace retain-on-failure\n      - uses: actions/upload-artifact@v4\n        if: ${{ !cancelled() }}\n        with:\n          name: results-${{ matrix.shard }}\n          path: test-results/", [("matrix", "copies of the job"), ("secrets.", "stored in GitHub"), ("retain-on-failure", "keep failed traces")]))
    + [note("To debug a failed run, open the run on GitHub, read the log of the red step, download the results, and open the trace with show trace. Fix, push, and the workflow runs again. Docker: Microsoft publishes a Playwright image with the browsers inside, and a job can run in it with the container setting, so every machine behaves the same.", [("show-trace", "replay the failure"), ("container:", "run in Docker")])],
    ["Shards shorten the pipeline.", "Secrets never go in the YAML file."])

# ------------------------------------------------------------ where testers use each lesson
USE = {5: "Testers use it daily to run and debug one test while writing it.", 6: "Every QA team keeps its automation in Git.", 7: "Every test stores addresses, user names and expected values.", 8: "Frameworks are built from small reusable functions.", 9: "Test data is lists and objects.", 10: "Shared data shapes prevent mistakes in a team.", 11: "Page objects are classes.", 12: "A framework is many files that import each other.", 13: "Every browser action is asynchronous.",
       14: "Testing two users, like buyer and seller, needs separate contexts.", 15: "Every test starts by opening a page.", 16: "Finding elements is the first step of automating any screen.", 17: "These locators are in almost every real test.", 18: "Older applications often leave only CSS or XPath.", 19: "Tables and product lists need narrowing.", 20: "Every user journey is actions.", 21: "Most flaky tests come from bad waiting.", 22: "Assertions decide whether the product passed.",
       23: "Sign up and checkout are forms.", 24: "Settings and filters use these controls.", 25: "Travel and booking applications rely on dates.", 26: "Admin screens are full of tables.", 27: "Payments and logins often open frames or new tabs.", 28: "Invoices and resumes are downloaded and uploaded.", 29: "Boards and menus need mouse and keyboard.", 30: "Large suites stay readable through groups and hooks.", 31: "Every project tunes its config for the pipeline.", 32: "Debugging is daily work.", 33: "Traces explain failures that happened on a server.", 34: "Back end behaviour is often tested before the screen exists.", 35: "Error screens are tested by faking server answers.", 36: "Suites with many tests log in once.", 37: "Fixtures are how frameworks share setup.", 38: "Customers use many browsers and devices.", 39: "Public websites must be accessible and look right.",
       40: "Most company frameworks use page objects.", 41: "Regression suites run the same flow with much data.", 42: "Teams run the same tests on several environments.", 43: "Managers read reports, not terminals.", 44: "Code review and linting keep suites healthy.", 45: "Tests give value when they run on every change.", 46: "This is what you would build in your first month on a project."}

# roadmap video -> the keys of recorded lessons merged into it (first one gives title and thumbnail)
PARTS = {n: [n] for n in range(5, 47)}
for n, extra in {19: [101], 22: [112], 24: [102, 103, 104], 26: [105], 27: [106], 30: [107], 31: [108], 32: [110], 38: [111], 43: [109]}.items():
    PARTS[n] += extra


def lesson(key):
    return FINAL_COURSE[ORDER.index(key) + 5]


def build(n):
    base = lesson(PARTS[n][0])
    spec = dict(base, steps=[], files={}, setup=list(base.get("setup", [])))
    recap = list(base["outro"][0][2][1:-1])
    for position, key in enumerate(PARTS[n]):
        other = lesson(key)
        if position:
            title = other["intro"][0][1].replace("\n", " ")
            spec["steps"].append(dict(do="slides", say="", deck=[("title", other["intro"][0][1], [(f"Next part of this lesson. {title}.", None)])] + other["intro"][1:]))
            recap += other["outro"][0][2][1:-1]
            spec["setup"] += [c for c in other.get("setup", []) if c not in spec["setup"]]
        spec["files"].update(other.get("files", {}))
        spec["steps"] += other["steps"]
    if n in NEW:
        part = NEW[n]
        spec["steps"].append(dict(do="slides", say="", deck=[("bullets", part["heading"], part["points"])]))
        enriched = enrich(dict(files=dict(part["files"]), steps=[dict(s) for s in part["steps"]]))
        spec["steps"] += enriched
        spec["files"].update(part["files"])
        spec.update(part["more"])
        recap += [(r, r) for r in part["recap"]]
    intro = [list(slide) for slide in spec["intro"]]
    intro[1][2] = list(intro[1][2]) + [("Where will you use this? " + USE[n], "Used in real work")]
    spec["intro"] = [tuple(slide) for slide in intro]
    first, last = base["outro"][0][2][0], base["outro"][0][2][-1]
    spec["outro"] = [("bullets", "What you learned", [first] + recap[:7] + [last])] + base["outro"][1:]
    spec["title"] = re.sub(r"\(Course #\d+\)", f"(Course #{n})", base["title"])
    spec["thumb"] = tuple(f"Lesson {n}" if t.startswith("Lesson ") else t for t in base["thumb"])
    extra_about = " ".join(lesson(k)["about"] for k in PARTS[n][1:])
    spec["about"] = f"{base['about']} {extra_about}"[:1500]
    if n == 46:  # this project is built by hand: no agent files, no mention of agents
        spec["files"] = {k: v for k, v in spec["files"].items() if k not in ("prompts.md", ".vscode/mcp.json")}
        spec["steps"] = [dict(s, say="We'll organise the project properly from the start. A page object first.") if s["say"].startswith("Whatever the agent") else s for s in spec["steps"]]
    return spec


COURSE = {n: build(n) for n in range(5, 47)}

for n, part in SECTIONS.items():  # these two videos are taught again from the start, in more depth
    old = COURSE[n]
    steps = enrich(dict(files={}, steps=[dict(s) for s in part["steps"]]))
    recap = [(r, r) for r in part["recap"]]
    outro = [("bullets", "What you learned", [old["outro"][0][2][0]] + recap + [("Your practice task. " + part["practice"], "Practice: " + part["practice"])])] + old["outro"][1:]
    steps += [s for s in old["steps"] if s["do"] == "slides" and any(slide[1] in ("Common mistakes", "Interview question") for slide in s["deck"])][-1:]
    COURSE[n] = dict(old, intro=part["intro"], outro=outro, steps=steps, files={}, setup=[], clean=True)
    COURSE[n].pop("use", None)
