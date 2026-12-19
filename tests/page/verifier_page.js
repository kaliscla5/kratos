// Vérifie la page (spec § 5.7) : sert la racine du dépôt en local, ouvre chacune des 11 sections
// à 375 px de large et échoue sur une erreur JavaScript, une mention interdite, une lecture restée
// en cours ou un débordement horizontal. Enregistre une capture par section.
//
// Usage : node tests/page/verifier_page.js [dossier_des_captures]   (défaut : /tmp)

const { chromium } = require("playwright");
const { spawn } = require("child_process");
const fs = require("fs");
const net = require("net");
const path = require("path");

const RACINE = path.resolve(__dirname, "..", "..");
const SECTIONS = ["apercu", "lab", "recherche", "cartes", "strategies", "banque", "agents", "papier", "decisions", "couts", "machines"];
const INTERDITS = ["GC=F", "Yahoo", "demo-xauusd", "live/", "Salle", "salle"];
const LARGEUR = 375;

function lireAgentsJson() {
  const chemin = path.join(RACINE, "labo", "sorties", "agents.json");
  try {
    return JSON.parse(fs.readFileSync(chemin, "utf8"));
  } catch (_) {
    return null;
  }
}

function lirePapierJson() {
  const chemin = path.join(RACINE, "labo", "sorties", "papier.json");
  try {
    return JSON.parse(fs.readFileSync(chemin, "utf8"));
  } catch (_) {
    return null;
  }
}

function portLibre() {
  return new Promise((ok, ko) => {
    const s = net.createServer();
    s.once("error", ko);
    s.listen(0, "127.0.0.1", () => {
      const port = s.address().port;
      s.close(() => ok(port));
    });
  });
}

