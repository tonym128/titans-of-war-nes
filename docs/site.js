// Titans of War site: arsenal viewer, champion cards, reveals, counters.
(() => {
  const WEAPONS = [
    // name, damage, travel frames, cooldown frames, blurb, first arena
    ["Sword", 34, 0, 22, "Cuts down charging champions and parries shots mid-swing.", "Tomb"],
    ["Axe", 24, 14, 30, "Thrown end over end. Slow, heavy, and it arcs.", "Tomb"],
    ["Catty", 7, 9, 12, "A slingshot of stones. Fast and forgiving, with a wide spread.", "Tomb"],
    ["Bow", 18, 11, 26, "Patient and precise. Lead your target.", "Tomb"],
    ["Handgun", 9, 4, 10, "A reliable sidearm with a quick follow-up shot.", "Desert"],
    ["Revolver", 20, 4, 24, "Six heavy rounds. Line up the head.", "Desert"],
    ["Gatling", 4, 3, 3, "Hold A and hose the cover down. Wild spread.", "Spine"],
    ["Laser", 13, 1, 14, "Unbar tech. Instant and dead straight.", "Spine"],
  ];
  const CHAMPS = [
    ["Korr Vex", "Grave-Breaker", "Durgal", "Axe", "Tomb of Kings", 90, "Your bones will line this tomb."],
    ["Sila Thrae", "Silent Arrow", "Myrr", "Bow", "Tomb of Kings", 100, "You will never see the arrow."],
    ["Obran", "Bound Blade", "Kesh-Tor", "Sword", "Tomb of Kings", 120, "My chains broke. Yours will too."],
    ["Zahira", "Dune Viper", "Sarn Dunes", "Catty", "Glass Desert", 110, "The sand remembers every fool."],
    ["Moghul Rust", "The Iron Gut", "Feral Moon", "Revolver", "Glass Desert", 140, "Six shots. One for each of you."],
    ["Voss", "The Cold Star", "Halcyon", "Handgun", "Glass Desert", 140, "Cold star. Cold steel. Cold grave."],
    ["Grexx", "The Mountain", "Bor-Maal", "Gatling", "Spine of the World", 200, "I am the mountain. Climb me."],
    ["Nyxara", "The Starless", "The Void Reach", "Laser", "Spine of the World", 170, "The void has already taken you."],
    ["Brutus Karg", "The Red Ruin", "Ostrakon", "Axe", "Spine of the World", 300, "Ostrakon burned for me. So will you."],
    ["Khal-Zur", "Last Sovereign", "Unabarii", "Laser", "Spine of the World", 320, "I won the last ladder. Kneel."],
  ];

  // ---- arsenal ----
  const list = document.getElementById("weapons");
  const frame = document.getElementById("varro-frame");
  const cap = document.getElementById("varro-cap");
  const maxDps = Math.max(...WEAPONS.map(w => w[1] * 60 / w[3]));
  let timer = null;
  function pick(i, btn) {
    list.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
    clearInterval(timer);
    let fire = false;
    const show = () => {
      const f = 7 + i * 2 + (fire ? 1 : 0);
      frame.src = `anim/varro_${f}.png`;
      frame.alt = `Varro ${fire ? "firing" : "aiming"} the ${WEAPONS[i][0].toLowerCase()}`;
      cap.textContent = `${WEAPONS[i][0].toUpperCase()}: ${fire ? "fire!" : "aim"}`;
      fire = !fire;
    };
    show();
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) timer = setInterval(show, 650);
  }
  WEAPONS.forEach((w, i) => {
    const [name, dmg, travel, cool, blurb, arena] = w;
    const dps = dmg * 60 / cool;
    const speed = travel === 0 ? 1 : 1 / travel;
    const li = document.createElement("li");
    li.innerHTML = `<button type="button" aria-pressed="false">
      <span class="wname">${name}</span><span class="warena">${arena}</span>
      <span class="wblurb">${blurb}</span>
      <span class="bars">
        <span class="bar"><i>Hit</i><s style="--v:${dmg / 34}"></s><em>${dmg}</em></span>
        <span class="bar"><i>Rate</i><s style="--v:${(3 / cool) ** 0.5}"></s><em>${(60 / cool).toFixed(1)}/s</em></span>
        <span class="bar"><i>DPS</i><s style="--v:${dps / maxDps}"></s><em>${Math.round(dps)}</em></span>
        <span class="bar"><i>Speed</i><s style="--v:${speed}"></s><em>${travel === 0 ? "melee" : travel === 1 ? "instant" : travel + "f"}</em></span>
      </span></button>`;
    const btn = li.querySelector("button");
    btn.addEventListener("click", () => pick(i, btn));
    list.appendChild(li);
  });
  pick(3, list.querySelectorAll("button")[3]);

  // ---- champion cards ----
  const cards = document.getElementById("cards");
  const maxHp = 320;
  CHAMPS.forEach((c, i) => {
    const [name, title, home, weapon, arena, hp, quote] = c;
    const el = document.createElement("article");
    el.className = "card reveal";
    el.tabIndex = 0;
    el.style.setProperty("--i", i);
    el.innerHTML = `
      <div class="rank">${String(i + 1).padStart(2, "0")}</div>
      <div class="face"><img src="anim/champ${i}.gif" width="120" height="240" alt="${name} cycling through cover, aim, fire, run and melee poses" loading="lazy"></div>
      <div class="meta">
        <h3>${name}</h3><p class="title">${title}</p>
        <dl><dt>World</dt><dd>${home}</dd><dt>Weapon</dt><dd>${weapon}</dd><dt>Arena</dt><dd>${arena}</dd></dl>
        <div class="hp" aria-label="Health ${hp}"><s style="--v:${hp / maxHp}"></s><em>${hp} HP</em></div>
      </div>
      <blockquote>&ldquo;${quote}&rdquo;</blockquote>`;
    el.addEventListener("click", () => el.classList.toggle("flip"));
    el.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); el.classList.toggle("flip"); } });
    cards.appendChild(el);
  });

  // ---- reveal on scroll ----
  const io = new IntersectionObserver(es => es.forEach(e => {
    if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
  }), { rootMargin: "0px 0px -8% 0px" });
  document.querySelectorAll(".reveal").forEach(el => io.observe(el));

  // ---- counters ----
  const fmt = n => n.toLocaleString("en-US");
  const co = new IntersectionObserver(es => es.forEach(e => {
    if (!e.isIntersecting) return;
    co.unobserve(e.target);
    const end = +e.target.dataset.count, plus = e.target.textContent.endsWith("+") ? "+" : "";
    if (end <= 1 || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const t0 = performance.now();
    const step = t => {
      const k = Math.min(1, (t - t0) / 1200), v = Math.round(end * (1 - (1 - k) ** 3));
      e.target.textContent = fmt(v) + (k === 1 ? plus : "");
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }), { threshold: 0.6 });
  document.querySelectorAll("[data-count]").forEach(el => co.observe(el));

  // ---- only one video with sound at a time ----
  document.querySelectorAll("video[controls]").forEach(v => v.addEventListener("play", () => {
    document.querySelectorAll("video[controls]").forEach(o => { if (o !== v) o.pause(); });
  }));
})();

// ---- in-browser emulator: load EmulatorJS only when asked ----
(() => {
  const start = document.getElementById("emu-start");
  if (!start) return;
  start.addEventListener("click", () => {
    const f = document.createElement("iframe");
    f.src = "play.html";
    f.title = "Titans of War running in an NES emulator";
    f.allow = "autoplay; fullscreen; gamepad";
    f.allowFullscreen = true;
    start.replaceWith(f);
    document.querySelectorAll("video").forEach(v => { if (v.controls) v.pause(); });
    f.addEventListener("load", () => f.focus({ preventScroll: true }));
  });
})();
