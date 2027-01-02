"""Lessons 4-11: one description drives both the cloud recording and the edit.

Step actions: note (talk over the current screen), new (create a file), type (append code), edit (replace a line),
show (highlight lines), run (terminal command, then verify its output), plus a few UI Mode / report actions for lesson 4.
"""

LESSONS = {}


def note(say, card=None, chapter=None, **more):
    return dict(do="note", say=say, card=card, chapter=chapter, **more)


def new(say, path, card=None, chapter=None):
    return dict(do="new", say=say, path=path, card=card, chapter=chapter)


def type_(say, code, card=None, chapter=None):
    return dict(do="type", say=say, code=code, card=card, chapter=chapter)


def edit(say, needle, text, card=None):
    return dict(do="edit", say=say, needle=needle, text=text, card=card)


def show(say, path, needle, lines=1, card=None, chapter=None):
    return dict(do="show", say=say, path=path, needle=needle, lines=lines, card=card, chapter=chapter)


def run(say, command, expect="", card=None, chapter=None):
    return dict(do="run", say=say, command=command, expect=expect, card=card, chapter=chapter)


def act(do, say, card=None, chapter=None):
    return dict(do=do, say=say, card=card, chapter=chapter)


def intro(title, hook, heading, points):
    return [("title", title, [(hook, None)]), ("bullets", heading, points)]


def outro(points, question=None):
    deck = [("bullets", "Quick recap", points)]
    if question:
        deck.append(("question", "Your turn", question))
    return deck


