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
    const page = await navigateur.newPage({ viewport: { width: LARGEUR, height: 800 } });
    // L'API GitHub n'est pas joignable depuis le test : la page doit se replier sur le chemin relatif.
    await page.route("https://api.github.com/**", (route) => route.abort());
    page.on("pageerror", (e) => echecs.push("erreur JavaScript : " + e.message));
    page.on("console", (m) => { if (m.type() === "error" && m.text().startsWith("section ")) echecs.push("erreur de rendu : " + m.text()); });
    await page.goto(base + "index.html#lab", { waitUntil: "networkidle" });

    for (const id of SECTIONS) {
      await page.click('[data-nav="' + id + '"]');
      await page.waitForTimeout(150);
      const vue = page.locator("#view-" + id);
      if (!(await vue.isVisible())) echecs.push(id + " : section non affichée");
      const texte = await vue.innerText();
      if (/Lecture en cours/.test(texte)) echecs.push(id + " : lecture restée en cours");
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
