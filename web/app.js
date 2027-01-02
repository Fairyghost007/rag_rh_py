// L'interface de Rhéa, dans le style du cours : cinq vues (Conversation, Trace, Observations, Sources, Boîte RH)
// qui lisent POST /ask en flux et les routes /api/* d'inspection, toujours sous X-Matricule.
const $ = (id) => document.getElementById(id);
const matricule = () => $("matricule").value.trim();
const entetes = () => ({ "Content-Type": "application/json", "X-Matricule": matricule() });

function element(balise, classe, texte) {
  const e = document.createElement(balise);
  if (classe) e.className = classe;
  if (texte !== undefined) e.textContent = texte;
  return e;
}
function table(entetesColonnes, lignes) {
  const t = $("table-" + entetesColonnes.id);
  t.replaceChildren();
  const ent = element("tr");
  for (const c of entetesColonnes.colonnes) ent.append(element("th", "", c));
  t.append(ent);
  for (const ligne of lignes) {
    const tr = element("tr");
    for (const cellule of ligne) tr.append(element("td", "", cellule ?? "—"));
    t.append(tr);
  }
}
async function apiJson(chemin, options = {}) {
  const r = await fetch(chemin, { ...options, headers: { ...entetes(), ...(options.headers ?? {}) } });
  const corps = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(corps.erreur ?? `HTTP ${r.status}`);
  return corps;
}
async function demander(question, historique, surEvenement, signal) {
  const reponse = await fetch("/ask", {
    method: "POST", headers: entetes(), signal,
    body: JSON.stringify({ question, historique }),
  });
  if (!reponse.ok) throw new Error((await reponse.json().catch(() => ({}))).erreur ?? `HTTP ${reponse.status}`);
  const lecteur = reponse.body.pipeThrough(new TextDecoderStream()).getReader();
  let tampon = "";
  while (true) {
    const { value, done } = await lecteur.read();
    if (done) break;
    tampon += value;
    let fin;
    while ((fin = tampon.indexOf("\n\n")) !== -1) {
      const bloc = tampon.slice(0, fin);
      tampon = tampon.slice(fin + 2);
      let nom = "message", donnees = "";
      for (const ligne of bloc.split("\n")) {
        if (ligne.startsWith("event:")) nom = ligne.slice(6).trim();
        else if (ligne.startsWith("data:")) donnees += ligne.slice(5).trim();
      }
      if (donnees) surEvenement(nom, JSON.parse(donnees));
    }
  }
}

// Le temps relatif à la française : « hier », « il y a 4 minutes », puis la date
const relatif = new Intl.RelativeTimeFormat("fr-FR", { numeric: "auto" });
function ilYA(iso) {
  if (!iso) return "–";
  const ecart = (new Date(iso).getTime() - Date.now()) / 1000;
  if (Number.isNaN(ecart)) return iso;
  const passe = Math.abs(ecart);
  if (passe < 45) return ecart <= 0 ? "à l'instant" : "dans un instant";
  if (passe < 3600) return relatif.format(Math.round(ecart / 60), "minute");
  if (passe < 86400) return relatif.format(Math.round(ecart / 3600), "hour");
  if (passe < 7 * 86400) return relatif.format(Math.round(ecart / 86400), "day");
  return new Date(iso).toLocaleDateString("fr-FR");
}

// --- Vues et raccourcis Alt+1…5 ---
const VUES = ["conversation", "trace", "observations", "sources", "brouillons"];
function montrerVue(nom) {
  for (const v of VUES) {
    $("vue-" + v).classList.toggle("actif", v === nom);
  }
  for (const bouton of $("onglets").querySelectorAll("button")) {
    bouton.classList.toggle("actif", bouton.dataset.vue === nom);
  }
  if (nom === "observations") chargerObservations();
  if (nom === "sources") chargerSources();
  if (nom === "brouillons") chargerBrouillons();
}
$("onglets").addEventListener("click", (e) => {
  const bouton = e.target.closest("button[data-vue]");
  if (bouton) montrerVue(bouton.dataset.vue);
});
document.addEventListener("keydown", (e) => {
  if (e.altKey && e.key >= "1" && e.key <= "5") { e.preventDefault(); montrerVue(VUES[Number(e.key) - 1]); }
});
$("matricule").addEventListener("change", () => {
  $("config").textContent = "";
  chargerConfiguration();
  chargerFichiersDrive();
  if ($("vue-sources").classList.contains("actif")) chargerSources();
  if ($("vue-brouillons").classList.contains("actif")) chargerBrouillons();
});

// --- Configuration ---
async function chargerConfiguration() {
  try {
    const c = await apiJson("/api/configuration");
    $("config").textContent = `${c.modele} · ${c.embeddings} · ${c.profil ?? ""} · ${c.destinations?.local ? "tout reste ici" : "destination en ligne"}`;
  } catch (e) { $("config").textContent = e.message; }
}

