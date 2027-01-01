"""Narration for lesson 1. The recorder holds each step on screen until its line has been spoken."""

LINES = {
    "intro": "Welcome to RK Tech Learning. This is the first lesson of our Playwright automation course with TypeScript. "
             "By the end of it, you will have a real automated test running in a real browser, written by you.",
    "agenda": "We start with a plain Windows computer. We will install Node.js and VS Code, create a Playwright project, write a test, "
              "break it on purpose, and fix it. You will also see two errors that stop many beginners. "
              "Everything on screen is real. The narration uses an AI voice.",
    "disclose": "I am using a clean Windows test computer in the cloud, so your desktop and user name will look a little different. "
                "Playwright officially supports Windows eleven or later.",
    "precheck_open": "Before installing anything, let's check whether Node.js is already there. Press the Windows key and R together, "
                     "type powershell, and press Enter.",
    "precheck_run": "Type node, space, two dashes, version. Then press Enter.",
    "precheck_error": "This red message says node is not recognized. Windows cannot find a program called node, because it is not installed yet. "
                      "Keep this window open. We will come back to it.",
    "site": "Open your web browser. Click the address bar, and go to nodejs dot org, slash e n, slash download. "
            "Always download software from its official website.",
    "lts": "Near the top you can see a version number marked L T S. That means long term support. It is the stable choice for learning and for work.",
    "download": "Scroll down to the section for a prebuilt Node.js. Check that it says Windows, and x sixty four, which is right for most computers. "
                "Then click Windows Installer, the M S I button.",
    "openfile": "The browser downloads the installer. When it finishes, click Open file.",
    "w_welcome": "This is the Node.js Setup Wizard. The first screen is only a welcome message. Click Next.",
    "w_license": "This is the license agreement. Read it, tick the box to accept the terms, and then click Next.",
    "w_folder": "Here you choose where Node.js is installed. The default folder, inside Program Files, is the right choice. Click Next.",
    "w_custom": "This screen lists the parts being installed. We need the Node.js runtime, which runs our code, and the N P M package manager, "
                "which downloads Playwright. Add to PATH lets you type these commands in any terminal. Leave everything as it is, and click Next.",
    "w_tools": "This screen offers extra tools for building native modules. We do not need them for this course, so leave the box empty, and click Next.",
    "w_ready": "Everything is ready. Click Install. On your computer, Windows may ask whether this app can make changes. Click Yes. "
               "On a company laptop without administrator rights, ask your I T team to install it.",
    "w_progress": "Now the wizard copies the files. This usually takes a minute or two.",
    "w_finish": "Node.js has been successfully installed. Click Finish.",
    "old_window": "Now go back to the PowerShell window we opened earlier, and run node version again.",
    "old_explain": "It still fails! Node is installed, but this window was opened before the installation, so it has an old copy of the PATH. "
                   "This confuses a lot of beginners. The fix is simple. Close the window, and open a new one.",
    "new_window": "Press Windows and R again, type powershell, and press Enter.",
    "node_ok": "Run node version. This time you see a version number, so Node.js is working.",
    "npm_try": "Now check N P M, with N P M, space, two dashes, version.",
    "npm_error": "Here is the second very common error. Running scripts is disabled on this system. "
                 "PowerShell blocks script files by default on Windows computers, and N P M starts through a script. "
                 "I set this test computer to that default setting, so you can see exactly what happens.",
    "policy": "To fix it, type this command. Set Execution Policy, scope current user, Remote Signed. It changes the rule only for your own account. "
              "It allows local scripts, and requires downloaded scripts to be signed. If your company controls this setting, ask I T first.",
    "policy_yes": "PowerShell asks you to confirm. Type Y, and press Enter.",
    "npm_ok": "Run N P M version again. It works. Node.js and N P M are both ready.",
    "vs_site": "Next, we need a code editor. Go back to the browser, and open code dot visual studio dot com.",
    "vs_download": "Click Download for Windows. This downloads the user installer, which normally does not need administrator rights.",
    "vs_open": "When the download finishes, click Open file.",
    "vs_admin": "My test account is an administrator, so Setup shows this notice. Click OK. On a normal account, you will not see it.",
    "vs_license": "Accept the license agreement, and click Next.",
    "vs_folder": "Keep the default install location, and click Next.",
    "vs_menu": "This is the Start menu folder name. Keep it, and click Next.",
    "vs_tasks": "On additional tasks, make sure Add to PATH is ticked. It lets us open VS Code from the terminal. Then click Next.",
    "vs_ready": "Click Install.",
    "vs_progress": "VS Code is being installed.",
    "vs_finish": "Untick the launch option, because we will open VS Code from our project folder. Then click Finish.",
    "folder_window": "Open a new PowerShell window, so that it knows about VS Code.",
    "mkdir": "Make a folder for the course, with mkdir, playwright course. Then move into it with c d.",
    "code_open": "Now type code, space, dot. The dot means, open the current folder.",
    "trust": "VS Code asks whether you trust this folder. We just created it ourselves, so click the trust button.",
    "vs_ready_ui": "This is VS Code. On the left is the Explorer, which shows the files in our folder. It is empty for now. "
                   "I made the font a little larger, so that you can read it easily.",
    "terminal": "Open the built in terminal. Hold Control, and press the backtick key, which is just under the Escape key.",
    "init": "Now the most important command of this lesson. N P M init playwright at latest. It creates a new Playwright project in this folder.",
    "p_proceed": "N P M asks permission to download the Playwright setup tool. Type Y, or just press Enter.",
    "p_language": "Choose the language. TypeScript is already selected. Press Enter.",
    "p_folder": "The tests will live in a folder called tests. Press Enter to accept it.",
    "p_actions": "It asks about a GitHub Actions workflow, for running tests automatically on GitHub. We will cover that later. "
                 "The default is yes, so type N, and press Enter.",
    "p_browsers": "Finally, install the browsers. Answer Yes. Playwright downloads its own versions of Chromium, Firefox and WebKit.",
    "installing": "The download can take a few minutes, depending on your internet. I have speeded up the waiting.",
    "init_done": "The words Happy hacking mean the project is ready.",
    "version": "Let's verify it. Run n p x playwright, version. n p x runs a tool that is installed inside this project.",
    "version_ok": "We have a version number, so Playwright is installed.",
    "tour_config": "Look at the files on the left. Open playwright dot config dot t s. This file controls the test run: "
                   "where the tests are, which reporter is used, and which browsers to run.",
    "tour_package": "Package dot json records the tools our project depends on. You can see Playwright Test listed here.",
    "tour_example": "Inside the tests folder, Playwright added an example test. Instead of using it, let's write our own.",
    "newfile": "Select the tests folder, click the New File icon, and name the file first dot spec dot t s. "
               "The ending, spec dot t s, tells Playwright that this is a test file written in TypeScript.",
    "c_import": "Line one imports two things from Playwright. Test, which defines a test case, and expect, which checks results.",
    "c_test": "Here we define one test. The text in quotes is its name, written so that anyone can understand it. "
              "Playwright gives us page, which represents a browser tab. The word async means this function has steps that take time.",
    "c_goto": "First, open the Playwright website. Await means, wait until this step is finished before moving on.",
    "c_click": "Next, find the link named Get started, using its role and its visible name, just as a user would see it. Then click it.",
    "c_expect": "Finally, the assertion. We expect a heading called Installation to be visible. Without a check like this, a test proves nothing.",
    "save": "Save the file with Control and S.",
    "run": "Now run it. N P X playwright test, first, project chromium, and headed, so that we can watch the browser.",
    "passed": "One passed. The browser opened, clicked the link, and found the heading. That is your first automated test.",
    "break": "A good tester also checks that a test can fail. Let's change the expected heading to Install Guide, which does not exist. Then save.",
    "run_fail": "Run the same command again.",
    "failed": "It fails, and Playwright waited five seconds before giving up. The message shows what it was looking for, "
              "and the exact line in our file. The HTML report opens automatically in the browser.",
    "report_fail": "The report shows the failed test, the error, and each step. Always read the error first, before changing any code.",
    "stop": "Go back to VS Code. The terminal is still serving the report, so press Control and C to stop it.",
    "fix": "The page really says Installation, so put the correct word back, save, and run the test again.",
    "fixed": "It passes again. We saw it fail for the right reason, and pass for the right reason.",
    "report": "To open the last report at any time, run n p x playwright, show report.",
    "report_ok": "Here is our passing test. Click its name to see every step, with the time each one took.",
    "recap": "Let's review. We installed Node.js, fixed the PATH and script errors, installed VS Code, created a Playwright project, "
             "and wrote, ran, broke, and fixed a test.",
    "practice": "Your practice task. Inside the same file, add a second test that opens the Playwright website, "
                "and checks that the page title contains the word Playwright. The method is called to Have Title.",
    "outro": "In lesson two, we will look inside the project, and learn the TypeScript you need. "
             "Thank you for learning with RK Tech Learning. See you in the next lesson.",
}