# ------------------------------------------------------------------ 4
LESSONS[4] = dict(
    title="Run Playwright Tests Any Way You Like: One File, One Name, One Line, UI Mode (Course #4)",
    thumb=("PLAYWRIGHT", "RUN TESTS", "Like a Pro", "name, line, UI mode, report"),
    thumb_code=["npx playwright test", "  --headed", "  -g \"has title\"", "  --ui", "", "3 passed"],
    about="How to run exactly the Playwright tests you want: all, headed, one browser, one file, by test name, by line number, npm test, UI Mode and the HTML report.",
    tags="run playwright tests, playwright headed mode, playwright ui mode, playwright grep, playwright run single test, npx playwright test, playwright show report",
    intro=intro("Running tests,\nthe smart way",
                "Hi again! Imagine you have five hundred tests, and you only changed one of them. Do you really want to run all five hundred? Of course not. Today you'll learn to run exactly what you want, and you'll see, in the code, why each command picks the tests it picks.",
                "Four words to know first", [
                    ("Before we start, four words. A test is one check, written with the test function.", "Test: one check, written with test(...)"),
                    ("A test file holds one or more tests. Ours end with dot spec dot T S.", "Test file: a .spec.ts file with tests"),
                    ("A project, in the config file, is one browser setup. We have three. Chromium, Firefox and WebKit.", "Project: one browser setup"),
                    ("And headless means the browser works without showing a window. That's the default.", "Headless: no window. Headed: you see it"),
                ])
    + [("code", "A test has a name and an address", [
        ("Look at this file. Each test has a name, written in quotes. This one is called has title.", ([3], ("test name", "the text in quotes: you can search by it"))),
        ("The second one is called get started link.", ([10], ("test name", "each test has its own name"))),
        ("And each test also starts on a line number. The first starts on line three, the second on line ten. Keep these two ideas in mind. We'll use both.", ([3, 10], ("file:line", "example.spec.ts:3 and example.spec.ts:10"))),
    ], """import { test, expect } from '@playwright/test';

test('has title', async ({ page }) => {
  await page.goto('https://playwright.dev/');

  await expect(page).toHaveTitle(/Playwright/);
});


test('get started link', async ({ page }) => {
  await page.goto('https://playwright.dev/');
  await page.getByRole('link', { name: 'Get started' }).click();
});""")],
    steps=[
        show("First, let's see what we actually have. Inside the tests folder there are two files. This is example dot spec dot T S, and here's its first test, called has title.", "tests/example.spec.ts", "test('has title'", 1,
             [("test('has title'", "test 1, starts on line 3")], "Which tests do we have?"),
        show("Here's the second test in the same file, called get started link. It starts on line ten.", "tests/example.spec.ts", "test('get started link'", 1,
             [("test('get started link'", "test 2, starts on line 10")]),
        show("And the other file, first dot spec dot T S, has the test we wrote ourselves. Get started link opens the installation page. So, two files, three tests.", "tests/first.spec.ts", "test('get started link", 1,
             [("3 tests", "2 in example.spec.ts, 1 in first.spec.ts")]),
        run("Let's run everything. N P X playwright test. I've added reporter equals list, so the terminal prints the name of every test it runs.",
            "npx playwright test --reporter=list", "9 passed", [("npx", "run a tool from this project"), ("--reporter=list", "print each test name")], "Run all tests"),
        note("Read the output. Each line shows the browser in square brackets, then the file and line number, then the test name. Three tests, times three browsers, gives nine passed.",
             [("[chromium]", "the project (browser)"), ("file:3:1", "file, line, column")]),
        run("Want to watch it happen? Add headed, and choose one browser with project equals chromium. The browser window opens, does the steps, and closes. Three passed, because we have three tests and only one browser now.",
            "npx playwright test --headed --project=chromium --reporter=list", "3 passed", [("--headed", "show the browser window"), ("--project=chromium", "one browser only")], "Watch the browser"),
        run("Now, only one file. Just write the file name after the word test. Look at the output. Only the test from first dot spec dot T S ran.",
            "npx playwright test first.spec.ts --project=chromium --reporter=list", "1 passed", [("first.spec.ts", "run only this file")], "Run one file"),
        show("Next, run by test name. Suppose I only want the title check. Look at the code. The name of that test is has title.", "tests/example.spec.ts", "test('has title'", 1,
             [("'has title'", "this is the name we search for")], "Run by test name"),
        run("So we type dash G, and then that name in quotes. G stands for grep, which simply means search. See the output? Only has title ran. One passed.",
            'npx playwright test -g "has title" --project=chromium --reporter=list', "1 passed", [('-g "has title"', "run tests whose name contains this")]),
        show("Now look carefully at these two names. This one is get started link.", "tests/example.spec.ts", "test('get started link'", 1,
             [("'get started link'", "name in example.spec.ts")]),
        show("And this one is get started link opens the installation page. It also contains the words get started link.", "tests/first.spec.ts", "test('get started link", 1,
             [("'get started link opens ...'", "longer name, same words inside")]),
        run("So what happens if we search for get started link? Both of them run, one from each file. Two passed. The search is not for the exact name. It matches any name that contains those words.",
            'npx playwright test -g "get started link" --project=chromium --reporter=list', "2 passed", [('-g "get started link"', "matches 2 tests")]),
        show("You can also pick a test by its line number. Here in example dot spec, the second test begins on line ten. Look at the number on the left.", "tests/example.spec.ts", "test('get started link'", 1,
             [("line 10", "where this test starts")], "Run by line number"),
        run("So we write the file name, a colon, and ten. This time let's use Firefox. Only the test on line ten ran. That's really handy while you're fixing one test.",
            "npx playwright test example.spec.ts:10 --project=firefox --reporter=list", "1 passed", [("example.spec.ts:10", "the test that starts on line 10"), ("--project=firefox", "in Firefox")]),
        act("ui_open", "Now my favourite, UI Mode. N P X playwright test, dash dash U I. It opens a window. On the left are the same two files and three tests we just read.",
            [("--ui", "open UI Mode")], "UI Mode"),
        act("ui_run", "I click the run all button at the top. Watch the green ticks appear. Three out of three. Up at the top it says projects, chromium, so these ran in one browser."),
        act("ui_one", "Now the play button next to just one test, get started link. In the middle you can see every step. Navigate, click, and expect. At the bottom is the exact line of code. This is how you find where a test goes wrong."),
        act("ui_close", "Close the window, and stop UI Mode in the terminal with Control C."),
        run("Typing long commands gets tiring, so let's save a shortcut. N P M package set, scripts dot test, equals playwright test.",
            "npm pkg set scripts.test='playwright test'", "", [("npm pkg set", "edit package.json from the terminal"), ("scripts.test", "a shortcut called test")], "Shortcut: npm test"),
        show("Open package dot json. Under scripts there's now a line called test. Whenever we type N P M test, N P M runs the command written here.", "package.json", '"test": "playwright test"', 1,
             [('"test": "playwright test"', "npm test runs this")]),
        run("Let's try it. Just N P M test. All nine tests run again. Your teammates don't even need to know the full command.",
            "npm test", "9 passed", [("npm test", "runs the script called test")]),
        act("report_open", "Finally, the report. N P X playwright show report opens the result of the last run as a web page.",
            [("show-report", "open the last HTML report")], "HTML report"),
        note("Here are all nine results, grouped by file. Each one has a browser label and the time it took. At the top you can filter passed, failed and flaky.", zoom="full"),
        act("report_close", "Press Control C to stop the report. And that's it. You can now run exactly the tests you want."),
    ],
    outro=outro([
        ("Here's your cheat sheet. Take a screenshot of this one.", None),
        ("One file. Write the file name.", "One file:  npx playwright test first.spec.ts"),
        ("By name. Dash G.", "By name:  -g \"has title\""),
        ("By line. File, colon, number.", "By line:  example.spec.ts:10"),
        ("Watch it. Headed, or U I mode.", "Watch:  --headed   or   --ui"),
        ("And for the results, show report.", "Results:  npx playwright show-report"),
    ], [
        ("Now tell me, which one will you use the most? Write it in the comments, I'm curious.", "Headed or UI Mode?\nTell us in the comments!"),
        ("And if these lessons are helping you, subscribe to R K Tech Learning. Next, we start TypeScript, from the very beginning. Bye for now!", "Subscribe for the next lesson:\nTypeScript basics"),
    ]),
)

