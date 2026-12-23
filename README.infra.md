# monitoring-claude — implementation

Detail technique de comment c'est construit. Pour l'installation et
l'usage courant, voir [README.md](README.md).

## Recuperation des donnees

### Quota (session 5h / semaine 7j)

On utilise l'API Anthropic pour recuperer le quota actuel et les
periodes de quota (dates de reset) :

```
GET https://api.anthropic.com/api/oauth/usage
GET https://api.anthropic.com/api/oauth/profile   (palier d'abonnement)
```

Avec le token OAuth deja stocke localement par Claude Code
(`~/.claude/.credentials.json`) - lecture seule, aucun cout en token
modele. Ces appels sont regroupes dans `bin/lib-anthropic.sh`, source par
les scripts qui en ont besoin ; le token est transmis a `curl` par son
entree standard, jamais en argument (il n'apparait donc pas dans `ps`).

### Regles des quotas par plan

Sources consultees le 2026-12-23.

| Plan (`rate_limit_tier`) | Limite 5h | Limite hebdo | Fable |
|---|---|---|---|
| Pro (`default_claude_ai`) | oui | oui | hors quota, en credits d'usage |
| Max (`default_claude_max_5x`) | oui | oui | plafond propre : 50% de la limite hebdo |
| Ultra (`default_claude_max_20x`) | non (compte verifie ; limite temporaire sinon) | oui | plafond propre : 50% de la limite hebdo |

- Claude Code sur Pro et Max n'a pas d'heures de pointe qui consomment le
  quota plus vite ([annonce du 6 mai 2026](https://www.anthropic.com/news/higher-limits-spacex)).
  Cet outil n'en tient donc aucun compte.
- La fenetre 5h demarre au premier message et se termine au reset renvoye
  par l'API.

References : [plan Ultra](https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan),
[plan Max](https://support.claude.com/en/articles/11049741-what-is-the-max-plan),
[Fable selon le plan](https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan).

### Encapsulation

- `bin/log-ccusage.sh` : appelle l'API quota, ajoute une ligne a
  `usage.csv`, tourne toutes les 10 min via un timer systemd.
- `bin/claude_wait.sh` : appelle l'API quota **en direct** a la demande.

## Visualisation

`www/index.html` est un dashboard statique (canvas + JS, sans librairie
externe) qui affiche l'historique collecte : 2 graphes (quota 5h sur 24h,
quota 7j sur 3 semaines), chacun avec une zone standard/alerte.

Sur un plan sans limite 5h, l'API ne renvoie pas d'usage de session : les
colonnes `session_*` du CSV restent vides, la carte et le graphe 5h sont
masques (dashboard et widget) et `claude_wait.sh` ne bloque que sur les
quotas hebdomadaires.

### Zone standard et zone alerte

**Zone de pacing (session/semaine)** : seuil lineaire de 30% en debut de
periode a 90% en fin de periode (proportionnel au temps ecoule). Au-dessus
de la ligne = zone alerte (fond rouge sur le graphe), en dessous = zone
standard (fond vert). Si l'usage depasse 90%, le seuil ne le rattrapera
jamais avant la fin de la periode : le retour n'arrive qu'au prochain
reset.

**Sortie de zone alerte** : quand l'usage actuel est en zone alerte, un
segment horizontal rouge en pointilles le prolonge, a partir de la
derniere mesure, jusqu'au point ou la ligne de pacing le rattrape, avec
l'heure de sortie (et le jour sur le graphe 7j). Ce calcul suppose qu'il
n'y a plus de consommation d'ici la : chaque point de % consomme en plus
repousse la sortie de 5 min sur la session 5h, et de 2h48 sur la semaine 7j
(la ligne monte de 60 points sur la periode). Pour la meme raison,
l'arrondi des % a l'entier renvoye par l'API rend cette heure approximative.

**Changement d'abonnement** : les pourcentages renvoyes par l'API sont
relatifs au quota du plan en cours - un 60% en Pro et un 60% en Max 5x ne
representent pas la meme consommation absolue. Chaque ligne de `usage.csv`
embarque donc le palier (`rate_limit_tier`) en vigueur au moment de la
mesure, et le dashboard **coupe la courbe** a chaque changement de palier,
avec un trait vertical et le libelle du changement (`Pro -> Max`) :
sans ca, la chute des % au moment du changement se lirait comme un reset.
Le palier courant est aussi affiche dans les cartes du haut et par
`claude_wait.sh`. Les lignes anterieures a l'ajout de cette colonne ont un
palier vide (`inconnu`) et ne declenchent aucun marqueur.

**Plafond Fable** : sur Max, Ultra (et les sieges Premium), les modeles Fable ont
leur propre plafond hebdomadaire a l'interieur du quota 7j (50% de la
limite hebdo). L'API le renvoie dans `limits[]` comme une entree
`weekly_scoped` dont `scope.model.display_name` vaut `Fable` - il n'existe
pas d'equivalent sur la session 5h. Son % est relatif a ce plafond, pas au
quota 7j global : il peut atteindre 100% alors que le quota 7j est a 60%.
Il est trace en orange sur le graphe 7j et a sa propre carte, en zone
alerte selon la meme ligne de pacing que la semaine (appliquee a son
propre %). Dans `claude_wait.sh`, il ne bloque que les taches lancees avec
`--fable` : une tache sur Opus/Sonnet ne consomme pas ce plafond. Colonnes
vides quand non mesure ou absent du plan.

### Widget KDE Plasma

`plasmoid/` est un widget Plasma 6 (QML), copie par `install.sh` dans
`~/.local/share/plasma/plasmoids/com.github.xavinsky.monitoringclaude/`.
C'est la seule piece installee par copie plutot que par lien : Plasma
n'enumere pas un paquet qui est un lien, et refuse de charger des fichiers
situes hors du dossier du paquet. La copie est refaite a chaque
`install.sh` (donc a chaque `update.sh`), avec en plus un `install.js`
genere qui donne au widget le chemin du dashboard. Il lit la fin de `usage.csv`
chaque minute (source `executable` de `plasma5support`, pas d'appel
reseau) et affiche :

- dans la barre (`CompactView.qml`) : pour chaque quota, un mini-graphe de
  la periode en cours (zones, ligne de pacing, courbe, segment de sortie
  de zone alerte), le % colore selon la zone, un fond rouge pale en zone
  alerte. Fable n'apparait que si l'abonnement a un plafond Fable. Le
  widget est attenue quand la derniere mesure a plus de 15 min ;
- au clic (`FullView.qml`) : la vue compacte du dashboard - cartes des
  quotas, graphes 5h et 7j, derniere mesure, bouton d'ouverture du
  dashboard complet ;
- au survol : le detail texte (zone, heure de sortie, resets).

Barre et popup sont en theme clair (palette claire du dashboard), quel que
soit le theme Plasma : dans la barre, chaque quota est une petite carte
claire.

La logique (parsing du CSV, pacing, zones) et le dessin des graphes sont
dans `www/quota-core.js`, partage avec le dashboard : le dashboard
l'embarque a la generation, le widget l'importe par le lien
`plasmoid/contents/code/quota-core.js`. Le Canvas QML ayant la meme API 2D
que le canvas du navigateur, les graphes sont dessines par le meme code.

## Generation de la page statique

A chaque execution reussie de `log-ccusage.sh` (~10 min), le script appelle
`bin/generate-page.py`, qui lit `usage.csv`, lit le gabarit
`www/template.html`, et y embarque directement `www/quota-core.js` et le
contenu du CSV (comme une chaine JS), puis ecrit `www/index.html`. Le fichier
resultant est donc statique et autonome - toutes les donnees sont deja
dedans, pas d'appel reseau au chargement.

Independamment de ca, si tu laisses la page ouverte dans un navigateur,
elle se recharge elle-meme (`location.reload()`) toutes les **2 min**
pour relire la derniere version ecrite sur disque - ce qui est different
de la cadence de collecte reelle (~10 min). Concretement : la donnee
affichee peut avoir jusqu'a ~10 min, mais tu ne verras jamais un ecart de
plus de 2 min entre "une nouvelle donnee est arrivee" et "elle s'affiche
a l'ecran".

## Script de verification (claude_wait.sh)

`bin/claude_wait.sh` interroge l'API quota Anthropic en direct (session
5h, semaine 7j, plafond Fable) et donne une recommandation texte prete a
l'emploi. C'est ce script que le skill `quota-zone-gate` appelle une fois
active ; il peut aussi etre lance a la main :

```bash
./bin/claude_wait.sh            # tache sur Opus/Sonnet : le plafond Fable ne bloque pas
./bin/claude_wait.sh --fable    # tache sur Fable : le plafond Fable bloque comme la semaine
```

```
Session (5h)  : 82% - zone ALERTE - retour en zone standard dans 47min (vers 11:32) - reprise a 11:35 (+2min)
Semaine (7j)  : 60% - zone ALERTE - retour en zone standard dans 36h56 (vers 01/08 22:00) - reprise a 01/08 22:11 (+10min)
Fable (7j)    : 20% - deja en zone STANDARD.

=> Tache non urgente : ATTENDRE 37h06 (jusqu'a 01/08 22:11) - session en zone alerte + semaine en zone alerte.
=> Reprise : 2026-08-01T22:11+02:00 - cron "11 22 1 8 *" - delai 133560 s
```

L'heure de reprise est l'heure de sortie de zone alerte plus une marge :
+2 min pour la session 5h, +10 min pour la semaine 7j et le plafond Fable.
Elle est arrondie a la minute superieure et jamais placee pile sur :00 ou
:30, car un reveil cron one-shot a ces minutes peut partir jusqu'a 90 s en
avance. La recommandation combinee prend la plus tardive des heures de
reprise bloquantes. La ligne `=> Reprise`, presente seulement en cas
d'attente, donne cette heure sous forme exploitable (ISO local, cron,
delai en secondes) : c'est elle que le skill utilise pour programmer son
reveil.

