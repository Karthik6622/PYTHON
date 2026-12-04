# Karthik R · Portfolio

Live: https://karthik-r-portfolio.pages.dev (Cloudflare Pages, no host badge)

A hand-built static portfolio: plain HTML, CSS and vanilla JavaScript. No framework, no build step.

```
index.html        page content (hero, about, skills, experience, projects, education, contact)
css/style.css     design system, layout, animations, responsive rules
js/main.js        typing effect, scroll reveal, counters, skill tabs, 3D tilt, neural-network canvas, contact form
assets/img/       portrait and project screenshots (WebP)
assets/docs/      resume PDF
netlify.toml      Netlify publish settings and security/caching headers
```

## Run locally

```powershell
python -m http.server 8000
```

Open http://localhost:8000.

## Deploy to Netlify

```powershell
netlify deploy --prod --dir . --no-build
```

## Edit the content

- Text, links and projects: `index.html`
- Skill groups: the `skills` object at the top of the skills section in `js/main.js`
- Colors: the `:root` variables at the top of `css/style.css`
- Resume: replace `assets/docs/Karthik_R_Resume.pdf`