# ------------------------------------------------------------------ 5
LESSONS[5] = dict(
    title="TypeScript Variables and Types for Playwright Testers (Course #5)",
    thumb=("TYPESCRIPT", "VARIABLES", "and Types", "for Playwright testers"),
    thumb_code=["const name: string", "  = 'Playwright';", "let count: number = 5;", "const ok: boolean", "  = true;"],
    about="TypeScript variables from zero: const and let, string, number and boolean, type errors, type inference and template strings.",
    tags="typescript variables, typescript types, const vs let, typescript for beginners, typescript for testers, type inference, template literals",
    intro=intro("Variables\nand types",
                "Hey, welcome back! So far we've run tests. Now let's make sure you can write them with confidence, and that starts with TypeScript. Don't worry if you've never coded. We'll go slowly.",
                "Two ideas for today", [
                    ("A variable is a box with a name on it. You put a value in, and use the name later.", "Variable: a named box that holds a value"),
                    ("A type says what kind of value is allowed in that box. Text, a number, or true and false.", "Type: what kind of value the box allows"),
                    ("Why care? Because TypeScript warns you before you run, when you put the wrong thing in the box.", "Mistakes are caught before you run"),
                ]),
    steps=[
        run("Before any code, we set up three things, just once. First, install TypeScript into our project. N P M install, dash capital D, typescript. Dash D means it's a tool we use while developing.",
            "npm install -D typescript@5", "added", [("npm install -D", "add a development tool"), ("typescript@5", "TypeScript, version 5")], "One time setup"),
        run("Second, tell the project we use the modern import and export style. N P M package set, type equals module.",
            "npm pkg set type=module", "", [("type=module", "use import / export")]),
        new("Third, a settings file for TypeScript. Click New File in the Explorer, and name it ts config dot json.", "tsconfig.json", [("tsconfig.json", "settings for TypeScript")]),
        type_("Type this once. Strict turns on the careful checks. Pretty false keeps each error message on one line. Target and module say, use modern JavaScript the way Node understands it. No emit means, only check. The next line lets us write dot T S inside imports. Types node teaches it about Node. And include says, check every file in the basics folder.",
              "{\n  \"compilerOptions\": {\n    \"strict\": true,\n    \"pretty\": false,\n    \"target\": \"esnext\",\n    \"module\": \"nodenext\",\n    \"noEmit\": true,\n    \"allowImportingTsExtensions\": true,\n    \"types\": [\"node\"]\n  },\n  \"include\": [\"basics/**/*.ts\"]\n}",
              [("strict", "all the careful checks"), ("include", "which files to check")]),
        run("Last, make a folder for our practice code. M K dir basics. That's the setup done, and we'll reuse it in the next lessons.",
            "mkdir basics", "basics", [("mkdir basics", "make a folder")]),
        new("Now click the basics folder, then New File, and name it variables dot T S.", "basics/variables.ts", [(".ts", "a TypeScript file")], "Create your first variable"),
        type_("Const means constant. This box gets a value once and keeps it. Then the name, courseName. The colon and string say, only text is allowed. Then equals, and the value in quotes.",
              "const courseName: string = 'Playwright';", [("const", "value cannot be replaced"), (": string", "only text"), ("=", "put the value in")]),
        type_("Let is for a value that will change. Lesson number is five today, and it will go up. Its type is number.",
              "\nlet lessonNumber: number = 5;", [("let", "value can change"), (": number", "whole or decimal numbers")]),
        type_("A boolean has only two values, true or false. In tests, think of questions like, is the button visible?",
              "\nconst isFun: boolean = true;", [(": boolean", "true or false")]),
        type_("Console dot log prints whatever we give it. We give it all three, separated by commas.",
              "\n\nconsole.log(courseName, lessonNumber, isFun);", [("console.log(...)", "print values in the terminal")]),
        run("Let's run it. Node, then the file path. There they are. Playwright, five, true.", "node basics/variables.ts", "Playwright 5 true",
            [("node file.ts", "run a TypeScript file")], "Run a TypeScript file"),
        type_("Now change a let variable. Lesson number equals lesson number plus one. Read it from the right. Take the old value, add one, and put it back in the box.",
              "\nlessonNumber = lessonNumber + 1;\nconsole.log('Next lesson:', lessonNumber);", [("x = x + 1", "old value plus one")], "let can change"),
        run("Run again. Next lesson, six.", "node basics/variables.ts", "Next lesson: 6"),
        type_("But what if I try to change a const? Course name equals Selenium.", "\ncourseName = 'Selenium';", [("courseName", "declared with const")], "const cannot change"),
        run("Let's ask the TypeScript checker. N P X T S C, no emit. T S C is the TypeScript compiler, and no emit means, just check, don't create files. There it is. Cannot assign to course name because it is a constant.",
            "npx tsc --noEmit", "because it is a constant", [("tsc", "TypeScript compiler"), ("--noEmit", "only check for mistakes")]),
        edit("So we remove that line. I'll turn it into a comment. Anything after two slashes is a note for humans.", "courseName = 'Selenium';", "// courseName cannot be changed", [("//", "comment: ignored by the computer")]),
        type_("Here's the other common mistake. Lesson number is a number, and now I give it the text seven.", "\nlessonNumber = 'seven';", [("'seven'", "text, not a number")], "Type errors"),
        run("Check it. Type string is not assignable to type number. Assignable just means, allowed to be put in.", "npx tsc --noEmit", "not assignable", [("not assignable", "that value doesn't fit this box")]),
        run("Here's something that surprises beginners. Run the file anyway, with Node. It runs! Node only removes the types and runs the code. It does not check them. The checking is done by T S C, and by the red lines in V S Code.",
            "node basics/variables.ts", "Next lesson: 6", [("node", "runs, does not check types"), ("tsc", "checks types")]),
        edit("Let's fix it with a real number.", "lessonNumber = 'seven';", "lessonNumber = 7;"),
        run("Check again. No message at all. With T S C, silence means everything is fine.", "npx tsc --noEmit", "", [("no output", "no type errors")]),
        type_("One more thing. You don't always have to write the type. Here I just give a value, and TypeScript works out that it's a string. That's called type inference.",
              "\n\nlet testerName = 'Asha';", [("type inference", "TypeScript guesses from the value")], "Type inference"),
        type_("Last, a template string. It uses backticks, the key under Escape. Inside it, dollar and curly braces drop a variable into the sentence.",
              "\nconsole.log(`Hello ${testerName}, welcome to ${courseName}`);", [("`...`", "template string"), ("${name}", "insert a value")], "Template strings"),
        run("Run it. Hello Asha, welcome to Playwright. You'll use this all the time, for example to build a web address.", "node basics/variables.ts", "Hello Asha, welcome to Playwright"),
    ],
    outro=outro([
        ("Nice work. Let's quickly go over it.", None),
        ("Const for values that stay. Let for values that change.", "const stays, let changes"),
        ("The three basic types are string, number and boolean.", "string, number, boolean"),
        ("T S C checks your types. Node runs the code.", "tsc checks, node runs"),
        ("Practice time. Make variables for your own name, your age, and whether you like testing, and print them in one sentence. See you in the next lesson, on functions.", "Practice: name, age, likesTesting"),
    ]),
)