Il reimplemente en Python le meme calcul de zone de pacing que
`www/quota-core.js` (dashboard et widget) - les deux utilisent la meme
formule (seuil 30%→90%) pour rester coherents.

## Skill Claude Code : quota-zone-gate

`skills/quota-zone-gate/SKILL.md` (symlinke dans `~/.claude/skills/` par
`install.sh`) fait de `claude_wait.sh` un garde-fou **volontaire**. Il
l'appelle par le lien `~/.local/bin/claude_wait.sh`, pose lui aussi par
`install.sh` : le skill ne depend donc pas de l'emplacement du depot.
le skill ne se declenche que sur demande explicite de l'utilisateur
(voir sa `description` en frontmatter, qui pilote le declenchement cote
Claude Code) - jamais de sa propre initiative avant une tache non
urgente/lourde. Une fois active pour une tache **non urgente** ou
**lourde** (gros lot de forks paralleles, boucle longue...), l'agent
verifie la recommandation du script, et si elle indique d'attendre,
programme un reveil unique a l'heure de reprise (`CronCreate` one-shot,
avec `ScheduleWakeup` en repli) au lieu de lancer la tache tout de suite.
Pas de reveils intermediaires : chaque reveil est un tour de modele qui
consomme lui-meme du quota. Les taches urgentes ne sont jamais bloquees.

