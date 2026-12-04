(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var fine = matchMedia('(hover:hover) and (pointer:fine)').matches;
  var EMAIL = 'karthikmca6622' + '@' + 'gmail.com';
  var clamp = function (v, a, b) { return Math.min(b, Math.max(a, v)); };

  // Email is assembled here so the address is not sitting in the page as plain text for scrapers.
  $$('a[href^="mailto:"]').forEach(function (a) { a.href = 'mailto:' + EMAIL; });
  $('#megaMail').textContent = EMAIL;
  $('#year').textContent = new Date().getFullYear();

  /* ---------- split name into letters ---------- */
  $$('[data-split]').forEach(function (el, row) {
    var out = '', i = row * 7;
    Array.prototype.forEach.call(el.childNodes, function (n) {
      if (n.nodeType === 3) n.textContent.split('').forEach(function (c) { out += '<span class="ch" style="--i:' + (i++) + '">' + c + '</span>'; });
      else out += '<span class="ch" style="--i:' + (i++) + '">' + n.outerHTML + '</span>';
    });
    el.innerHTML = out;
  });

  /* ---------- counters ---------- */
  function count(el) {
    var end = +el.dataset.count, suf = el.dataset.suffix || '', t0 = performance.now(), d = 1500;
    if (reduce) { el.textContent = end + suf; return; }
    (function step(t) {
      var p = Math.min((t - t0) / d, 1), v = Math.round(end * (1 - Math.pow(1 - p, 4)));
      el.textContent = v + suf; if (p < 1) requestAnimationFrame(step);
    })(t0);
  }

  /* ---------- preloader ---------- */
  var pre = $('#pre'), started = false;
  function start() {
    if (started) return; started = true;
    document.body.classList.remove('noscroll');
    pre.classList.add('done');
    setTimeout(function () { document.body.classList.add('go'); $$('.hero-stats [data-count]').forEach(count); }, reduce ? 0 : 650);
    setTimeout(function () { pre.style.display = 'none'; }, 1400);
  }
  if (reduce) { start(); } else {
    document.body.classList.add('noscroll');
    var t0 = performance.now(), dur = 1500, n = $('#preN'), bar = $('#preBar');
    (function tick(t) {
      var p = clamp((t - t0) / dur, 0, 1), e = 1 - Math.pow(1 - p, 3), v = Math.round(e * 100);
      n.textContent = ('00' + v).slice(-3); bar.style.width = v + '%';
      if (p < 1) requestAnimationFrame(tick); else setTimeout(start, 250);
    })(t0);
    setTimeout(start, 5000);
  }

  /* ---------- nav ---------- */
  var nav = $('#nav'), bar2 = $('#progress'), links = $$('#menu a'), burger = $('#burger'), menu = $('#menu');
  var secs = links.map(function (a) { return $(a.getAttribute('href')); });
  function onScroll() {
    var y = scrollY, h = document.documentElement.scrollHeight - innerHeight;
    bar2.style.width = (h > 0 ? y / h * 100 : 0) + '%';
    nav.classList.toggle('scrolled', y > 24);
    var cur = -1;
    secs.forEach(function (s, i) { if (s && s.getBoundingClientRect().top < innerHeight * 0.45) cur = i; });
    links.forEach(function (a, i) { a.classList.toggle('on', i === cur); });
    showcase();
  }
  burger.addEventListener('click', function () { var o = menu.classList.toggle('open'); burger.setAttribute('aria-expanded', o); });
  links.forEach(function (a) { a.addEventListener('click', function () { menu.classList.remove('open'); burger.setAttribute('aria-expanded', false); }); });

  /* ---------- typed roles ---------- */
  var roles = ['agentic_ai_engineer()', 'qa_automation_engineer()', 'playwright_typescript_specialist()', 'multi_agent_workflow_builder()', 'creator_of_4_live_ai_apps()'];
  var typed = $('#typed'), ri = 0, ci = 0, del = false;
  if (reduce) { typed.textContent = roles[0]; } else {
    (function tick() {
      var w = roles[ri]; typed.textContent = w.slice(0, ci);
      if (!del && ci === w.length) { del = true; return setTimeout(tick, 1600); }
      if (del && ci === 0) { del = false; ri = (ri + 1) % roles.length; return setTimeout(tick, 300); }
      ci += del ? -1 : 1; setTimeout(tick, del ? 22 : 55);
    })();
  }

  /* ---------- reveal ---------- */
  var io = new IntersectionObserver(function (es) {
    es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
  }, { threshold: 0.12, rootMargin: '0px 0px -4% 0px' });
  $$('.reveal').forEach(function (el, i) { el.style.transitionDelay = (i % 3) * 80 + 'ms'; io.observe(el); });

  /* ---------- skills ---------- */
  var skills = [
    ['⚙', 'Test Automation', ['Playwright (TypeScript)', 'Selenium WebDriver (Python)', 'Pytest', 'Page Object Model', 'Behave BDD', 'PyAutoGUI']],
    ['✦', 'Agentic AI & Orchestration', ['Python', 'AAVA agents & workflows', 'CrewAI', 'AI Agents', 'Multi-Agent Workflows', 'Workflow Orchestration', 'Knowledge Base', 'RAG Systems', 'LLM Integration', 'Guardrails']],
    ['◈', 'LLMs & Models', ['Multiple LLMs', 'NVIDIA Nemotron', 'Model Selection', 'temperature / top-p / max tokens', 'Prompt Engineering', 'AI Image-Generation Models']],
    ['⌘', 'AI-Assisted Testing', ['GitHub Copilot (VS Code)', 'LLM test case generation', 'LLM scenario generation', 'LLM script generation', 'AI-assisted debugging', 'AI code review']],
    ['▣', 'Adobe & CMS', ['Adobe Experience Manager (AEM)', 'Adobe Target (personalization testing)']],
    ['✓', 'Testing & Test Management', ['Manual & Functional', 'Regression', 'Sanity', 'System & Integration', 'Test Case Design', 'Defect Lifecycle', 'Jira', 'Xray', 'Redmine']],
    ['☁', 'API, Cloud & Integration', ['Postman', 'REST APIs', 'Requests (Python)', 'GitHub REST API', 'Azure Blob Storage', 'AWS S3']],
    ['⌨', 'Languages & Tools', ['TypeScript', 'Python', 'SQL', 'VS Code', 'PyCharm', 'GitHub', 'SQLite', 'PuTTY', 'WinSCP']],
    ['↻', 'Methodologies', ['Agile / Scrum', 'SDLC', 'STLC', 'BDD', 'TDD']]
  ];
  var grid = $('#sgrid');
  skills.forEach(function (s) {
    var d = document.createElement('article'); d.className = 'sk spot reveal';
    var h = document.createElement('header'), ic = document.createElement('span'), t = document.createElement('h3'), cs = document.createElement('div');
    ic.className = 'ic'; ic.textContent = s[0]; t.textContent = s[1]; cs.className = 'chips';
    s[2].forEach(function (c) { var x = document.createElement('span'); x.textContent = c; cs.appendChild(x); });
    h.appendChild(ic); h.appendChild(t); d.appendChild(h); d.appendChild(cs); grid.appendChild(d); io.observe(d);
  });

  /* ---------- spotlight on cards ---------- */
  addEventListener('mousemove', function (e) {
    var c = e.target.closest && e.target.closest('.spot');
    if (!c) return;
    var r = c.getBoundingClientRect(); c.style.setProperty('--x', e.clientX - r.left + 'px'); c.style.setProperty('--y', e.clientY - r.top + 'px');
  }, { passive: true });

  /* ---------- custom cursor + magnetic buttons + hero parallax ---------- */
  var hero = $('#home');
  if (fine && !reduce) {
    document.documentElement.classList.add('has-cursor');
    var dot = $('#curDot'), ring = $('#curRing'), txt = $('#curTxt'), mx = innerWidth / 2, my = innerHeight / 2, rx = mx, ry = my;
    addEventListener('mousemove', function (e) {
      mx = e.clientX; my = e.clientY; dot.style.transform = 'translate(' + mx + 'px,' + my + 'px)';
      hero.style.setProperty('--mx', ((e.clientX / innerWidth - .5) * 50).toFixed(1));
      hero.style.setProperty('--my', ((e.clientY / innerHeight - .5) * 40).toFixed(1));
    }, { passive: true });
    (function loop() { rx += (mx - rx) * .16; ry += (my - ry) * .16; ring.style.transform = 'translate(' + rx + 'px,' + ry + 'px)'; requestAnimationFrame(loop); })();
    document.addEventListener('mouseover', function (e) {
      var t = e.target.closest ? e.target.closest('[data-cur],a,button,input,textarea') : null;
      ring.classList.remove('big', 'link');
      if (!t) return;
      if (t.dataset && t.dataset.cur && t.dataset.cur.length > 2) { txt.textContent = t.dataset.cur; ring.classList.add('big'); } else ring.classList.add('link');
    });
    $$('.mag').forEach(function (el) {
      el.addEventListener('mousemove', function (e) {
        var r = el.getBoundingClientRect(), x = e.clientX - (r.left + r.width / 2), y = e.clientY - (r.top + r.height / 2);
        el.style.transform = 'translate(' + x * .28 + 'px,' + y * .38 + 'px)';
      });
      el.addEventListener('mouseleave', function () { el.style.transform = ''; });
    });
  }

  /* ---------- pinned horizontal project showcase ---------- */
  var sc = $('#projects'), track = $('#htrack'), hb = $('#hbar'), dist = 0, stacked = false;
  function layout() {
    stacked = reduce || innerWidth < 900 || innerHeight < 520;
    sc.classList.toggle('stack', stacked);
    track.style.transform = '';
    if (stacked) { sc.style.height = ''; return; }
    dist = Math.max(0, track.scrollWidth - innerWidth);
    sc.style.height = (dist + innerHeight) + 'px';
  }
  function showcase() {
    if (stacked) return;
    var r = sc.getBoundingClientRect(), p = clamp(-r.top / Math.max(1, sc.offsetHeight - innerHeight), 0, 1);
    track.style.transform = 'translate3d(' + (-p * dist) + 'px,0,0)'; hb.style.width = p * 100 + '%';
  }
  addEventListener('resize', function () { layout(); showcase(); });
  addEventListener('load', function () { layout(); showcase(); });
  layout();
  addEventListener('scroll', onScroll, { passive: true }); onScroll();

  /* ---------- agent swarm background ---------- */
  var cv = $('#swarm'), ctx = cv.getContext('2d'), pts = [], W, H, m = { x: -999, y: -999 }, cols = ['210,255,58', '45,255,180', '255,46,136'];
  function size() {
    var dpr = Math.min(devicePixelRatio || 1, 2); W = innerWidth; H = innerHeight;
    cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var n = Math.min(80, Math.round(W * H / 20000)); pts = [];
    for (var i = 0; i < n; i++) pts.push({ x: Math.random() * W, y: Math.random() * H, vx: (Math.random() - .5) * .35, vy: (Math.random() - .5) * .35, c: cols[i % 7 === 0 ? 2 : i % 3 === 0 ? 1 : 0], r: Math.random() * 1.6 + .8 });
  }
  function draw() {
    ctx.clearRect(0, 0, W, H);
    for (var i = 0; i < pts.length; i++) {
      var p = pts[i];
      var dx0 = m.x - p.x, dy0 = m.y - p.y, d0 = dx0 * dx0 + dy0 * dy0;
      if (d0 < 40000) { p.vx += dx0 * 0.000012; p.vy += dy0 * 0.000012; }
      p.vx *= .995; p.vy *= .995; p.x += p.vx; p.y += p.vy;
      if (p.x < 0 || p.x > W) p.vx *= -1; if (p.y < 0 || p.y > H) p.vy *= -1;
      ctx.fillStyle = 'rgba(' + p.c + ',.85)'; ctx.shadowColor = 'rgba(' + p.c + ',.9)'; ctx.shadowBlur = 8;
      ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283); ctx.fill(); ctx.shadowBlur = 0;
      for (var j = i + 1; j < pts.length; j++) {
        var q = pts[j], dx = p.x - q.x, dy = p.y - q.y, d = dx * dx + dy * dy;
        if (d < 19000) { ctx.strokeStyle = 'rgba(' + p.c + ',' + (0.22 * (1 - d / 19000)) + ')'; ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke(); }
      }
      if (d0 < 30000) { ctx.strokeStyle = 'rgba(255,46,136,' + (0.5 * (1 - d0 / 30000)) + ')'; ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(m.x, m.y); ctx.stroke(); }
    }
    requestAnimationFrame(draw);
  }
  size(); addEventListener('resize', size);
  addEventListener('mousemove', function (e) { m.x = e.clientX; m.y = e.clientY; }, { passive: true });
  if (!reduce) draw();

  /* ---------- contact form: opens the visitor's email app, addressed to me ---------- */
  var form = $('#form'), note = $('#note');
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var f = new FormData(form), ok = true;
    ['name', 'email', 'message'].forEach(function (k) {
      var el = form.elements[k], v = (f.get(k) || '').trim(), bad = !v || (k === 'email' && !/^\S+@\S+\.\S+$/.test(v));
      el.classList.toggle('invalid', bad); if (bad) ok = false;
    });
    if (!ok) { note.textContent = 'Please fill in your name, a valid email and a message.'; return; }
    var body = f.get('message') + '\n\n— ' + f.get('name') + (f.get('company') ? ' (' + f.get('company') + ')' : '') + '\n' + f.get('email');
    location.href = 'mailto:' + EMAIL + '?subject=' + encodeURIComponent('Portfolio enquiry from ' + f.get('name')) + '&body=' + encodeURIComponent(body);
    note.textContent = 'Opening your email app…';
  });
})();