# ------------------------------------------------------------------ 6
LESSONS[6] = dict(
    title="TypeScript Functions and Arrow Functions Explained Simply (Course #6)",
    thumb=("TYPESCRIPT", "FUNCTIONS", "and Arrows", "explained simply"),
    thumb_code=["function add(", "  a: number,", "  b: number): number {", "  return a + b;", "}"],
    about="TypeScript functions from zero: parameters, return values, return types, arrow functions, default values and void, and why Playwright tests use them.",
    tags="typescript functions, arrow functions, typescript parameters, return type, default parameters, typescript for testers",
    intro=intro("Functions", "Hi! Think about a coffee machine. You put something in, press a button, and something comes out. A function is exactly that, but for code. And every Playwright test you write uses one.",
                "Three words", [
                    ("A parameter is what the function asks for.", "Parameter: what goes in"),
                    ("A return value is what it gives back.", "Return value: what comes out"),
                    ("And calling a function means, actually running it. Writing it alone does nothing.", "Calling: running the function"),
                ]),
    steps=[
        new("Click the basics folder, New File, and call it functions dot T S.", "basics/functions.ts", chapter="Your first function"),
        type_("The keyword function starts it. Greet is its name. In the brackets it asks for a name, which must be a string. After the brackets, colon string says, this function gives back a string.",
              "function greet(name: string): string {", [("function", "start a function"), ("name: string", "the parameter"), ("): string", "return type")]),
        type_("Inside the curly braces is the work. Return means, give this back. We build the greeting with a template string.",
              "\n  return `Hello ${name}`;\n}", [("return", "give a value back")]),
        type_("Now we call it. Greet, with Asha in the brackets, and print what comes back.", "\n\nconsole.log(greet('Asha'));", [("greet('Asha')", "call the function")]),
        run("Run it. Hello Asha.", "node basics/functions.ts", "Hello Asha"),
        type_("A function can ask for more than one thing. Add takes two numbers, a and b, and returns their sum.",
              "\n\nfunction add(a: number, b: number): number {\n  return a + b;\n}\n\nconsole.log(add(2, 3));", [("a, b", "two parameters")], "Two parameters"),
        run("Run it. Hello Asha, and then five.", "node basics/functions.ts", "5"),
        type_("Now the arrow function. It's a shorter way to write the same idea. The name is a const. Then the parameter, then the arrow, made of equals and greater than, then the result. With one line, you don't even write return.",
              "\n\nconst double = (n: number): number => n * 2;\nconsole.log(double(21));", [("=>", "arrow: takes input, gives result"), ("n * 2", "returned automatically")], "Arrow functions"),
        run("Run it. Forty two.", "node basics/functions.ts", "42"),
        note("You've already seen an arrow function. In every test, async, page in curly braces, and then the arrow. That is a function you hand to Playwright, and Playwright calls it for you.",
             [("async ({ page }) => { }", "the function inside every test")]),
        type_("Parameters can have a default value. Open page asks for a web address. Browser equals chromium means, if nobody tells me the browser, use chromium.",
              "\n\nfunction openPage(url: string, browser = 'chromium') {\n  console.log(`Opening ${url} in ${browser}`);\n}", [("browser = 'chromium'", "default value")], "Default values"),
        type_("Call it twice. Once without a browser, once with Firefox. This function prints but returns nothing. TypeScript calls that void.",
              "\n\nopenPage('playwright.dev');\nopenPage('playwright.dev', 'firefox');", [("void", "returns nothing")]),
        run("Now compare the two lines of output. The first says chromium, and the second says firefox.", "node basics/functions.ts", "in firefox"),
        type_("And now a mistake on purpose. Greet wants text, and I give it the number forty two.", "\n\ngreet(42);", [("greet(42)", "number instead of text")], "What if the input is wrong?"),
        run("Check with T S C. Argument of type number is not assignable to parameter of type string. An argument is the actual value you pass in. The parameter is the slot it goes into.",
            "npx tsc --noEmit", "not assignable", [("argument", "the value you pass"), ("parameter", "the slot that receives it")]),
        edit("We'll turn that line into a comment.", "greet(42);", "// greet(42) is an error: it needs text"),
    ],
    outro=outro([
        ("Well done. Quick recap.", None),
        ("A function takes parameters and can return a value.", "Parameters in, return value out"),
        ("Arrow functions are the short form.", "Arrow: (n) => n * 2"),
        ("Default values fill in what you leave out.", "Default: browser = 'chromium'"),
        ("Practice. Write a function called is passed that takes a score and returns true when it's fifty or more. Next time, lists and objects. See you!", "Practice: isPassed(score)"),
    ]),
)

