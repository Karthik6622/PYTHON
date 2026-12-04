(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var fine = matchMedia('(hover:hover) and (pointer:fine)').matches;
  var EMAIL = 'karthikmca6622' + '@' + 'gmail.com';
  var clamp = function (v, a, b) { return Math.min(b, Math.max(a, v)); };
  var COLS = ['210,255,58', '45,255,180', '255,46,136', '126,232,255'];

  // The address is assembled here so it is not sitting in the page as plain text for scrapers.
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

  /* ---------- story text into words (filled as you scroll) ---------- */
  var words = [];
  $$('.story p').forEach(function (p) {
    var parts = p.textContent.split(/(\s+)/), frag = document.createDocumentFragment();
    parts.forEach(function (t) {
      if (!t) return;
      if (/^\s+$/.test(t)) { frag.appendChild(document.createTextNode(' ')); return; }
      var s = document.createElement('span'); s.className = 'w'; s.textContent = t; frag.appendChild(s); words.push(s);
    });
    p.textContent = ''; p.appendChild(frag);
  });
  var litCount = -1;
  function fillWords() {
    if (!words.length) return;
    var r = $('.story').getBoundingClientRect();
    var p = clamp((innerHeight * 0.88 - r.top) / (r.height + innerHeight * 0.42), 0, 1);
    var n = Math.ceil(p * words.length * 1.04);
    if (n === litCount) return; litCount = n;
    words.forEach(function (w, i) { w.classList.toggle('lit', i < n); });
  }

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
    var t0 = performance.now(), dur = 1500, nEl = $('#preN'), pBar = $('#preBar');
    (function tick(t) {
      var p = clamp((t - t0) / dur, 0, 1), e = 1 - Math.pow(1 - p, 3), v = Math.round(e * 100);
      nEl.textContent = ('00' + v).slice(-3); pBar.style.width = v + '%';
      if (p < 1) requestAnimationFrame(tick); else setTimeout(start, 250);
    })(t0);
    setTimeout(start, 5000);
  }

  /* ---------- text scramble (eyebrows) ---------- */
  var GL = '▒░#@%&*+=<>/\\';
  function scramble(el) {
    if (reduce || el.dataset.done) return; el.dataset.done = 1;
    var txt = el.textContent, len = txt.length, f = 0, total = 26;
    (function step() {
      var out = '';
      for (var i = 0; i < len; i++) out += (txt[i] === ' ' || i < f / total * len) ? txt[i] : GL[Math.floor(Math.random() * GL.length)];
      el.textContent = out;
      if (++f <= total) setTimeout(step, 34); else el.textContent = txt;
    })();
  }

  /* ---------- reveal ---------- */
  var io = new IntersectionObserver(function (es) {
    es.forEach(function (e) {
      if (!e.isIntersecting) return;
      e.target.classList.add('in'); io.unobserve(e.target);
      if (e.target.classList.contains('shead')) scramble($('.eyebrow', e.target));
    });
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
    s[2].forEach(function (c, i) { var x = document.createElement('span'); x.textContent = c; x.style.setProperty('--d', i); cs.appendChild(x); });
    h.appendChild(ic); h.appendChild(t); d.appendChild(h); d.appendChild(cs); grid.appendChild(d); io.observe(d);
  });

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

  /* ---------- carousels (phones): experience cards + projects ---------- */
  function carousel(trackEl, itemSel, dotsEl) {
    var items = $$(itemSel, trackEl), dots = [];
    if (dotsEl) {
      dotsEl.innerHTML = '';
      items.forEach(function (it) {
        var d = document.createElement('i');
        d.addEventListener('click', function () { it.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' }); });
        dotsEl.appendChild(d); dots.push(d);
      });
    }
    var queued = false;
    function update() {
      queued = false;
      var tr = trackEl.getBoundingClientRect(), cx = tr.left + tr.width / 2, best = 0, bd = 1e9;
      items.forEach(function (it, i) {
        var r = it.getBoundingClientRect(), mid = r.left + r.width / 2, d = Math.abs(mid - cx);
        it.style.setProperty('--px', ((mid - cx) / r.width).toFixed(3));
        if (d < bd) { bd = d; best = i; }
      });
      items.forEach(function (it, i) { it.classList.toggle('act', i === best); });
      dots.forEach(function (d, i) { d.classList.toggle('on', i === best); });
    }
    trackEl.addEventListener('scroll', function () { if (!queued) { queued = true; requestAnimationFrame(update); } }, { passive: true });
    update();
    return update;
  }
  var upd1 = carousel($('.pcs'), '.pc', $('[data-for="pcs"]'));
  var upd2 = carousel($('#htrack'), '.panel', $('#pdots'));
  var hint = $('.swhint');
  $('#htrack').addEventListener('scroll', function () { if (this.scrollLeft > 24 && hint) hint.classList.add('gone'); }, { passive: true });

  /* ---------- pinned horizontal showcase (desktop / tablet) ---------- */
  var sc = $('#projects'), track = $('#htrack'), hb = $('#hbar'), dist = 0, swipeMode = false;
  function layout() {
    swipeMode = innerWidth < 900;
    sc.classList.toggle('swipe', swipeMode);
    track.style.transform = '';
    if (swipeMode) { sc.style.height = ''; } else { dist = Math.max(0, track.scrollWidth - innerWidth); sc.style.height = (dist + innerHeight) + 'px'; }
    upd1(); upd2();
  }
  function showcase() {
    if (swipeMode) return;
    var r = sc.getBoundingClientRect(), p = clamp(-r.top / Math.max(1, sc.offsetHeight - innerHeight), 0, 1);
    track.style.transform = 'translate3d(' + (-p * dist) + 'px,0,0)'; hb.style.width = p * 100 + '%';
  }

  /* ---------- scroll engine ---------- */
  var hero = $('#home'), nav = $('#nav'), prog = $('#progress'), flow = $('.flow'), dock = $('#dock');
  var dockLinks = $$('#dock a'), menuLinks = $$('#menu a');
  var ids = ['home', 'about', 'pipeline', 'skills', 'experience', 'projects', 'education', 'contact'];
  var secEls = ids.map(function (id) { return document.getElementById(id); });
  var dockMap = { home: 0, about: 1, pipeline: 1, skills: 1, experience: 2, education: 2, projects: 3, contact: 4 };
  var moods = {
    home: ['#7a3cff', '#ff2e88', '#d2ff3a'], about: ['#3c6bff', '#7a3cff', '#2dffb4'], pipeline: ['#00d4a8', '#3c6bff', '#d2ff3a'],
    skills: ['#ff2e88', '#7a3cff', '#ffb02e'], experience: ['#ffb02e', '#ff2e88', '#7a3cff'], projects: ['#2dffb4', '#7a3cff', '#ff2e88'],
    education: ['#7a3cff', '#d2ff3a', '#ff2e88'], contact: ['#d2ff3a', '#ff2e88', '#7a3cff']
  };
  var curId = '', scheduled = false;
  function onScroll() {
    scheduled = false;
    var y = scrollY, h = document.documentElement.scrollHeight - innerHeight;
    prog.style.width = (h > 0 ? y / h * 100 : 0) + '%';
    nav.classList.toggle('scrolled', y > 24);
    if (y < innerHeight * 1.3) hero.style.setProperty('--hp', clamp(y / (innerHeight * 0.9), 0, 1).toFixed(3));
    var cur = 0;
    secEls.forEach(function (s, i) { if (s && s.getBoundingClientRect().top < innerHeight * 0.5) cur = i; });
    var id = ids[cur];
    if (id !== curId) {
      curId = id;
      var mo = moods[id]; document.body.style.setProperty('--m1', mo[0]); document.body.style.setProperty('--m2', mo[1]); document.body.style.setProperty('--m3', mo[2]);
      var di = dockMap[id]; dock.style.setProperty('--di', di);
      dockLinks.forEach(function (a, i) { a.classList.toggle('on', i === di); });
      menuLinks.forEach(function (a) { a.classList.toggle('on', a.getAttribute('href') === '#' + id); });
    }
    fillWords(); showcase();
    var fr = flow.getBoundingClientRect(); flow.style.setProperty('--fp', clamp((innerHeight * 0.68 - fr.top) / fr.height, 0, 1).toFixed(3));
  }
  function schedule() { if (!scheduled) { scheduled = true; requestAnimationFrame(onScroll); } }
  addEventListener('scroll', schedule, { passive: true });
  addEventListener('resize', function () { layout(); schedule(); });
  addEventListener('load', function () { layout(); schedule(); });
  layout(); onScroll();

  // dock: haptic tick on phones
  dockLinks.forEach(function (a) { a.addEventListener('click', function () { if (navigator.vibrate) navigator.vibrate(8); }); });

  /* ---------- marquee reacts to scroll speed ---------- */
  var mq = $('.mq'), anims = [], lastY = scrollY, vel = 0, rate = 1;
  if (!reduce) {
    (function loop() {
      var y = scrollY, v = y - lastY; lastY = y;
      vel += (v - vel) * 0.12;
      if (!anims.length) anims = $$('.track', mq).map(function (t) { return t.getAnimations()[0]; }).filter(Boolean);
      var target = 1 + clamp(Math.abs(vel) * 0.5, 0, 8);
      rate += (target - rate) * 0.1;
      anims.forEach(function (a) { a.playbackRate = rate; });
      mq.style.setProperty('--sk', clamp(vel * -0.3, -8, 8).toFixed(2) + 'deg');
      requestAnimationFrame(loop);
    })();
  }

  /* ---------- spotlight on cards (mouse + touch) ---------- */
  function spot(e, x, y) {
    var c = e.target.closest && e.target.closest('.spot'); if (!c) return null;
    var r = c.getBoundingClientRect(); c.style.setProperty('--x', x - r.left + 'px'); c.style.setProperty('--y', y - r.top + 'px'); return c;
  }
  addEventListener('mousemove', function (e) { spot(e, e.clientX, e.clientY); }, { passive: true });
  var hotT;
  function touchSpot(e) {
    var t = e.touches[0]; if (!t) return;
    var c = spot(e, t.clientX, t.clientY);
    if (c) { c.classList.add('hot'); clearTimeout(hotT); hotT = setTimeout(function () { $$('.spot.hot').forEach(function (x) { x.classList.remove('hot'); }); }, 900); }
  }
  addEventListener('touchstart', touchSpot, { passive: true });
  addEventListener('touchmove', touchSpot, { passive: true });

  /* ---------- effects canvas: tap sparks, ripples, cursor comet trail ---------- */
  var fx = $('#fx'), fc = fx.getContext('2d'), sparks = [], rings = [], trail = [], fxOn = false, FW, FH;
  function fxSize() { var d = Math.min(devicePixelRatio || 1, 2); FW = innerWidth; FH = innerHeight; fx.width = FW * d; fx.height = FH * d; fc.setTransform(d, 0, 0, d, 0, 0); }
  fxSize(); addEventListener('resize', fxSize);
  function fxLoop(now) {
    fc.clearRect(0, 0, FW, FH);
    if (trail.length > 1) {
      for (var i = 1; i < trail.length; i++) {
        var a = trail[i - 1], b = trail[i], age = (now - b.t) / 380;
        if (age >= 1) continue;
        fc.strokeStyle = 'rgba(210,255,58,' + (0.55 * (1 - age)) + ')'; fc.lineWidth = 3.2 * (1 - age) + .4; fc.lineCap = 'round';
        fc.shadowColor = 'rgba(210,255,58,.8)'; fc.shadowBlur = 12;
        fc.beginPath(); fc.moveTo(a.x, a.y); fc.lineTo(b.x, b.y); fc.stroke();
      }
      fc.shadowBlur = 0;
      while (trail.length && now - trail[0].t > 380) trail.shift();
    }
    for (var s = sparks.length - 1; s >= 0; s--) {
      var p = sparks[s]; p.vy += 0.09; p.vx *= 0.985; p.x += p.vx; p.y += p.vy; p.l -= 0.022;
      if (p.l <= 0) { sparks.splice(s, 1); continue; }
      fc.fillStyle = 'rgba(' + p.c + ',' + p.l + ')'; fc.shadowColor = 'rgba(' + p.c + ',1)'; fc.shadowBlur = 10;
      fc.beginPath(); fc.arc(p.x, p.y, p.r * p.l + .4, 0, 6.283); fc.fill();
    }
    fc.shadowBlur = 0;
    for (var k = rings.length - 1; k >= 0; k--) {
      var g = rings[k]; g.r += (g.max - g.r) * 0.11; g.a -= 0.026;
      if (g.a <= 0) { rings.splice(k, 1); continue; }
      fc.strokeStyle = 'rgba(210,255,58,' + g.a + ')'; fc.lineWidth = 2; fc.beginPath(); fc.arc(g.x, g.y, g.r, 0, 6.283); fc.stroke();
    }
    if (sparks.length || rings.length || trail.length) requestAnimationFrame(fxLoop); else fxOn = false;
  }
  function kick() { if (!fxOn) { fxOn = true; requestAnimationFrame(fxLoop); } }
  function burst(x, y, n, big) {
    for (var i = 0; i < n; i++) {
      var a = Math.random() * 6.283, sp = (big ? 3 : 2) + Math.random() * (big ? 6 : 4);
      sparks.push({ x: x, y: y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - 1.5, l: 1, r: 2 + Math.random() * 3, c: COLS[i % COLS.length] });
    }
    rings.push({ x: x, y: y, r: 6, max: big ? 90 : 56, a: .8 }); kick();
  }
  if (!reduce) {
    addEventListener('pointerdown', function (e) {
      if (e.target.closest && e.target.closest('input,textarea,select')) return;
      burst(e.clientX, e.clientY, 14, false);
    }, { passive: true });
    $('#photo').addEventListener('click', function (e) {
      burst(e.clientX, e.clientY, 34, true); var p = this; p.classList.remove('pop'); void p.offsetWidth; p.classList.add('pop');
      if (navigator.vibrate) navigator.vibrate(14);
    });
  }

  /* ---------- desktop only: cursor, magnet, parallax, comet trail ---------- */
  if (fine && !reduce) {
    document.documentElement.classList.add('has-cursor');
    var dot = $('#curDot'), ring = $('#curRing'), txt = $('#curTxt'), mx = innerWidth / 2, my = innerHeight / 2, rx = mx, ry = my;
    addEventListener('mousemove', function (e) {
      mx = e.clientX; my = e.clientY; dot.style.transform = 'translate(' + mx + 'px,' + my + 'px)';
      hero.style.setProperty('--mx', ((e.clientX / innerWidth - .5) * 50).toFixed(1));
      hero.style.setProperty('--my', ((e.clientY / innerHeight - .5) * 40).toFixed(1));
      trail.push({ x: e.clientX, y: e.clientY, t: performance.now() }); kick();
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
  } else if (!reduce) {
    // phones/tablets: tilt the device to nudge the hero (Android and any browser that exposes orientation)
    addEventListener('deviceorientation', function (e) {
      if (e.gamma == null || scrollY > innerHeight) return;
      hero.style.setProperty('--mx', (clamp(e.gamma, -25, 25) * 1.8).toFixed(1));
      hero.style.setProperty('--my', (clamp((e.beta || 45) - 45, -25, 25) * 1.4).toFixed(1));
    }, { passive: true });
  }

  /* ---------- agent swarm background ---------- */
  var cv = $('#swarm'), ctx = cv.getContext('2d'), pts = [], W, H, m = { x: -999, y: -999 };
  function size() {
    var dpr = Math.min(devicePixelRatio || 1, 2); W = innerWidth; H = innerHeight;
    cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var n = Math.min(W < 700 ? 42 : 80, Math.round(W * H / 20000)); pts = [];
    for (var i = 0; i < n; i++) pts.push({ x: Math.random() * W, y: Math.random() * H, vx: (Math.random() - .5) * .35, vy: (Math.random() - .5) * .35, c: COLS[i % 7 === 0 ? 2 : i % 3 === 0 ? 1 : 0], r: Math.random() * 1.6 + .8 });
  }
  function draw() {
    ctx.clearRect(0, 0, W, H);
    for (var i = 0; i < pts.length; i++) {
      var p = pts[i], dx0 = m.x - p.x, dy0 = m.y - p.y, d0 = dx0 * dx0 + dy0 * dy0;
      if (d0 < 40000) { p.vx += dx0 * 0.000012; p.vy += dy0 * 0.000012; }
      p.vx *= .995; p.vy *= .995; p.x += p.vx; p.y += p.vy;
      if (p.x < 0 || p.x > W) p.vx *= -1;
      if (p.y < 0 || p.y > H) p.vy *= -1;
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
