"""Lessons 5-7: the seven short TypeScript lessons merged into three longer ones with more explanation."""

from content import LESSONS as OLD
from content import note


def merge(parts, extra, **meta):
    """Joins old lessons; `extra` maps (old lesson, step number) to plain-language recaps added after that step."""
    steps = []
    for number in parts:
        for index, step in enumerate(OLD[number]["steps"]):
            step = dict(step)
            if index == 0 and not step.get("chapter"):
                step["chapter"] = OLD[number]["intro"][0][1].replace("\n", " ")
            steps.append(step)
            if (number, index) in extra:
                steps.append(note(extra[(number, index)]))
    return dict(meta, steps=steps)


def walk(heading, code, points):
    return ("code", heading, points, code)


LESSONS = {}

LESSONS[5] = merge([5, 6], {
    (5, 1): "Before we go on, what have we installed? TypeScript gives us the checker, called T S C. The settings file tells it how strict to be. And the basics folder is just a tidy place to practise.",
    (5, 7): "Let's read that line again, slowly. Const. This value stays. Course name. The label on the box. Colon string. Only text goes in. Equals. Put this in it. And the semicolon ends the sentence.",
    (5, 9): "So why do we write types at all? Because in a big test suite, a wrong value travels a long way before it breaks something. With a type, you find it the moment you write it.",
    (5, 17): "Const, or let? Here's a simple habit that experienced testers follow. Start with const. Change it to let only when you really need a new value later. It protects you from accidents.",
    (5, 18): "If you can read that output and point to the line that printed it, you've understood this part. If not, pause here, and match them one by one.",
    (6, 3): "Let's follow what happens when this line runs. Asha goes into the function. Inside, the parameter called name now holds Asha. The function builds the greeting and returns it. And console log prints what came back.",
    (6, 6): "Notice the difference between print and return. Print only shows something on the screen. Return hands a value back, so your code can use it again. In tests you'll return things far more often than you print them.",
    (6, 13): "When you see a default value, read it as, unless you tell me otherwise. Open page, in chromium, unless you tell me otherwise.",
},
    title="TypeScript Variables, Types and Functions Explained From Zero (Course #5)",
    thumb=("TYPESCRIPT", "VARIABLES", "+ Functions", "every line explained"),
    thumb_code=["const name = 'Asha';", "function greet(", "  name: string) {", "  return name;", "}"],
    about="TypeScript from zero: setup, const and let, string, number and boolean, type errors, functions, parameters, return values, arrow functions and default values.",
    tags="typescript for beginners, typescript variables, typescript types, typescript functions, arrow functions, typescript for testers",
    intro=[("title", "Variables, types\nand functions", [
        ("Hey, welcome back! So far we've run tests that were mostly written for us. From today, you'll be able to write them yourself. We start with the two building blocks of every program. Values, and functions. Take your time with this one. It's the foundation for everything after it.", None)]),
        ("bullets", "Three ideas for today", [
            ("A variable is a box with a name on it. You put a value in, and you use the name later.", "Variable: a named box that holds a value"),
            ("A type says what kind of value is allowed in the box. Text, a number, or true and false.", "Type: what kind of value is allowed"),
            ("A function is like a coffee machine. Something goes in, some work happens, and something comes out.", "Function: input, work, output"),
        ]),
        walk("Read it before we type it", "const courseName: string = 'Playwright';\nlet lessonNumber: number = 5;\n\nfunction greet(name: string): string {\n  return `Hello ${name}`;\n}\n\nconsole.log(greet('Asha'));", [
            ("Here's a small preview of what we'll build. Read it like English with me.", ([], None)),
            ("First line. A constant called course name, which holds text.", ([1], ("const", "a value that stays"))),
            ("Second. A value that can change, called lesson number, and it's a number.", ([2], ("let", "a value that can change"))),
            ("Then a function called greet. It takes a name, and gives back text.", ([4, 5, 6], ("function", "reusable steps with a name"))),
            ("And the last line uses it. That's the whole idea. Now let's build it properly, one line at a time.", ([8], ("greet('Asha')", "run the function"))),
        ])],
    outro=OLD[5]["outro"][:0] + [("bullets", "What you learned", [
        ("That was a lot, and you stayed with it. Let's collect it.", None),
        ("Const for values that stay, let for values that change.", "const stays, let changes"),
        ("String, number and boolean are the basic types.", "string, number, boolean"),
        ("T S C checks your types. Node runs your code.", "tsc checks, node runs"),
        ("A function takes parameters and returns a value.", "Parameters in, return value out"),
        ("Practice before the next lesson. Write a function called is passed that takes a score and returns true when it's fifty or more. Next, we work with lists and objects. See you there!", "Practice: isPassed(score)"),
    ])])