# ------------------------------------------------------------------ 7
LESSONS[7] = dict(
    title="TypeScript Arrays, Objects and Loops for Test Data (Course #7)",
    thumb=("TYPESCRIPT", "ARRAYS", "Objects + Loops", "your test data"),
    thumb_code=["const browsers = [", "  'chromium',", "  'firefox',", "];", "for (const b of", "  browsers) { }"],
    about="Arrays, objects, for...of loops, filter and map in TypeScript, explained with test data examples.",
    tags="typescript arrays, typescript objects, for of loop, filter and map, test data, typescript for testers",
    intro=intro("Arrays, objects\nand loops", "Welcome back! Testing is full of lists. A list of browsers, a list of users, a list of products. Today you'll learn how to store them and go through them.",
                "Three words", [
                    ("An array is an ordered list of values.", "Array: an ordered list"),
                    ("An object groups related facts about one thing, each with a name.", "Object: named facts about one thing"),
                    ("A loop repeats the same steps for every item.", "Loop: repeat for each item"),
                ]),
    steps=[
        new("Click basics, New File, and name it collections dot T S.", "basics/collections.ts", chapter="Arrays"),
        type_("Here's an array of browser names. String followed by square brackets means, a list of strings. The values go inside square brackets, separated by commas.",
              "const browsers: string[] = ['chromium', 'firefox', 'webkit'];", [("string[]", "a list of text"), ("[ ... ]", "the items")]),
        type_("To read one item, use its position, called the index. Careful, counting starts at zero. Length tells us how many items there are.",
              "\n\nconsole.log(browsers[0]);\nconsole.log(browsers.length);", [("browsers[0]", "the first item"), (".length", "number of items")]),
        run("Run it. Chromium, and three.", "node basics/collections.ts", "chromium"),
        type_("Push adds an item to the end. Notice the array is const, and we can still add to it. Const means we can't replace the whole list, but we can change what's inside.",
              "\n\nbrowsers.push('edge');\nconsole.log(browsers);", [(".push()", "add to the end")]),
        run("Now the list has four items.", "node basics/collections.ts", "'edge'"),
        type_("Now a loop. For const browser of browsers means, take the items one at a time, call the current one browser, and run what's inside the braces.",
              "\n\nfor (const browser of browsers) {\n  console.log(`Testing on ${browser}`);\n}", [("for ... of", "once for every item")], "Loops"),
        run("Four items, so four lines. That's how one test idea can be repeated over many inputs.", "node basics/collections.ts", "Testing on webkit"),
        type_("Next, an object. Curly braces, and inside them, pairs of name and value. These names are called properties.",
              "\n\nconst user = { name: 'Asha', age: 30, isAdmin: false };\nconsole.log(user.name, user.age);", [("{ key: value }", "an object"), ("user.name", "read a property with a dot")], "Objects"),
        run("We get Asha and thirty.", "node basics/collections.ts", "Asha 30"),
        type_("Real test data is usually a list of objects. Two users, each with a name and a role.",
              "\n\nconst users = [\n  { name: 'Asha', role: 'tester' },\n  { name: 'Ravi', role: 'developer' },\n];", [("[ { }, { } ]", "a list of objects")], "A list of objects"),
        type_("Filter keeps only the items that pass a question. Is the role equal to tester? Three equals signs compare two values. Then map turns each user into just the name.",
              "\n\nconst testers = users.filter((u) => u.role === 'tester');\nconsole.log(testers.map((u) => u.name));", [(".filter()", "keep matching items"), (".map()", "change each item"), ("===", "is equal to?")], "filter and map"),
        run("Only Asha is a tester, so we get a list with Asha.", "node basics/collections.ts", "[ 'Asha' ]"),
        type_("What if I ask for a property that doesn't exist, like email?", "\n\nconsole.log(user.email);", [("user.email", "we never added it")], "Catching a typo"),
        run("T S C says, property email does not exist on this type. This catches spelling mistakes before your test even starts.", "npx tsc --noEmit", "does not exist"),
        edit("Let's turn that line into a comment.", "console.log(user.email);", "// user has no email property"),
    ],
    outro=outro([
        ("Great job. Here's the summary.", None),
        ("Arrays hold lists, starting at position zero.", "Array index starts at 0"),
        ("Objects hold named properties.", "Object: user.name"),
        ("Loop with for of. Pick with filter. Transform with map.", "for...of, filter, map"),
        ("Practice. Make a list of three products with a name and a price, and print only the cheap ones. Next, we describe our own types. Bye!", "Practice: filter products by price"),
    ]),
)