// --- Conversation ---
const historique = [];
let annulation = null;
let fichiersDrive = new Map(); // les fichiers visibles du salarié, pour la ligne de fraîcheur sous les sources

async function chargerFichiersDrive() {
  try {
    const s = await apiJson("/api/sources");
    fichiersDrive = new Map((s.drive?.fichiers ?? []).map((f) => [f.document, f]));
  } catch {
    fichiersDrive = new Map(); // inspection coupée en production : la ligne de fraîcheur disparaît
  }
}
chargerFichiersDrive();

$("formulaire").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (annulation) return;
  const question = $("champ").value.trim();
  if (!question) return;
  $("champ").value = "";
  const pile = $("conversation");
  pile.append(element("div", "echange"));
  const carte = pile.lastElementChild;
  carte.append(element("div", "question-utilisateur", question));
  const bulle = element("div", "reponse", "…");
  const sourcesListe = element("ul", "sources");
  const pied = element("p", "muet");
  const avis = element("div", "avis");
  carte.append(bulle, sourcesListe, pied, avis);

  let termine = false, enErreur = false, commence = false;
  let comprise = question;
  let arbre = new Map();
  let idTrace = 1;
  $("etapes").replaceChildren();
  annulation = new AbortController();
  $("formulaire").querySelector('button[type="submit"]').hidden = true;
  $("arreter").hidden = false;

  const afficherEtape = (etape) => {
    const li = element("li", etape.statut === "erreur" ? "erreur" : "");
    li.append(element("span", "", `${etape.titre ?? etape.nom} — ${etape.duree_ms ?? 0} ms`));
    if (etape.resume) li.append(element("div", "muet", etape.resume));
    if (etape.modele) li.append(element("div", "muet", `${etape.modele.fournisseur} ${etape.modele.modele}`));
    if (etape.usage) li.append(element("div", "muet", `${etape.usage.entree} entrée / ${etape.usage.sortie} sortie`));
    if (etape.details && Object.keys(etape.details).length) {
      const d = element("details");
      d.append(element("summary", "", "Détails"), element("pre", "", JSON.stringify(etape.details, null, 2)));
      li.append(d);
    }
    const parent = etape.parent ? arbre.get(etape.parent) : null;
    const cible = parent ? (parent.querySelector(":scope > ul") ?? (() => { const u = element("ul"); parent.append(u); return u; })()) : $("etapes");
    cible.append(li);
    arbre.set(etape.id ?? idTrace++, li);
  };

  try {
    await demander(question, historique.slice(-3), (nom, d) => {
      if (nom === "texte") {
        if (!commence) { bulle.textContent = ""; commence = true; }
        bulle.textContent += d.texte;
      } else if (nom === "sources") {
        for (const s of d) {
          const li = element("li", "", `[${s.numero}] ${s.titre} (${s.source})`);
          const f = fichiersDrive.get(s.source);
          if (f) {
            const ligne = element("p", "source-drive");
            const modifie = element("span", "", `Drive · modifié ${f.modifie ? ilYA(f.modifie) : "–"}`);
            modifie.title = f.modifie ?? "";
            const lu = element("span", "muet", ` · lu par Rhéa ${f.lu ? ilYA(f.lu) : "–"}`);
            lu.title = f.lu ?? "";
            const lien = element("a", "lien-externe", "Ouvrir ↗");
            lien.href = f.lien; lien.target = "_blank"; lien.rel = "noreferrer";
            ligne.append(modifie, lu, " ", lien);
            li.append(ligne);
          }
          sourcesListe.append(li);
        }
      } else if (nom === "trace") {
        afficherEtape(d.etape);
      } else if (nom === "erreur") {
        termine = enErreur = true;
        bulle.textContent = `Erreur : ${d.message}`;
        bulle.classList.add("erreur");
      } else if (nom === "fin") {
        termine = true;
        pied.textContent = `${d.usage ? `${d.usage.entree} tokens en entrée, ${d.usage.sortie} en sortie ; ` : ""}${d.etapes} étapes · prompt ${d.prompt}`;
      } else if (nom === "observation") {
        dernierObservationId = d.id;
        for (const note of [1, 2, 3, 4, 5]) {
          const bouton = element("button", "", String(note));
          bouton.title = `Avis ${note}/5`;
          bouton.addEventListener("click", async () => {
            try {
              await apiJson("/retours", { method: "POST", body: JSON.stringify({ observation_id: d.id, note }) });
              for (const b of avis.querySelectorAll("button")) b.classList.toggle("selectionne", b === bouton);
            } catch (erreur) { avis.textContent = erreur.message; }
          });
          avis.append(bouton);
        }
        avis.append(element("span", "muet", "Votre avis (le texte n'est pas conservé)"));
      }
    }, annulation.signal);
    if (!termine) bulle.textContent += " (réponse interrompue)";
    else if (!enErreur) historique.push({ question: comprise.slice(0, 1000), reponse: bulle.textContent.slice(0, 4000) });
  } catch (erreur) {
    bulle.textContent = erreur.name === "AbortError" ? `${bulle.textContent} (arrêté)` : `Erreur : ${erreur.message}`;
    bulle.classList.add("erreur");
  } finally {
    annulation = null;
    $("formulaire").querySelector('button[type="submit"]').hidden = false;
    $("arreter").hidden = true;
  }
});
$("arreter").addEventListener("click", () => annulation?.abort());