## Structure du depot

```
monitoring-claude/
├── install.sh                  installe les timers systemd, le skill, le lien claude_wait.sh et le widget Plasma
├── update.sh                   git pull --ff-only puis install.sh
├── uninstall.sh                desinstalle tout ca, demande (ou --purge) pour les donnees
├── LICENSE                     MIT
├── bin/
│   ├── lib-anthropic.sh          fonctions communes d'appel aux API de compte Anthropic
│   ├── log-ccusage.sh            logue usage 5h/7j/Fable + regenere la page (systemd, ~10 min)
│   ├── generate-page.py          regenere www/index.html a partir des CSV
│   ├── claude_offre.py           offres speciales : telechargement et saisie
│   └── claude_wait.sh            verification des quotas + recommandation
├── systemd/
│   ├── claude-usage-log.service.template / .timer     (toutes les 10 min)
│   └── claude-offres.service.template / .timer        (1x/jour)
├── skills/
│   └── quota-zone-gate/SKILL.md  skill Claude Code (symlinke par install.sh dans ~/.claude/skills/)
├── plasmoid/                     widget KDE Plasma 6 (copie par install.sh dans ~/.local/share/plasma/plasmoids/)
│   ├── metadata.json
│   └── contents/
│       ├── ui/                   main.qml, CompactView.qml (barre), FullView.qml (popup), QuotaChart.qml, Sparkline.qml
│       └── code/                 quota-core.js (lien vers www/), palette.js (couleurs du dashboard)
├── docs/
│   └── screenshots/              captures du README.md (donnees fictives) + generer-captures.py
└── www/
    ├── quota-core.js            logique et dessin des graphes, partages avec le widget
    ├── template.html            gabarit statique (CSS + JS propre a la page)
    └── index.html               page generee - c'est celle-ci qu'on ouvre
```