# ------------------------------------------------------------------ 8
LESSONS[8] = dict(
    title="TypeScript Interfaces and Type Aliases Made Easy (Course #8)",
    thumb=("TYPESCRIPT", "INTERFACES", "and Types", "made easy"),
    thumb_code=["interface User {", "  name: string;", "  email: string;", "  age?: number;", "}"],
    about="Interfaces, optional properties and type aliases with union types, using user data you would see in tests.",
    tags="typescript interface, typescript type alias, union types, optional property, typescript for testers, test data types",
    intro=intro("Interfaces and\ntype aliases", "Hello again! Last time we made user objects. But what if someone on your team forgets the email? The test fails halfway through, and you waste time. Today we prevent that.",
                "What we'll learn", [
                    ("An interface describes the shape of an object. Which properties, and which types.", "interface: the shape of an object"),
                    ("A type alias gives a name to any type, including a fixed set of choices.", "type: a name for a type"),
                    ("Think of a form. It tells you which fields you must fill in.", "Like a form with required fields"),
                ]),
    steps=[
        new("Click basics, New File, and name it types dot T S.", "basics/types.ts", chapter="Your first interface"),
        type_("Interface, then a name, with a capital letter by convention. Every user must have a name and an email, both strings. Age has a question mark, which means it's optional.",
              "interface User {\n  name: string;\n  email: string;\n  age?: number;\n}", [("interface User", "describe a user"), ("age?: number", "optional property")]),
        type_("Now create a user and say, this one is a User. TypeScript will check it against the description.",
              "\n\nconst asha: User = { name: 'Asha', email: 'asha@example.com' };\nconsole.log(asha.name, asha.email);", [(": User", "must match the interface")]),
        run("It runs, even without an age, because age is optional.", "node basics/types.ts", "asha@example.com"),
        type_("Now let's forget something. Ravi has a name but no email.", "\n\nconst ravi: User = { name: 'Ravi' };", chapter="A missing property"),
        run("T S C catches it. Property email is missing. You find out now, not in the middle of a test run.", "npx tsc --noEmit", "is missing", [("is missing", "a required property was left out")]),
        edit("Add the email, and the error goes away.", "const ravi: User = { name: 'Ravi' };", "const ravi: User = { name: 'Ravi', email: 'ravi@example.com' };"),
        type_("Interfaces are great for function parameters. Label takes a User, so inside it V S Code knows exactly which properties exist.",
              "\n\nfunction label(user: User): string {\n  return `${user.name} <${user.email}>`;\n}\n\nconsole.log(label(ravi));", [("user: User", "the parameter has a shape")], "Using it in a function"),
        run("Ravi and his email.", "node basics/types.ts", "Ravi <ravi@example.com>"),
        type_("Now a type alias. A test result can be passed, failed or skipped, and nothing else. The vertical bar means or. This is called a union type.",
              "\n\ntype Status = 'passed' | 'failed' | 'skipped';\nconst result: Status = 'passed';\nconsole.log(result);", [("type Status", "a named type"), ("|", "or")], "Type aliases and unions"),
        run("It prints passed.", "node basics/types.ts", "passed"),
        type_("What about the word done? It sounds reasonable.", "\nconst other: Status = 'done';"),
        run("But it isn't in the list, so T S C rejects it. Type done is not assignable to type Status.", "npx tsc --noEmit", "not assignable", [("'done'", "not one of the three choices")]),
        edit("Comment it out, and we're clean.", "const other: Status = 'done';", "// 'done' is not a Status"),
        note("So which should you use? For the shape of an object, interface is a good default. For a set of choices, use type. Both disappear when the code runs. They only exist to help you while writing.",
             [("interface", "object shapes"), ("type", "unions and other types")], "interface or type?"),
    ],
    outro=outro([
        ("Lovely. Let's recap.", None),
        ("Interfaces describe objects.", "interface describes an object"),
        ("A question mark makes a property optional.", "? means optional"),
        ("Union types limit a value to a few choices.", "'passed' | 'failed' | 'skipped'"),
        ("Practice. Write a Product interface with a name, a price, and an optional discount. Next lesson, classes, the base of the page object model.", "Practice: interface Product"),
    ]),
)

# ------------------------------------------------------------------ 9
LESSONS[9] = dict(
    title="TypeScript Classes and Constructors, Before Page Object Model (Course #9)",
    thumb=("TYPESCRIPT", "CLASSES", "Constructors", "before Page Objects"),
    thumb_code=["class LoginPage {", "  constructor(url) {", "    this.url = url;", "  }", "  login(user) { }", "}"],
    about="Classes, constructors, this, methods, private and inheritance, explained with a login page example that prepares you for the Page Object Model.",
    tags="typescript classes, typescript constructor, this keyword, private typescript, inheritance, page object model basics",
    intro=intro("Classes and\nconstructors", "Hey there! If ten tests all log in the same way, and the login button changes, do you want to fix ten tests? Or one place? Classes give you that one place.",
                "Four words", [
                    ("A class is a blueprint.", "Class: a blueprint"),
                    ("An object made from it is called an instance.", "Instance: an object made from it"),
                    ("A method is a function that lives inside a class.", "Method: a function inside a class"),
                    ("And the constructor runs once, when the instance is created.", "Constructor: runs when created"),
                ]),
    steps=[
        new("Click basics, New File, and name it classes dot T S.", "basics/classes.ts", chapter="Build a class"),
        type_("Class, then the name, LoginPage. Inside, we first declare a property called u r l. Every login page object will remember its own address.",
              "class LoginPage {\n  url: string;", [("class LoginPage", "the blueprint"), ("url: string", "a property")]),
        type_("The constructor receives the address when we create the object. This dot u r l means, the u r l belonging to this object. So we store what we received.",
              "\n\n  constructor(url: string) {\n    this.url = url;\n  }", [("constructor", "runs on new"), ("this", "this particular object")]),
        type_("Then a method called login. No function keyword needed inside a class. It uses this dot u r l.",
              "\n\n  login(user: string): string {\n    return `${user} logged in at ${this.url}`;\n  }\n}", [("login()", "a method"), ("this.url", "read the stored value")]),
        type_("The blueprint does nothing on its own. New creates an instance, and calls the constructor. Then we call the method with a dot.",
              "\n\nconst loginPage = new LoginPage('example.com/login');\nconsole.log(loginPage.login('Asha'));", [("new", "create an instance")], "Create an instance"),
        run("Asha logged in at example dot com slash login.", "node basics/classes.ts", "Asha logged in at example.com/login"),
        type_("Sometimes a value should only be touched inside the class. Mark it private. This counter can only change through its add method. Plus plus means, add one.",
              "\n\nclass Counter {\n  private count = 0;\n\n  add() {\n    this.count++;\n    return this.count;\n  }\n}", [("private", "only usable inside the class"), ("count++", "add one")], "private"),
        type_("Create a counter, add twice, and print the second result.", "\n\nconst counter = new Counter();\ncounter.add();\nconsole.log(counter.add());"),
        run("Two.", "node basics/classes.ts", "2"),
        type_("Now try reading the private value from outside.", "\nconsole.log(counter.count);"),
        run("T S C stops us. Property count is private and only accessible within the class.", "npx tsc --noEmit", "private"),
        edit("Turn it into a comment.", "console.log(counter.count);", "// count is private"),
        type_("Last idea, inheritance. Base page has an open method. Home page extends Base page, so it gets that method for free, without writing it again.",
              "\n\nclass BasePage {\n  open() {\n    return 'page opened';\n  }\n}\n\nclass HomePage extends BasePage {}\n\nconsole.log(new HomePage().open());", [("extends", "inherit from another class")], "Inheritance"),
        run("Page opened. In the page object model, each screen of your app becomes a class like this, holding its locators and actions.", "node basics/classes.ts", "page opened"),
    ],
    outro=outro([
        ("You made it through classes. That's a big step.", None),
        ("A class is a blueprint, and new creates instances.", "class + new"),
        ("The constructor stores the starting values, using this.", "constructor and this"),
        ("Private protects, and extends shares.", "private and extends"),
        ("Practice. Create a SearchPage class with a search method. Next lesson, splitting code into files with import and export.", "Practice: class SearchPage"),
    ]),
)