// --- Observations ---
async function chargerObservations() {
  try {
    const o = await apiJson("/api/observations");
    $("resume-observations").textContent =
      `${o.questions} questions · ${o.sans_source} sans source · ${o.abstentions} abstentions · ${o.retours} avis` +
      (o.note_moyenne != null ? ` (note moyenne ${Number(o.note_moyenne).toFixed(1)}/5)` : "");
    table({ id: "observations", colonnes: ["Jour", "Questions", "Sans source", "Tokens entrée", "Tokens sortie", "Secondes moy."] },
      o.par_jour.map((j) => [j.jour, j.questions, j.sans_source, j.tokens_entree, j.tokens_sortie, j.secondes_moy]));
  } catch (e) { $("resume-observations").textContent = e.message; }
}

// --- Sources (Drive, Gmail, file du travailleur) ---
async function chargerSources() {
  try {
    const s = await apiJson("/api/sources");
    const carte = $("carte-sync");
    carte.replaceChildren();
    const dernier = s.drive?.dernier;
    carte.append(element("div", "", s.drive
      ? `Dossier Drive : ${s.drive.dossier} · ${s.drive.fichiers.length} fichier(s) lisible(s) · ${s.drive.ecartes} écarté(s) · brouillons RH : ${s.brouillons}`
      : "Aucune synchronisation Drive enregistrée"));
    carte.append(element("div", "muet", dernier
      ? `Dernier passage (${dernier.type}, ${ilYA(dernier.date)}) : +${dernier.ajoutes}, ~${dernier.modifies}, -${dernier.retires}, ${dernier.ecartes} écarté(s)`
      : "Dernier passage : —"));
    const lignes = (s.drive?.fichiers ?? []).map((f) => {
      const lien = element("a", "lien-externe", "Ouvrir ↗");
      lien.href = f.lien; lien.target = "_blank"; lien.rel = "noreferrer";
      return [f.document, f.nom, f.acces ?? "—", f.modifie ? `${ilYA(f.modifie)} (${f.modifie.slice(0, 10)})` : "–",
        f.lu ? ilYA(f.lu) : "–", lien, f.refus ? element("span", "refus", f.refus) : "—"];
    });
    for (const r of s.drive?.refuses ?? []) {
      lignes.push([r.document, element("span", "refus", "écarté"), "—", "–", "–", "—", element("span", "refus", r.refus)]);
    }
    table({ id: "sources", colonnes: ["Document", "Nom", "Accès", "Modifié dans Drive", "Lu par Rhéa", "Ouvrir", "Refus"] }, lignes);
    table({ id: "taches", colonnes: ["Tâche", "Dernière exécution", "Prochaine", "Échecs 24 h", "Erreur"] },
      (s.taches ?? []).map((t) => [t.nom, t.derniere ? ilYA(t.derniere) : "—", t.prochaine ? ilYA(t.prochaine) : "—",
        t.echecs, t.erreur ? element("span", "refus", t.erreur) : "—"]));
  } catch (e) { $("carte-sync").textContent = e.message; }
}

// --- Boîte RH (réservé au profil rh ; le serveur protège aussi avec un 403) ---
async function chargerBrouillons() {
  const bloc = $("brouillons");
  try {
    const fils = await apiJson("/api/brouillons");
    if (!fils.length) { bloc.textContent = "Aucun fil étiqueté RH."; return; }
    bloc.replaceChildren();
    for (const f of fils) {
      const carte = element("div", "carte");
      const etat = f.brouillon ? "brouillon prêt" : "à traiter par un humain";
      carte.append(element("div", "", `${f.sujet} — ${f.expediteur} · ${etat}${f.corrige ? " (corrigé avant envoi)" : ""}`));
      carte.append(element("pre", "", f.message));
      if (f.brouillon) carte.append(element("pre", "", `Réponse proposée :\n${f.brouillon}`));
      bloc.append(carte);
    }
  } catch (e) { bloc.textContent = e.message; }
}

chargerConfiguration();