## Liste des composants

| Composant | Emplacement une fois installe | Role | Periodicite |
|---|---|---|---|
| `claude-usage-log.timer` | `~/.config/systemd/user/` (genere depuis `systemd/claude-usage-log.service.template` par `install.sh`) | Declenche `log-ccusage.sh` | Toutes les 10 min (`OnCalendar=*:0/10`) |
| `bin/log-ccusage.sh` | dans ce depot | Lit le token OAuth de Claude Code, interroge les API usage + profile Anthropic, ajoute une ligne a `usage.csv`, appelle `generate-page.py`. Skip silencieusement si token absent/expire ou appel usage en echec (un echec sur le profile laisse juste le palier vide) | A chaque declenchement du timer ci-dessus |
| `usage.csv` | `~/.config/monitoring-claude/` | Historique append-only des mesures 5h/7j/Fable + palier d'abonnement associe | Une nouvelle ligne a chaque execution reussie de `log-ccusage.sh` |
| `bin/generate-page.py` | dans ce depot | Lit `usage.csv` + `www/template.html`, embarque les donnees dans le HTML, ecrit `www/index.html` | A chaque fois que `log-ccusage.sh` reussit (+ appel manuel possible) |
| `www/template.html` | dans ce depot | Gabarit HTML/CSS/JS du dashboard (source editee a la main) | Statique - ne change que quand on modifie l'affichage |
| `www/index.html` | dans ce depot | Page generee, statique et autonome (donnees deja embarquees, aucun appel reseau au chargement) | Reecrite a chaque log reussi |
| Navigateur (page ouverte par l'utilisateur) | poste local | Parse les donnees embarquees, dessine les graphes, se recharge lui-meme | Auto-reload toutes les 2 min |
| `claude-offres.timer` | `~/.config/systemd/user/` | Lance `claude_offre.py actualiser` | 1x/jour |
| `bin/claude_wait.sh` | dans ce depot, lien `~/.local/bin/claude_wait.sh` (par `install.sh`) | Interroge l'API quota Anthropic **en direct**  | A la demande, aucun timer |
| `plasmoid/` (widget "Quota Claude") | copie dans `~/.local/share/plasma/plasmoids/com.github.xavinsky.monitoringclaude/` (par `install.sh`, si Plasma est installe) | Mini-graphes et % des quotas dans la barre KDE, vue compacte du dashboard au clic | Relit `usage.csv` chaque minute |
| `skills/quota-zone-gate/SKILL.md` | symlink dans `~/.claude/skills/` (par `install.sh`) | Appelle `claude_wait.sh` avant une tache non urgente/lourde et bloque/reprogramme si besoin | A chaque fois qu'un agent Claude Code envisage une tache non urgente/lourde |

## Diagramme des composants

```mermaid
flowchart TD
  classDef api fill:#fed7aa,stroke:#ea580c,color:#7c2d12
  classDef systemd fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
  classDef script fill:#ffffff,stroke:#9ca3af,color:#374151
  classDef data fill:#dcfce7,stroke:#16a34a,color:#14532d
  classDef page fill:#dbeafe,stroke:#3b82f6,color:#1e3a8a
  classDef cred fill:#fecaca,stroke:#dc2626,color:#7f1d1d

  subgraph API[" "]
    A1["Anthropic API<br/>/api/oauth/usage + /profile"]
  end

  subgraph Collecte["Collecte en arriere-plan -> dashboard"]
    direction TB
    T1["claude-usage-log.timer<br/>service systemd<br/>toutes les 10 min"] --> S1["log-ccusage.sh"]
    Cred["~/.claude/.credentials.json"] -.-> S1
    S1 --> CSV1["usage.csv<br/>stocke l'usage des quotas<br/>et leur date d'expiration"]
    subgraph GenBox[" "]
      direction TB
      TPL["template.html"] -.-> GEN["generate-page.py"]
    end

    S1 --> GEN
    GEN --> OUT["index.html"]
    OUT --> Browser["Navigateur<br/>(reload 2 min)"]
    Browser -.-> OUT
  end

  subgraph Verif["Utilisation avec Claude code"]
    direction TB
    Skill["skill /quota-zone-gate<br/>(sur demande explicite)"] --> CW["claude_wait.sh"]
  end

  S1 -- requete --> A1
  CW -- requete quota --> A1

  class A1 api
  class T1 systemd
  class S1,GEN,CW,TPL,Skill script
  class CSV1 data
  class OUT page
  class Cred cred
```

## Details d'installation

Le depot est l'installation : tout ce qui est pose hors du depot pointe
vers lui, a l'exception du widget Plasma (copie, voir
[Widget KDE Plasma](#widget-kde-plasma)). Modifier un script ou le skill
dans le depot prend donc effet immediatement, sans reinstaller.

`install.sh` est idempotent (aucun `sudo` necessaire) :

1. Verifie les prerequis (`curl`, `jq`, `python3` >= 3.7, `systemctl`).
2. Cree `~/.config/monitoring-claude` si besoin.
3. Genere les unites systemd user depuis `systemd/` avec le chemin du
   depot, puis active le timer (voir tableau des composants).
4. Pose les liens symboliques : `~/.claude/skills/quota-zone-gate` vers
   `skills/quota-zone-gate/`, `~/.local/bin/claude_wait.sh` vers
   `bin/claude_wait.sh`. Si un fichier ou dossier reel porte deja l'un de
   ces noms, il s'arrete sans rien ecraser.
5. Si `plasmashell` est present, copie le widget `plasmoid/` dans
   `~/.local/share/plasma/plasmoids/com.github.xavinsky.monitoringclaude/`
   (voir [Widget KDE Plasma](#widget-kde-plasma)).
6. Genere `www/index.html`.

`update.sh` fait un `git pull --ff-only` (si une branche distante est
suivie) puis relance `install.sh`. Les CSV existants sont mis a niveau
(colonnes ajoutees, laissees vides sur l'historique) au prochain releve.

`uninstall.sh` desactive et supprime les unites systemd, supprime les
liens s'ils pointent bien vers ce depot, puis propose de supprimer
les donnees (`--purge` pour le faire sans demander ; conservees sans
terminal interactif). Si le depot est deplace, relancer `install.sh`
depuis son nouvel emplacement suffit a tout repointer.

## Format du CSV

- `usage.csv` : `timestamp,session_usage,session_reset_at,weekly_usage,weekly_reset_at,rate_limit_tier,fable_usage,fable_reset_at`
Stocke dans `~/.config/monitoring-claude/` (hors de ce depot, pour
survivre a un `git clean`/reinstall). `session_*` est vide sur un plan sans
limite 5h, `fable_*` sur un plan sans plafond Fable.

### Offres speciales

Format : `type,debut,fin,libelle`, `type` valant `promo` ou `reset`, dates
ISO (heure locale sans decalage explicite ; la liste publiee donne le
decalage).

| Fichier | Contenu |
|---|---|
| `offres.csv` (depot) | liste publiee, a completer a chaque nouvelle offre |
| `offres-publiees.csv` | sa copie, telechargee depuis GitHub par `claude-offres.timer` (1x/jour) |
| `offres.csv` (dossier de donnees) | saisies manuelles |
| `offres-masquees.csv` | offres publiees retirees sur ce poste |
| `offres-affichees.csv` | resultat, lu par `claude_wait.sh` et le widget |

## Debug / operations manuelles

```bash
./bin/log-ccusage.sh          # ajoute un point usage + regenere www/index.html
tail -f ~/.config/monitoring-claude/usage.csv
./bin/generate-page.py        # regenere la page sans ajouter de point
```

## Limites connues

- Le widget Plasma est une copie : une modification de `plasmoid/` ou de
  `www/quota-core.js` ne l'atteint qu'apres `install.sh`, puis un
  redemarrage de Plasma (`systemctl --user restart plasma-plasmashell`),
  qui garde en cache le QML d'un widget deja charge.
- Les couleurs du widget (`plasmoid/contents/code/palette.js`) reprennent
  les variables CSS de `www/template.html` : a garder synchronisees.

- `/api/oauth/usage` et `/api/oauth/profile` ne sont pas des API
  documentees par Anthropic : ce sont celles qu'utilise l'interface de
  quota, lues avec le token de Claude Code. Leur format peut changer sans
  preavis ; un champ absent donne une mesure sautee ou une colonne vide,
  pas une erreur bloquante.
- Le palier d'abonnement est lu sur `GET /api/oauth/profile`
  (`organization.rate_limit_tier`), pas dans
  `~/.claude/.credentials.json` : le `rateLimitTier` stocke localement
  reste fige sur l'ancienne valeur apres un changement d'abonnement
  (constate lors d'un passage Pro -> Max 5x, ou le fichier a bien ete
  reecrit a l'instant du changement mais en conservant l'ancien palier).
  Les libelles lisibles sont mappes a deux endroits
  (`www/template.html` et `bin/claude_wait.sh`) ; un palier inconnu du
  mapping s'affiche brut, sans rien casser.
- Le token OAuth utilise est celui de Claude Code
  (`~/.claude/.credentials.json`). Claude Code le rafraichit lui-meme
  pendant l'utilisation normale ; on ne reimplemente pas le flux de
  refresh OAuth ici. Si le token est expire au moment precis d'un appel
  (rare, seulement si Claude Code n'a pas tourne depuis longtemps),
  l'appel est simplement skip - inoffensif, le suivant reessaiera avec un
  token a jour.
- Le timer est un service **user** systemd (`systemctl --user`) :
  il ne tourne que pendant une session utilisateur active (ou pendant
  que la machine n'est ni eteinte ni en veille), sauf si le lingering est
  active (`loginctl enable-linger $USER`, necessite les droits admin). Un
  gros ecart entre deux points du CSV correspond le plus souvent a une
  mise en veille/extinction de la machine sur cette periode, pas a un bug
  du logger (voir l'indicateur "WARNING" devant "Last data" sur le dashboard).