LESSONS[6] = merge([7, 8], {
    (7, 2): "Why does counting start at zero? Think of the number as how far you are from the start. The first item is zero steps away. It feels odd for a day, and then it becomes natural.",
    (7, 7): "Let's trace the loop. First round, browser is chromium, and we print it. Second round, browser is firefox. Then webkit, then edge. When the list ends, the loop ends. No counting needed from you.",
    (7, 9): "Array or object, how do you choose? If you have many of the same thing, use an array. If you have several facts about one thing, use an object. And very often you'll have an array of objects.",
    (7, 12): "Filter and map look strange at first. Read filter as keep only, and map as turn each one into. Keep only the testers, then turn each one into its name.",
    (8, 1): "Read the interface like a form. Name, required. Email, required. Age, optional. Anyone who fills in this form has to follow it.",
    (8, 10): "This is why interfaces matter on a team. The person who writes the data and the person who uses it agree on the shape, and TypeScript makes sure both keep the promise.",
},
    title="TypeScript Arrays, Objects, Loops and Interfaces for Test Data (Course #6)",
    thumb=("TYPESCRIPT", "TEST DATA", "Arrays + Objects", "loops and interfaces"),
    thumb_code=["interface User {", "  name: string;", "}", "for (const u of", "  users) { }"],
    about="Arrays, objects, loops, filter, map, interfaces, optional properties and union types, all explained with test data examples.",
    tags="typescript arrays, typescript objects, typescript interface, union types, for of loop, test data, typescript for testers",
    intro=[("title", "Working with\ntest data", [
        ("Welcome back! Testing is full of data. Browsers, users, products, expected results. Today you'll learn to store that data neatly, go through it, and make sure nobody on your team gets the shape wrong.", None)]),
        ("bullets", "Four words to know", [
            ("An array is an ordered list.", "Array: an ordered list"),
            ("An object groups facts about one thing, each with a name.", "Object: named facts about one thing"),
            ("A loop repeats the same steps for every item.", "Loop: repeat for each item"),
            ("And an interface describes what an object must look like.", "Interface: the required shape"),
        ]),
        walk("Read it before we type it", "interface User {\n  name: string;\n  role: string;\n}\n\nconst users: User[] = [{ name: 'Asha', role: 'tester' }];\nfor (const user of users) {\n  console.log(user.name);\n}", [
            ("Here's where we're heading. Let's read it together.", ([], None)),
            ("This part says what a user is. It has a name and a role, both text.", ([1, 2, 3, 4], ("interface User", "the shape of a user"))),
            ("This line makes a list of users. The square brackets after User mean, many of them.", ([6], ("User[]", "a list of users"))),
            ("And the loop visits each user and prints the name. Simple, right? Let's build up to it.", ([7, 8, 9], ("for ... of", "visit every item"))),
        ])],
    outro=[("bullets", "What you learned", [
        ("Great work. Let's put it together.", None),
        ("Arrays hold lists and start at position zero.", "Array index starts at 0"),
        ("Objects hold named properties.", "user.name reads a property"),
        ("For of repeats steps, filter picks, and map transforms.", "for...of, filter, map"),
        ("Interfaces and union types stop wrong data early.", "interface and 'a' | 'b'"),
        ("Practice. Create a Product interface, make a list of three products, and print only the cheap ones. Next lesson, classes, modules and async. See you!", "Practice: filter a product list"),
    ])])

LESSONS[7] = merge([9, 10, 11], {
    (9, 3): "Let's slow down on this, because it trips up almost everyone. This means, the object I'm working with right now. If you create two login pages, each one keeps its own address.",
    (9, 5): "So, class, constructor, method. A class is the plan. The constructor sets things up once. A method is something the object can do.",
    (9, 13): "This is the heart of the page object model. One class per screen. When the screen changes, you fix one class, and every test that uses it is fixed.",
    (10, 6): "Think of export and import as a library desk. A file puts a book on the desk with export. Another file borrows it, by name, with import.",
    (11, 3): "Imagine ordering coffee. You don't stand frozen at the counter. You take your token, and you do other things until it's called. That is what the program just did.",
    (11, 8): "Remember this picture of pending. Whenever a test behaves strangely, and you see a Promise where you expected a value, look for a missing await first.",
},
    title="TypeScript Classes, Import/Export and Async Await for Playwright (Course #7)",
    thumb=("TYPESCRIPT", "CLASSES", "and ASYNC", "ready for real tests"),
    thumb_code=["class LoginPage {", "  async login() {", "    await", "      page.click();", "  }", "}"],
    about="Classes, constructors, private members, inheritance, import and export, Promises, async and await, with the reasons Playwright tests need them.",
    tags="typescript classes, typescript modules, import export, async await, promises, page object model basics, typescript for playwright",
    intro=[("title", "Classes, modules\nand async", [
        ("Hi! This is the last TypeScript lesson, and it's the one that connects everything to real test frameworks. How to group code in classes, how to share it between files, and why you keep seeing async and await. Grab a coffee. It's worth it.", None)]),
        ("bullets", "What each one solves", [
            ("If ten tests log in the same way, a class lets you write it once.", "Classes: write shared behaviour once"),
            ("If one file gets too long, import and export let you split it.", "Modules: split code into files"),
            ("And if something takes time, like loading a page, async and await make the code wait for it.", "Async: wait for slow things"),
        ]),
        walk("Read it before we type it", "export class LoginPage {\n  url = 'example.com/login';\n\n  async open() {\n    await loadPage(this.url);\n  }\n}", [
            ("Here's a sketch of a page object. All three ideas are in these few lines.", ([], None)),
            ("Export lets other files use this class.", ([1], ("export class", "shared with other files"))),
            ("The class keeps its own address in a property.", ([2], ("url", "data the object keeps"))),
            ("Open is a method marked async, and inside it we await the slow step. By the end of this lesson every word here will be familiar.", ([4, 5], ("async / await", "wait for slow work"))),
        ])],
    outro=[("bullets", "You finished TypeScript", [
        ("You've finished the TypeScript section. Seriously, well done.", None),
        ("Classes bundle data and actions.", "class, constructor, methods"),
        ("Import and export split code into files.", "export and import"),
        ("Await waits for a Promise, inside an async function.", "await inside async"),
        ("Next, we go back to Playwright and drive a real browser.", "Next: Playwright in a real browser"),
    ]), ("question", "Your turn", [
        ("Tell me in the comments which TypeScript topic was the hardest. It helps me explain it better.", "Which topic was hardest?\nTell us in the comments!"),
        ("And subscribe to R K Tech Learning so you don't miss the next one. See you there!", "Subscribe for the next lesson"),
    ])])