async function attendreServeur(url) {
  for (let i = 0; i < 100; i++) {
    try {
      const r = await fetch(url);
      if (r.ok) return;
    } catch (_) { /* pas encore prêt */ }
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error("serveur local injoignable : " + url);
}

function chevauche(a, b) {
  return !(a.right <= b.x || b.right <= a.x || a.bottom <= b.y || b.bottom <= a.y);
}

async function verifierOverlapLab(page, echecs, libelle) {
  const info = await page.evaluate(() => {
    function boite(el) {
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return { x: r.x, y: r.y, right: r.right, bottom: r.bottom, w: r.width, h: r.height };
    }
    return {
      legend: boite(document.getElementById("lab-legend")),
      explain: boite(document.getElementById("lab-explain")),
      tiles: boite(document.getElementById("lab-tiles")),
      chart: boite(document.querySelector("#view-lab .chart")),
      labels: boite(document.querySelector("#view-lab .plot-labels")),
      svg: boite(document.getElementById("lab-svg")),
    };
  });
  if (info.legend && info.tiles && chevauche(info.legend, info.tiles)) {
    echecs.push(libelle + " : légende equity chevauche les tuiles");
  }
  if (info.explain && info.tiles && chevauche(info.explain, info.tiles)) {
    echecs.push(libelle + " : texte explain equity chevauche les tuiles");
  }
  if (info.chart && info.tiles && info.chart.bottom > info.tiles.y + 1) {
    echecs.push(libelle + " : carte equity déborde sur les tuiles");
  }
  if (info.labels && info.svg && info.labels.bottom > info.svg.y + 1) {
    echecs.push(libelle + " : labels IS/OOS chevauchent le SVG");
  }
}

async function verifierOverlapAgents(page, echecs, libelle) {
  const info = await page.evaluate(() => {
    function boite(el) {
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const style = window.getComputedStyle(el);
      if (style.display === "none" || r.width < 1 || r.height < 1) return null;
      return { x: r.x, y: r.y, right: r.right, bottom: r.bottom, name: (el.closest(".desk")?.querySelector(".desk-float")?.textContent || "").trim() };
    }
    const space = document.querySelector("#view-agents .open-space");
    const hint = document.querySelector("#view-agents .open-hint");
    const sr = space ? space.getBoundingClientRect() : null;
    const cards = Array.from(document.querySelectorAll("#view-agents .desk-card")).map(boite).filter(Boolean);
    const desks = Array.from(document.querySelectorAll("#view-agents .desk")).map((el) => {
      const r = el.getBoundingClientRect();
      const label = el.querySelector(".desk-float");
      const lr = label ? label.getBoundingClientRect() : null;
      return {
        name: (label?.textContent || "").trim(),
        x: r.x, y: r.y, right: r.right, bottom: r.bottom,
        label: lr ? { x: lr.x, y: lr.y, right: lr.right, bottom: lr.bottom } : null,
      };
    });
    return {
      cards,
      desks,
      hint: hint ? (() => { const r = hint.getBoundingClientRect(); return { x: r.x, y: r.y, right: r.right, bottom: r.bottom }; })() : null,
      spaceTop: sr ? sr.top : 0,
    };
  });
  const cards = info.cards || [];
  for (let i = 0; i < cards.length; i++) {
    for (let j = i + 1; j < cards.length; j++) {
      if (chevauche(cards[i], cards[j])) {
        echecs.push(libelle + " : desk-cards chevauchent (" + cards[i].name + " / " + cards[j].name + ")");
      }
    }
    if (cards[i].y < info.spaceTop - 0.5) {
      echecs.push(libelle + " : desk-card clip haut (" + cards[i].name + ")");
    }
    if (info.hint && chevauche(cards[i], info.hint)) {
      echecs.push(libelle + " : desk-card masque le hint (" + cards[i].name + ")");
    }
    for (const d of info.desks) {
      if (d.name === cards[i].name) continue;
      if (d.label && chevauche(cards[i], d.label)) {
        echecs.push(libelle + " : desk-card masque label (" + cards[i].name + " → " + d.name + ")");
      }
      if (chevauche(cards[i], d)) {
        echecs.push(libelle + " : desk-card chevauche desk (" + cards[i].name + " → " + d.name + ")");
      }
    }
  }
}

async function principal() {
  const captures = process.argv[2] || "/tmp";
  fs.mkdirSync(captures, { recursive: true });
  const port = await portLibre();
  const serveur = spawn("python3", ["-m", "http.server", String(port), "--bind", "127.0.0.1"], {
    cwd: RACINE, stdio: "ignore",
  });
  const echecs = [];
  let navigateur;
  try {
    const base = "http://127.0.0.1:" + port + "/";
    await attendreServeur(base + "index.html");
    navigateur = await chromium.launch();

    // Régression overlap Lab (légende / explain vs tuiles) sur viewport bureau court.
    const pageDesk = await navigateur.newPage({ viewport: { width: 1280, height: 800 } });
    await pageDesk.route("https://api.github.com/**", (route) => route.abort());
    pageDesk.on("pageerror", (e) => echecs.push("erreur JavaScript (desk) : " + e.message));
    await pageDesk.goto(base + "index.html#lab", { waitUntil: "networkidle" });
    await pageDesk.waitForTimeout(400);
    await verifierOverlapLab(pageDesk, echecs, "lab 1280×800");
    const deskPlot = path.join(captures, "page-lab-desk.png");
    await pageDesk.locator("#view-lab .chart").screenshot({ path: deskPlot }).catch(() => {});
    console.log("capture : " + deskPlot);

    // Régression Agents : desk-cards sans chevauchement / clip (bureau ≥1101).
    await pageDesk.click('[data-nav="agents"]');
    await pageDesk.waitForTimeout(400);
    const nCards = await pageDesk.locator("#view-agents .desk-card").evaluateAll((els) =>
      els.filter((el) => {
        const s = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        return s.display !== "none" && r.width > 0 && r.height > 0;
      }).length
    );
    if (nCards !== 6) echecs.push("agents 1280×800 : " + nCards + " desk-cards visibles (attendu 6)");
    await verifierOverlapAgents(pageDesk, echecs, "agents 1280×800");
    const agentsShot = path.join(captures, "page-agents-desk.png");
    await pageDesk.locator("#view-agents .open-space").screenshot({ path: agentsShot }).catch(() => {});
    console.log("capture : " + agentsShot);
    await pageDesk.close();

    const page = await navigateur.newPage({ viewport: { width: LARGEUR, height: 800 } });
    // L'API GitHub n'est pas joignable depuis le test : la page doit se replier sur le chemin relatif.
    await page.route("https://api.github.com/**", (route) => route.abort());
    page.on("pageerror", (e) => echecs.push("erreur JavaScript : " + e.message));
    page.on("console", (m) => { if (m.type() === "error" && m.text().startsWith("section ")) echecs.push("erreur de rendu : " + m.text()); });
    await page.goto(base + "index.html#lab", { waitUntil: "networkidle" });
    const agentsJson = lireAgentsJson();
    const papierJson = lirePapierJson();

    for (const id of SECTIONS) {
      await page.click('[data-nav="' + id + '"]');
      await page.waitForTimeout(150);
      const vue = page.locator("#view-" + id);
      if (!(await vue.isVisible())) echecs.push(id + " : section non affichée");
      const texte = await vue.innerText();
      if (/Lecture en cours/.test(texte)) echecs.push(id + " : lecture restée en cours");
      if (id === "papier" && papierJson && papierJson.multi_paper && papierJson.multi_paper.multi) {
        if (!/Stratégies en cours/.test(texte)) {
          echecs.push("papier : bloc multi-paper « Stratégies en cours » absent");
        }
        if (!/Officielle/.test(texte)) {
          echecs.push("papier : rôle Officielle absent");
        }
        const carnets = papierJson.multi_paper.carnets || [];
        const shadows = carnets.filter((c) => c.role === "shadow");
        if (shadows.length && !/Shadow/.test(texte)) {
          echecs.push("papier : rôle Shadow absent");
        }
        for (const c of carnets) {
          if (c.id && !texte.includes(c.id)) {
            echecs.push("papier : carnet " + c.id + " absent de la vue");
          }
        }
        const cmpShadows = ((papierJson.multi_paper.comparaison || {}).shadows) || [];
        if (cmpShadows.some((s) => s.delta_vs_official_usd != null) && !/Delta vs official/.test(texte)) {
          echecs.push("papier : delta vs official absent pour les shadows");
        }
        if (papierJson.multi_paper.preuve_stats && !/Preuve stats/.test(texte)) {
          echecs.push("papier : bloc « Preuve stats » absent");
        }
        if (papierJson.multi_paper.preuve_stats && !/GO Kalis/.test(texte)) {
          echecs.push("papier : mention GO Kalis absente sur la preuve");
        }
      }
      if (id === "agents" && agentsJson && agentsJson.eclaireur) {
        if (!/Dernier run/.test(texte)) echecs.push("agents : bloc Éclaireur (dernier run) absent");
        const nouvelles = agentsJson.eclaireur.nouvelles || [];
        if (nouvelles.length) {
          for (const n of nouvelles) {
            if (n.url && !texte.includes(n.url)) {
              echecs.push("agents : URL Éclaireur absente — " + n.url);
            }
            if (!n.url && n.chemin && !texte.includes(n.chemin)) {
              echecs.push("agents : chemin Éclaireur absent — " + n.chemin);
            }
          }
        } else if (!/Rien de neuf/.test(texte)) {
          echecs.push("agents : statut « rien de neuf » attendu sans piste");
        }
      }
      if (id === "lab") {
        await verifierOverlapLab(page, echecs, "lab " + LARGEUR + "×800");
        const densite = await page.evaluate(() => {
          const tools = document.getElementById("lab-tools");
          const legend = document.getElementById("lab-legend");
          return {
            tools: !!tools,
            focus: !!document.getElementById("lab-focus-champion"),
            top40: !!document.getElementById("lab-top40"),
            zoomIn: !!document.getElementById("lab-zoom-in"),
            rangProche: !!(legend && legend.querySelector('[data-rang="proche"]')),
            courbes: document.querySelectorAll("#curves .curve:not(.fibre)").length,
            champion: document.querySelectorAll("#curves .curve.champion:not(.fibre)").length,
          };
        });
        if (!densite.tools || !densite.focus || !densite.top40 || !densite.zoomIn || !densite.rangProche) {
          echecs.push("lab : contrôles densité equity manquants (filtres rang / focus / zoom)");
        }
        if (densite.courbes > 0 && densite.champion < 1) {
          echecs.push("lab : courbe champion absente alors que des courbes sont dessinées");
        }
        // Top 40 est ON par défaut (allègement Vercel) : s’assurer qu’il est pressé, puis focus + zoom.
        const topDeja = await page.evaluate(() =>
          document.getElementById("lab-top40")?.getAttribute("aria-pressed") === "true"
        );
        if (!topDeja) {
          await page.click("#lab-top40");
          await page.waitForTimeout(80);
        }
        await page.click("#lab-focus-champion");
        await page.waitForTimeout(80);
        await page.click("#lab-zoom-in");
        await page.waitForTimeout(80);
        const apres = await page.evaluate(() => {
          const visibles = Array.from(document.querySelectorAll("#curves .curve:not(.fibre)"))
            .filter((p) => p.style.display !== "none").length;
          const g = document.getElementById("curves");
          const focusOn = document.getElementById("lab-focus-champion")?.getAttribute("aria-pressed") === "true";
          const topOn = document.getElementById("lab-top40")?.getAttribute("aria-pressed") === "true";
          const fibres = document.querySelectorAll("#curves .curve.fibre").length;
          const courbes = document.querySelectorAll("#curves .curve:not(.fibre)").length;
          return {
            visibles,
            transform: g ? g.getAttribute("transform") : null,
            focusOn,
            topOn,
            fibres,
            courbes,
            dim: document.querySelector("#view-lab .plot")?.classList.contains("dim-siblings") || false,
          };
        });
        if (!apres.focusOn || !apres.topOn) {
          echecs.push("lab : focus champion / top 40 non activés");
        }
        // Cap brume + fibres allégées : le DOM ne doit plus fan-in ~416×3 chemins.
        if (apres.courbes > 95) {
          echecs.push("lab : trop de courbes dans le DOM (" + apres.courbes + " > 95) — caps brume/proches attendus");
        }
        if (apres.fibres > apres.courbes + 20) {
          echecs.push("lab : trop de fibres (" + apres.fibres + " pour " + apres.courbes + " courbes)");
        }
        if (!apres.transform || !/scale\(1 /.test(apres.transform)) {
          echecs.push("lab : zoom vertical non appliqué sur #curves");
        }
        if (apres.visibles < 1 || apres.visibles > 41) {
          echecs.push("lab : top 40 + focus doit laisser 1–41 courbes (vu " + apres.visibles + ")");
        }
        await verifierOverlapLab(page, echecs, "lab densité " + LARGEUR + "×800");
        // Survol haut : le badge ne doit pas masquer les labels IS/OOS.
        const box = await page.locator("#lab-svg").boundingBox();
        if (box) {
          await page.mouse.move(box.x + box.width * 0.72, box.y + box.height * 0.12);
          await page.waitForTimeout(120);
          const hover = await page.evaluate(() => {
            function boite(el) {
              if (!el) return null;
              const r = el.getBoundingClientRect();
              return { x: r.x, y: r.y, right: r.right, bottom: r.bottom };
            }
            const nom = document.getElementById("lab-nom");
            const labels = document.querySelector("#view-lab .plot-labels");
            if (!nom || !nom.classList.contains("actif") || !labels) return { actif: false };
            const a = boite(nom), b = boite(labels);
            const ov = !(a.right <= b.x || b.right <= a.x || a.bottom <= b.y || b.bottom <= a.y);
            return { actif: true, overlap: ov };
          });
          if (hover.actif && hover.overlap) {
            echecs.push("lab : badge courbe chevauche labels IS/OOS");
          }
        }
      }
      const html = await page.content();
      for (const mot of INTERDITS) {
        if (html.includes(mot)) echecs.push(id + " : la page contient « " + mot + " »");
      }
      const largeur = await page.evaluate(() => document.documentElement.scrollWidth);
      if (largeur > LARGEUR) echecs.push(id + " : scrollWidth " + largeur + " > " + LARGEUR);
      const fichier = path.join(captures, "page-" + id + ".png");
      await page.screenshot({ path: fichier, fullPage: true });
      console.log("capture : " + fichier);
    }
  } finally {
    if (navigateur) await navigateur.close();
    serveur.kill();
  }
  const uniques = [...new Set(echecs)];
  if (uniques.length) {
    console.error("ÉCHEC\n" + uniques.join("\n"));
    process.exit(1);
  }
  console.log("OK : " + SECTIONS.length + " sections vérifiées.");
}

principal().catch((e) => {
  console.error("ÉCHEC : " + e.message);
  process.exit(1);
});
