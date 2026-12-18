/** Single source for the public site's name, URL and the static SEO landing pages (used by layout, sitemap, robots and the pages themselves). */
export const SITE_URL = "https://resumenovaai.pages.dev";
export const SITE_NAME = "ResumeNova AI";
export const HOME_TITLE = "ResumeNova AI | Free ATS Checker, Resume Builder & AI Interview Preparation";
export const HOME_DESC = "ResumeNova AI (resumenovaai): free ATS checker and resume score analyzer, AI resume builder and AI interview preparation with mock interview questions. Get hired faster.";
export const SHARE_DESC = "Check your ATS resume score, improve your resume with AI, build professional resumes, and prepare for interviews with ResumeNova AI.";
export const OG_IMAGE = "/og-image.png";

export const abs = (path: string) => `${SITE_URL}${path}`;

export interface SeoPageDef {
  slug: string;
  nav: string; // short link label
  title: string;
  description: string;
  h1: string;
  intro: string;
  sections: { h2: string; body: string }[];
  bullets: { h2: string; items: string[] };
  steps: string[];
  faqs: [string, string][];
  related: string[];
}

export const PAGES: SeoPageDef[] = [
  {
    slug: "ats-resume-checker",
    nav: "ATS Resume Checker",
    title: "Free ATS Resume Checker - Check Your Score | ResumeNova AI",
    description: "Upload your PDF or Word resume and get a free ATS score out of 100 with clear fixes. ResumeNova AI shows what applicant tracking systems can and cannot read.",
    h1: "Free ATS Resume Checker",
    intro: "Most employers use an applicant tracking system (ATS) to collect and filter resumes before a person reads them. ResumeNova AI reads your resume the way that software does, scores it out of 100, and tells you exactly what to fix.",
    sections: [
      { h2: "What an ATS resume checker does", body: "An ATS cannot guess what a messy file means. It extracts text, looks for standard section headings such as Experience and Education, and matches your content to the job. Our checker runs the same kind of test on your own file, so you can find problems like missing contact details, unreadable layouts or weak keywords before you apply." },
      { h2: "Same score for PDF and Word", body: "Your score depends on your content, not on the file format. A resume with identical text scores about the same as a PDF or a DOCX. You can also upload a PNG or JPG photo of a resume, which we read with text recognition." },
      { h2: "Honest, rule-based scoring", body: "The 100-point score is calculated by a transparent rubric, not guessed by an AI. AI is used only to write advice in plain language. Every account gets an instant rule-based score at no cost, and the ATS score is an estimate rather than an official score from any employer system." },
    ],
    bullets: { h2: "What you get", items: ["A score out of 100 with a breakdown: readability, sections, completeness, keywords and clarity", "A list of fixes ranked by how many points they add", "Contact, section and date checks on every page of your resume", "A friendly message if the file does not look like a resume, so no check is wasted"] },
    steps: ["Create a free account.", "Upload your resume as a PDF, Word file or image.", "Read your score and the list of fixes.", "Apply fixes in the Resume Improver and check again."],
    faqs: [
      ["Is the ATS resume checker free?", "Yes. Every account gets an instant rule-based ATS score for free, plus two AI-reviewed checks. Extra AI features use credits that you buy once, with no subscription."],
      ["Which files can I upload?", "PDF, Word (DOCX), PNG and JPG files up to 5 MB."],
      ["Is my resume private?", "Your resume is visible only to you. You can export or delete your data at any time from Settings."],
    ],
    related: ["resume-score-checker", "resume-optimization", "ats-friendly-resume"],
  },
  {
    slug: "resume-score-checker",
    nav: "Resume Score Checker",
    title: "Resume Score Checker - Score Out of 100 | ResumeNova AI",
    description: "See your resume score out of 100 in seconds. ResumeNova AI explains every point, shows the biggest gaps and lets you raise the score step by step.",
    h1: "Resume Score Checker",
    intro: "A single number is only useful if you know where it comes from. The ResumeNova AI resume score checker gives you a score out of 100 and shows how each part of your resume contributed to it.",
    sections: [
      { h2: "How your resume score is calculated", body: "The score adds up five areas: how well the file can be read, whether it has the standard sections, how complete your details are, how strong the keywords and achievements are, and how clear the writing is. Each area has its own mini-score, so you can see at a glance whether the problem is layout, missing content or weak wording." },
      { h2: "Watch the score rise", body: "In the Resume Improver, every fix shows the real number of points it earns. Free fixes show the exact gain, measured on your own resume. AI rewrites show the most they can add, and after you apply one you see the points you actually gained." },
      { h2: "Score against one job", body: "Use the Job Match Checker to score your resume for one specific role. It blends your general score with how many of the job's required skills your resume shows, and keeps that score separate from your general one." },
    ],
    bullets: { h2: "Inside your score report", items: ["Five category scores so you know where to focus", "Checks that failed and how many points each one cost", "Missing sections and keywords", "A separate job-specific score when you add a job description"] },
    steps: ["Upload your resume.", "Open the score report.", "Apply the fixes with the biggest gain first.", "Re-check to confirm the new score."],
    faqs: [
      ["What is a good resume score?", "Scores above about 80 mean your resume is easy for an ATS to read and has the main sections and keywords. Use the fixes list to close the remaining gap."],
      ["Does a higher score guarantee an interview?", "No. The score is an estimate of ATS-readiness and resume quality. It does not guarantee interviews or hiring."],
      ["Can I check my score for a specific job?", "Yes. The Job Match Checker scores your resume against a job title or a pasted job description."],
    ],
    related: ["ats-resume-checker", "resume-analyzer", "resume-optimization"],
  },
  {
    slug: "resume-analyzer",
    nav: "Resume Analyzer",
    title: "AI Resume Analyzer - Analyze Your Resume | ResumeNova AI",
    description: "Analyze your resume with ResumeNova AI. See how it is parsed, which sections and keywords are missing, and get clear AI-written advice you control.",
    h1: "AI Resume Analyzer",
    intro: "ResumeNova AI reads your resume completely, page by page, splits it into sections and shows you what it found. Then it explains what is weak and how to fix it, in plain language.",
    sections: [
      { h2: "A complete reading, not a skim", body: "The analyzer extracts the full text of every page, rebuilds lines from the layout, recognises headings even when they are letter-spaced, and reads link targets hidden behind labels. If the first reading is incomplete, a fallback reader makes sure you always get a result." },
      { h2: "Advice grounded in your own facts", body: "The AI works only with what your resume says. It never adds numbers, skills or employers that you did not write. When it does not know a detail, it leaves a [placeholder] for you to fill in or asks a question." },
      { h2: "From analysis to action", body: "Each finding links to a fix. Apply the fixes one at a time in the Resume Improver, see the score change, undo anything you do not like and download the improved resume as a PDF or Word file." },
    ],
    bullets: { h2: "What the analysis covers", items: ["Contact details, links and location", "Standard sections and their order", "Skills and keywords for your target role", "Achievements, action verbs and measurable results", "Length, clarity and consistency"] },
    steps: ["Upload your resume.", "Review the analysis and score.", "Open the Resume Improver to apply suggestions.", "Download the improved resume."],
    faqs: [
      ["Does the AI change my resume without asking?", "No. Every change is shown first and nothing is applied until you choose it. You can undo changes at any time."],
      ["Can the analyzer read scanned resumes?", "Photos and scans saved as PNG or JPG are read with text recognition. Check the text for mistakes after reading."],
      ["Can I analyze more than one resume?", "Yes. You can keep up to 20 resumes in your account and compare their scores."],
    ],
    related: ["ats-resume-checker", "resume-score-checker", "resume-optimization"],
  },
  {
    slug: "ai-resume-builder",
    nav: "AI Resume Builder",
    title: "AI Resume Builder - Build a Resume Online | ResumeNova AI",
    description: "Build a professional resume with AI help on every section. See your ATS score update as you type, pick from ATS-friendly templates and download PDF or DOCX.",
    h1: "AI Resume Builder",
    intro: "Write your resume section by section with AI help where you need it. The ResumeNova AI resume builder shows a live preview and a live ATS score while you type, so you never have to guess.",
    sections: [
      { h2: "Write every section with AI help", body: "Use the Improve with AI button on your headline, summary, job titles, bullet points, education details, projects, certifications, achievements and custom sections. The AI offers a few better versions with the same facts, and you pick the one you like." },
      { h2: "Add sections that earn points", body: "Beyond the standard sections you can add Languages, Volunteering, Training and Courses, Publications, Interests or any custom section. Each custom section shows how it changes your ATS score right now, so you know whether it helps." },
      { h2: "Start from your existing resume", body: "Already have a resume? Fill the builder from an uploaded file, or choose a template and fill it with your resume in one step. Your work is saved automatically, and you can switch templates without losing content." },
    ],
    bullets: { h2: "Builder features", items: ["Live ATS score and preview while you type", "AI suggestions that never invent facts", "Custom sections with a visible score impact", "Tailor your resume to a job description", "Download as PDF or DOCX"] },
    steps: ["Choose a template or import your resume.", "Fill in each section and use AI where helpful.", "Watch your ATS score and fix the tips shown.", "Download your resume."],
    faqs: [
      ["Can I build a resume for a specific job?", "Yes. Paste a job description and the builder gives specific, truthful suggestions for tailoring your resume to that job."],
      ["Does the AI make things up?", "No. Numbers and skills that are not in your own text are blocked. Unknown details appear as placeholders for you to complete."],
      ["Is the resume builder free?", "You can start free with the free templates and a number of free AI suggestions. Paid plans use credits you buy once, with no subscription."],
    ],
    related: ["ats-friendly-resume", "resume-optimization", "ai-career-tools"],
  },
  {
    slug: "ats-friendly-resume",
    nav: "ATS-Friendly Resume Templates",
    title: "ATS-Friendly Resume Templates | ResumeNova AI",
    description: "Choose from 23 professional resume templates, including single-column ATS-friendly designs. Preview, fill with your resume and download as PDF or DOCX.",
    h1: "ATS-Friendly Resume Templates",
    intro: "An ATS-friendly resume uses a clean layout, standard headings and real text. ResumeNova AI offers 23 resume templates, and the single-column designs are marked as the safest choice for strict applicant tracking systems.",
    sections: [
      { h2: "What makes a resume ATS-friendly", body: "Use readable text rather than images, simple formatting, a clear name and contact line, and standard headings such as Experience, Education and Skills. Single-column layouts are read in the right order by every system, while two-column designs usually work well with modern ones." },
      { h2: "Free and premium templates", body: "Free accounts can use the free templates. Paid plans unlock every template, and a few signature designs cost a small number of credits the first time you download a resume with them. The cost is shown next to each template before you choose." },
      { h2: "The download matches the preview", body: "The PDF and the Word file are built from the same design you preview. Long contact lines and links stay inside the page, and the layout is checked so nothing is cut off." },
    ],
    bullets: { h2: "Template tips", items: ["Pick a single-column template for strict job portals", "Use the Best for ATS filter to see the safest designs", "Fill a template with your uploaded resume in one step", "Switch designs any time without retyping"] },
    steps: ["Open the templates and preview a design.", "Choose to fill it with your resume, your draft or start blank.", "Edit in the Resume Builder.", "Download as PDF or DOCX."],
    faqs: [
      ["Are all templates ATS-friendly?", "Single-column templates are the safest choice. Two-column templates are clearly labelled so you can choose for the job portal you are using."],
      ["Can I change the template later?", "Yes. Your content stays the same when you switch templates."],
      ["Do templates cost credits?", "Free templates cost nothing. A few signature templates cost 2 or 3 credits on the first download."],
    ],
    related: ["ai-resume-builder", "ats-resume-checker", "resume-optimization"],
  },
  {
    slug: "resume-optimization",
    nav: "Resume Optimization",
    title: "Resume Optimization with AI - ATS Improver | ResumeNova AI",
    description: "Optimize your resume for ATS and for each job. Apply measured improvements, add missing keywords honestly and see your score rise with ResumeNova AI.",
    h1: "Resume Optimization with AI",
    intro: "Resume optimization means making your resume easier for software to read and easier for a recruiter to say yes to. ResumeNova AI lets you do it step by step and see the real result of every change.",
    sections: [
      { h2: "Measured improvements, not promises", body: "Each suggestion in the Resume Improver is applied to a copy of your resume and scored again, so a free fix shows the exact points it adds. Recruiter-polish suggestions that do not change the score are labelled as such." },
      { h2: "Tailor your resume to a job", body: "Add a job title or paste a full job description in the Job Match Checker. You see which required skills you already show, which are missing, and you can tick the ones you truly have. Missing skills are never added for you." },
      { h2: "Keep control", body: "Apply suggestions one by one or all at once, read the before and after text, undo the last change or start over from your original. Your progress is saved automatically." },
    ],
    bullets: { h2: "Optimization tools", items: ["Resume Improver with real point gains", "Job Match Checker with a separate job-specific score", "Keyword suggestions you confirm before they are added", "Undo and start over at any time", "Download the optimized resume as PDF or DOCX"] },
    steps: ["Upload your resume.", "Open the Resume Improver.", "Add a target job title or job description.", "Apply improvements and download."],
    faqs: [
      ["Will the AI add skills I do not have?", "No. Skills you do not list are only suggested for you to confirm, and numbers that you did not write are never added."],
      ["How is the Job Match Checker different from the ATS checker?", "The ATS checker scores your resume in general. The Job Match Checker scores it for one job and keeps its own score and suggestions."],
      ["Can I undo an improvement?", "Yes. You can undo the last improvement or start again from your original resume."],
    ],
    related: ["ats-resume-checker", "resume-score-checker", "ai-resume-builder"],
  },
  {
    slug: "ai-interview-preparation",
    nav: "AI Interview Preparation",
    title: "AI Interview Preparation & Mock Interview | ResumeNova AI",
    description: "Prepare for job interviews with questions written from your own resume. Practise answers, run timed mock interviews and get instant AI feedback.",
    h1: "AI Interview Preparation",
    intro: "The AI Interview Studio in ResumeNova AI writes interview questions from your own experience, skills and projects, so you practise for the interview you will really have.",
    sections: [
      { h2: "Questions built from your resume", body: "Upload your resume, review what we found and edit anything before questions are written. Each question is labelled so you can see whether it comes from your resume, from a job description or is a common question for the role." },
      { h2: "Practise and get feedback", body: "Type your answer to any question and get a score out of 10, what worked, how to improve, the points you missed and a stronger sample answer that reuses only your own facts. You can also use the Improve with AI button to polish an answer." },
      { h2: "Voice mock interviews", body: "In a timed mock interview the AI interviewer asks each question out loud in a natural English voice, and you answer by speaking. Your answer is written down for you to check, then scored with feedback. At the end you get a report with an average score, scores by category, strengths, focus areas and a study plan." },
    ],
    bullets: { h2: "What you can practise", items: ["Resume-based, technical, project, coding and scenario interviews", "Behavioral, HR and leadership questions", "Job description interviews for a specific role", "Ask Interview AI for explanations and examples", "History, saved questions and a progress dashboard"] },
    steps: ["Choose an interview type.", "Pick your resume and review the profile.", "Choose 10 to 25 questions and generate them.", "Practise answers and read your feedback."],
    faqs: [
      ["Is interview preparation free?", "Every account gets one basic resume-based interview of 10 questions for free, plus feedback on answers, history and progress. Other interview types and longer sessions use credits."],
      ["Does it work for jobs outside tech?", "Yes. For other fields, such as banking, the questions focus on that job's own knowledge and real situations rather than coding."],
      ["Are my answers saved?", "Your sessions, answers and feedback are saved in your account, and you can delete them at any time."],
    ],
    related: ["ai-mock-interview", "interview-questions-generator", "ai-career-tools"],
  },
  {
    slug: "interview-questions-generator",
    nav: "Interview Questions Generator",
    title: "AI Interview Questions Generator | ResumeNova AI",
    description: "Generate 10 to 25 interview questions for your role. ResumeNova AI writes questions from your resume or a job description, with answers and follow-ups.",
    h1: "AI Interview Questions Generator",
    intro: "Generate a focused set of interview questions in seconds. Choose a role, an experience level and a difficulty, and ResumeNova AI writes questions that match your resume or the job you are applying for.",
    sections: [
      { h2: "You choose the size and style", body: "Pick 10 to 25 questions from a simple dropdown, then choose a difficulty and a style such as direct questions, real-world scenarios or tricky questions. You can also decide what to include with each question: just the question, a short answer, a detailed answer, an explanation, a code example or evaluation criteria." },
      { h2: "Paste a job description", body: "Add a job description and the questions follow that job: its responsibilities, its field and its real situations. Skills the job needs that your resume lacks are asked as preparation questions, never as experience you have." },
      { h2: "Checked before you see them", body: "Every question is checked for length, duplicates and relevance, and a shortfall is topped up once. You can search, filter by category, save favourites and export a session as PDF, Markdown or text." },
    ],
    bullets: { h2: "Generator options", items: ["10 to 25 questions per session", "Technical, project, coding, scenario, behavioral and HR types", "Model answers, explanations, code and evaluation criteria", "Follow-up questions to expect", "Export as PDF, Markdown or text"] },
    steps: ["Open the AI Interview Studio.", "Choose the interview type and your resume.", "Pick the number of questions and generate.", "Practise, save and export."],
    faqs: [
      ["How many questions can I generate?", "Between 10 and 25 per session. The button shows the number you chose, for example Generate 20 questions."],
      ["Can I generate questions for a job I am switching to?", "Yes. Paste that job's description and most of the questions will be about the new job, with a few on how your experience transfers."],
      ["What does it cost?", "A session costs 1 credit, or 2 credits above 20 questions. Your first basic session is free."],
    ],
    related: ["ai-interview-preparation", "ai-career-tools", "resume-analyzer"],
  },
  {
    slug: "ai-career-tools",
    nav: "AI Career Tools",
    title: "AI Career Tools - Resume, Jobs & Interviews | ResumeNova AI",
    description: "One upload, a whole career toolkit: ATS resume checker, AI resume builder, job finder, Naukri profile builder and AI interview preparation by ResumeNova AI.",
    h1: "AI Career Tools in One Place",
    intro: "ResumeNova AI brings the tools of a job search together. Upload your resume once and use it to check, improve, build, find jobs and practise interviews.",
    sections: [
      { h2: "Check and improve", body: "The ATS Resume Checker scores your resume out of 100, the Resume Improver applies fixes with measured gains, and the Job Match Checker scores your resume for one job." },
      { h2: "Create", body: "The Resume Builder writes sections with AI help and a live score, and the Resume Templates page offers 23 designs, including ATS-friendly single-column ones." },
      { h2: "Find work and prepare", body: "The Job Finder lists live openings from employer career pages and trusted job boards for your country, matched to your resume, and links to the employer's own application page. The Naukri Profile Builder prepares a complete, copy-ready Naukri profile, and the AI Interview Studio prepares you for the interview." },
    ],
    bullets: { h2: "Every tool", items: ["ATS Resume Checker and Resume Improver", "Job Match Checker", "Resume Builder and Resume Templates", "Job Finder for many countries", "Naukri Profile Builder", "AI Interview Studio"] },
    steps: ["Create a free account.", "Upload your resume.", "Use any tool from the dashboard.", "Buy credits only if you want premium features."],
    faqs: [
      ["Do I need a subscription?", "No. Credits are bought once, last 365 days and come back automatically if an AI job fails."],
      ["Can ResumeNova AI apply to jobs for me?", "No. We link to the employer's own application page and never apply on your behalf or log in to your accounts."],
      ["Which countries are supported?", "Choose your country at the top right to see local prices and local job listings. Prices are shown in your currency."],
    ],
    related: ["ats-resume-checker", "job-description-resume-match", "ai-mock-interview"],
  },
  {
    slug: "ai-mock-interview",
    nav: "AI Mock Interview",
    title: "AI Mock Interview - Practice Out Loud | ResumeNova AI",
    description: "Practise a realistic mock interview. The AI interviewer asks questions out loud, you answer by voice, and get a score and feedback on every answer.",
    h1: "AI Mock Interview With a Voice Interviewer",
    intro: "A real interview is spoken, so your practice should be too. In ResumeNova AI the AI interviewer reads each question aloud, you answer with your own voice, and you get a score and clear feedback straight away.",
    sections: [
      { h2: "Hear the question, speak your answer", body: "Start a timed mock interview and the interviewer welcomes you and asks the first question in a natural English voice. Press Answer by voice, speak as you would in the room, and your words are written down so you can check and edit them before you submit." },
      { h2: "Questions from your own resume", body: "The questions are written from your resume, a job description or the interview type you choose, such as technical, project, scenario, coding or behavioral. For jobs outside tech, the questions follow that job's own knowledge, such as banking." },
      { h2: "Feedback after every answer", body: "Each answer gets a score out of 10, what worked, how to improve, the points you missed and a stronger sample answer built only from your own facts. The interviewer reads your score and a follow-up question aloud. When time is up you get a full report with a study plan." },
    ],
    bullets: { h2: "What is included", items: ["A countdown timer and one question at a time", "Six interviewer voices, with replay for any question", "Answer by voice or type, whichever you prefer", "A final report with average score, categories and focus areas", "History of past interviews and a progress view"] },
    steps: ["Create a free account and open the AI Interview Studio.", "Choose AI Mock Interview and your resume.", "Allow the microphone, listen to the question and answer out loud.", "Read your feedback and review the final report."],
    faqs: [
      ["Do I need a microphone?", "A microphone lets you answer by voice. If you prefer, or your device has none, you can type your answers and still get the same feedback."],
      ["Which languages are supported?", "The interviewer voice and the spoken answers are in English."],
      ["Is the mock interview free?", "Voice mock interviews use credits. The AI Interview Studio also has a free basic resume-based practice, and every account can try the tools before buying."],
    ],
    related: ["ai-interview-preparation", "interview-questions-generator", "ai-career-tools"],
  },
  {
    slug: "job-description-resume-match",
    nav: "Job Description Resume Match",
    title: "Resume vs Job Description Match Checker | ResumeNova AI",
    description: "Paste a job description and compare it with your resume. See which required skills you show evidence for, what is missing and how to close the gap.",
    h1: "Resume and Job Description Match Checker",
    intro: "Recruiters and applicant tracking systems look for the skills named in the job posting. The Job Match Checker in ResumeNova AI compares your resume with a job description and shows which requirements you cover and which you do not.",
    sections: [
      { h2: "Evidence, not guesses", body: "A skill only counts when your resume actually shows it, for example in a project, a job title or your skills list. The match score comes from that evidence, so it points to real gaps rather than keyword tricks." },
      { h2: "See the gaps", body: "You get the required and preferred skills found in the job description, the ones your resume proves, the ones it does not, and plain suggestions for wording that fits your real experience." },
      { h2: "Then improve and re-check", body: "Take the suggestions into the Resume Improver or the AI Resume Builder, then check again. Every change stays honest: we never invent experience you do not have." },
    ],
    bullets: { h2: "What you get", items: ["A match score for one resume and one job", "Required and preferred skills, split into found and missing", "Suggestions for relevant wording and projects", "A link to apply the fixes in the Resume Improver"] },
    steps: ["Upload your resume.", "Paste the job description.", "Read the match and the missing skills.", "Improve your resume and check again."],
    faqs: [
      ["Does it work for any job?", "Yes. It reads whatever job description you paste, including roles outside technology."],
      ["Will it add skills I do not have?", "No. It only suggests wording for experience your resume already supports, and it flags skills you would need to learn."],
      ["Is the match score an official ATS score?", "No. It is an estimate based on the job description you provide. Different employers use different systems."],
    ],
    related: ["ats-resume-checker", "resume-optimization", "ai-resume-builder"],
  },];

export const pageBySlug = (slug: string) => PAGES.find((p) => p.slug === slug);
export const pageUrl = (slug: string) => abs(`/${slug}/`);