# ------------------------------------------------------------------ 10
LESSONS[10] = dict(
    title="Import and Export in TypeScript: Organise Your Test Code (Course #10)",
    thumb=("TYPESCRIPT", "IMPORT", "and EXPORT", "organise your code"),
    thumb_code=["// helpers.ts", "export function", "  buildUrl() { }", "", "// main.ts", "import { buildUrl }"],
    about="Modules in TypeScript: named exports, default exports, imports and relative paths, and why every Playwright test starts with an import.",
    tags="typescript import export, typescript modules, default export, named export, relative path, typescript for testers",
    intro=intro("Import and\nexport", "Hi! Remember the first line of every Playwright test? Import test and expect. Today you'll finally create your own exports and imports, and that line will make complete sense.",
                "The idea", [
                    ("A module is simply a file that shares something.", "Module: a file that shares code"),
                    ("Export means, other files may use this.", "export: offer it to others"),
                    ("Import means, bring it into this file.", "import: bring it in"),
                ]),
    steps=[
        new("Click basics, New File, and name it helpers dot T S. Shared things will live here.", "basics/helpers.ts", chapter="Export"),
        type_("Export in front of a const makes it available to other files.", "export const baseUrl = 'https://playwright.dev';", [("export", "other files can import this")]),
        type_("We export a function too. It joins the base address with a path.",
              "\n\nexport function buildUrl(path: string): string {\n  return `${baseUrl}/${path}`;\n}", [("buildUrl", "a shared helper")]),
        new("Now a second file, main dot T S, which will use these.", "basics/main.ts", chapter="Import"),
        type_("Import, then in curly braces the exact names we want. From, then the path. Dot slash means, in the same folder. Because Node runs our file directly, we write the dot T S ending.",
              "import { baseUrl, buildUrl } from './helpers.ts';", [("{ baseUrl, buildUrl }", "names must match the exports"), ("./", "same folder")]),
        type_("Now use them as if they were written here.", "\n\nconsole.log(baseUrl);\nconsole.log(buildUrl('docs/intro'));"),
        run("Both work. The address, and the full documentation link.", "node basics/main.ts", "playwright.dev/docs/intro"),
        show("There's a second kind of export. Let's go back to helpers.", "basics/helpers.ts", "export function buildUrl", 3, [("named export", "imported by name, in braces")], "Default export"),
        type_("A default export is the one main thing a file offers. Here it's a small Logger class.",
              "\n\nexport default class Logger {\n  log(message: string) {\n    console.log(`[log] ${message}`);\n  }\n}", [("export default", "the file's main export")]),
        show("Back in main.", "basics/main.ts", "import { baseUrl", 1),
        type_("A default export is imported without curly braces. I've typed it here, next to where we use it, but in real projects keep all your imports at the top of the file. Then we create a logger and use it.",
              "\n\nimport Logger from './helpers.ts';\nnew Logger().log('done');", [("import Logger", "no braces for default")]),
        run("We see log, done.", "node basics/main.ts", "[log] done"),
        type_("What happens if we import something that doesn't exist?", "\nimport { missing } from './helpers.ts';", chapter="A common mistake"),
        run("T S C says, helpers has no exported member named missing. Check the spelling, and check that it was exported.", "npx tsc --noEmit", "no exported member"),
        edit("Comment it out.", "import { missing }", "// import only what helpers.ts exports"),
        note("Now look at a Playwright test again. Import test and expect, in curly braces, from the Playwright test package. Those are named exports. A package name has no dot slash, because it comes from node modules, not from your own folder.",
             [("from './helpers.ts'", "your own file"), ("from '@playwright/test'", "an installed package")], "Back to Playwright"),
    ],
    outro=outro([
        ("Excellent. Quick recap.", None),
        ("Named exports are imported with curly braces.", "Named: import { a } from ..."),
        ("A default export is imported without them.", "Default: import A from ..."),
        ("Your files use dot slash. Packages use their name.", "./file  vs  package-name"),
        ("Practice. Move one of your functions into a new file and import it. One lesson left in TypeScript, async and await. See you!", "Practice: move a function to a file"),
    ]),
)

# ------------------------------------------------------------------ 11
LESSONS[11] = dict(
    title="Async, Await and Promises Explained for Playwright (Course #11)",
    thumb=("TYPESCRIPT", "ASYNC", "AWAIT", "why your test needs it"),
    thumb_code=["const result =", "  await loadPage();", "", "// without await:", "Promise { <pending> }"],
    about="Promises, async and await explained slowly, including what happens when you forget await, and how to catch errors with try and catch.",
    tags="async await, javascript promises, typescript async, playwright await, missing await, try catch",
    intro=intro("Async, await\nand promises", "Welcome! If there's one thing that confuses new automation testers, it's this. Why is await everywhere? By the end of this video, you'll know exactly why.",
                "Picture a food order", [
                    ("You order food and get a token. The food isn't ready yet, but the token promises it will come.", "You get a token, not the food"),
                    ("In code, that token is called a Promise.", "Promise: a result that comes later"),
                    ("Await means, wait for the food before you start eating.", "await: wait for the result"),
                ]),
    steps=[
        new("Click basics, New File, and name it async dot T S.", "basics/async.ts", chapter="A Promise"),
        type_("This helper waits for some milliseconds. It returns a Promise of void, meaning it finishes later and gives back nothing. Set timeout is the timer that calls resolve when time is up.",
              "function wait(ms: number): Promise<void> {\n  return new Promise((resolve) => setTimeout(resolve, ms));\n}", [("Promise<void>", "finishes later, no value"), ("resolve", "marks the promise as done")]),
        type_("Three messages. Start. Then wait one second, and then print. Then means, do this when the promise is done. And a third line after it.",
              "\n\nconsole.log('1. start');\nwait(1000).then(() => console.log('3. one second later'));\nconsole.log('2. this runs first');", [(".then()", "run this when it is done")]),
        run("Look at the order. One, two, and only then three. The program did not stop at the wait. It carried on. That is the heart of asynchronous code.", "node basics/async.ts", "3. one second later"),
        type_("Loading a page is slow too. This function is marked async. Inside it we can use await. Its return type is a Promise of string, because the text arrives later.",
              "\n\nasync function loadPage(name: string): Promise<string> {\n  await wait(500);\n  return `${name} loaded`;\n}", [("async", "this function returns a Promise"), ("await", "pause here until done")], "async and await"),
        type_("Now another async function calls it, with await, and prints the result. We write await, and the code reads from top to bottom again.",
              "\n\nasync function run() {\n  const result = await loadPage('Home');\n  console.log(result);\n}\n\nrun();", [("await loadPage()", "get the value, not the token")]),
        run("Home loaded. Notice it appears before message number three, because it only waits half a second.", "node basics/async.ts", "Home loaded"),
        type_("Now the famous mistake. The same thing, but I forget the await.",
              "\n\nasync function forgot() {\n  const result = loadPage('Login');\n  console.log(result);\n}\n\nforgot();", [("no await", "we get the token itself")], "Forgetting await"),
        run("Look. Promise, pending. We printed the token, not the food. In a Playwright test, a missing await means the next step can start before this one has finished, and you get random failures.",
            "node basics/async.ts", "pending", [("Promise { <pending> }", "not finished yet")]),
        edit("Add the await.", "const result = loadPage('Login');", "const result = await loadPage('Login');"),
        run("Now it says Login loaded.", "node basics/async.ts", "Login loaded"),
        type_("Slow things can also fail. Try holds the risky step. If it fails, catch runs, and we can read the error message.",
              "\n\nasync function safe() {\n  try {\n    await Promise.reject(new Error('page not found'));\n  } catch (error) {\n    console.log('Caught:', (error as Error).message);\n  }\n}\n\nsafe();", [("try", "attempt the step"), ("catch", "handle the failure"), ("as Error", "tell TypeScript what it is")], "Errors with try and catch"),
        run("Caught, page not found. The program didn't crash.", "node basics/async.ts", "Caught: page not found"),
        note("So here's the rule for your tests. Every action and every check on the page returns a Promise. Put await in front of it. Go to, click, fill, and expect on a page element.",
             [("await page.goto()", "await actions"), ("await expect(...)", "await page checks")], "The rule for Playwright"),
    ],
    outro=outro([
        ("You've finished the TypeScript section. Seriously, well done.", None),
        ("A Promise is a result that arrives later.", "Promise: result comes later"),
        ("Await waits for it, inside an async function.", "await inside async"),
        ("Try and catch handle failures.", "try / catch"),
    ], [
        ("Tell me in the comments, which TypeScript topic was the hardest for you? It helps me explain it better.", "Which topic was hardest?\nTell us in the comments!"),
        ("Subscribe to R K Tech Learning, because next we go back to Playwright, and start working with the browser. See you there!", "Subscribe: Playwright fundamentals\nare next"),
    ]),
)
