# monitoring-claude

Affiche l'usage du quota Claude Code (session 5h / semaine 7j, et le
plafond hebdomadaire propre aux modeles Fable) dans la duree, pour savoir d'un coup d'oeil si on a de la marge ou pas. S'integre
a un skill Claude Code (a activer volontairement) qui sert de garde-fou
avant de lancer une tache **non urgente** en tache de fond (gros lot de
forks, boucle longue...), pour eviter de se retrouver sans quota au
moment ou une tache vraiment importante/urgente en aurait besoin.

> Prevu pour un usage avec un **abonnement Claude Pro, Max ou Ultra**
> utilise via **Claude Code** - c'est ce plan d'abonnement qui a des quotas
> a suivre (voir [les regles par plan](README.infra.md#regles-des-quotas-par-plan)). Pas concerne si tu utilises une cle API facturee a
> l'usage.

<table align="center" width="100%">
<tr>
  <th></th>
  <th align="center" width="48%">Vue Standard</th>
  <th align="center" width="48%">Vue Compact</th>
</tr>
<tr>
  <th>Pro</th>
  <td align="center"><a href="docs/screenshots/dashboard-pro-normal.png"><img src="docs/screenshots/dashboard-pro-normal.png" width="100%" alt="Dashboard Pro - vue standard"></a></td>
  <td align="center"><a href="docs/screenshots/dashboard-pro-compact.png"><img src="docs/screenshots/dashboard-pro-compact.png" width="100%" alt="Dashboard Pro - vue compacte"></a></td>
</tr>
<tr>
  <th>Max</th>
  <td align="center"><a href="docs/screenshots/dashboard-max-normal.png"><img src="docs/screenshots/dashboard-max-normal.png" width="100%" alt="Dashboard Max - vue standard"></a></td>
  <td align="center"><a href="docs/screenshots/dashboard-max-compact.png"><img src="docs/screenshots/dashboard-max-compact.png" width="100%" alt="Dashboard Max - vue compacte"></a></td>
</tr>
</table>

## Prerequis

- Linux avec systemd (timer utilisateur `systemctl --user`)
- `bash`, `curl`, `jq`, `python3` (>= 3.7)
- Claude Code connecte avec un abonnement (le token OAuth qu'il stocke
  dans `~/.claude/.credentials.json` sert a lire le quota)

## Installation

```bash
git clone https://github.com/xavinsky/monitoring-claude.git
cd monitoring-claude
./install.sh
```

Installe les timers (collecte, offres), genere le dashboard, et installe le
skill Claude Code (et le widget KDE Plasma si Plasma est present). Le
depot est l'installation : `install.sh` pose des liens symboliques et des
unites systemd qui pointent vers le depot - ne pas le supprimer ni le
deplacer sans relancer `./install.sh` (ou desinstaller d'abord). Seul le
widget Plasma est copie, Plasma n'acceptant pas un widget en lien.

## Mise a jour

```bash
./update.sh
```

Fait un `git pull --ff-only` puis relance `./install.sh`.

Un souci a l'installation ou apres (timer qui ne tourne pas, "WARNING"
devant "Last data" sur le dashboard...) ? Voir
[troubleshooting.md](troubleshooting.md).

## Desinstallation

```bash
./uninstall.sh
# ou
./uninstall.sh --purge    # supprime aussi les donnees collectees
```

## Usage

### 1. Dans Claude Code

Une fois installe, le skill `quota-zone-gate` est disponible dans toutes
tes conversations Claude Code, mais **ne se declenche que si tu le
demandes explicitement** - jamais tout seul. Par exemple :

```
─────────────────────────────────────────────────────────────────────────────────
❯ utilise /quota-zone-gate pour la tache non urgente suivante : ...
─────────────────────────────────────────────────────────────────────────────────
```

(ou en langage naturel : "check le quota avant de lancer ça", "attends
la zone verte"...). Si tu l'actives pour une tache **non urgente** ou
**lourde** (gros lot de forks paralleles, boucle longue...) et que le
quota est trop juste, il decale la tache au lieu de la lancer tout de
suite. Les taches urgentes ne sont jamais bloquees.

### Offres speciales

Les promos et remises a zero offertes par Anthropic ne sont exposees par
aucune API. La liste des offres connues est publiee dans
[offres.csv](offres.csv) et telechargee une fois par jour. Sur les graphes du
dashboard et du widget, chaque offre est marquee d'une icone (i) dont le survol
affiche le texte. On peut ajouter les siennes :

```bash
claude_offre.py ajouter reset "Reset offert" --fin "2027-02-01 09:00"
claude_offre.py liste
claude_offre.py retirer 2      # reset utilise, offre qui ne me concerne pas
claude_offre.py actualiser     # sans attendre le telechargement quotidien
```

Le dashboard, le widget et `claude_wait.sh` les affichent tant qu'elles
courent, sans changer le calcul des zones.

### 2. Visualiser le dashboard

Ouvre `www/index.html` dans un navigateur (double-clic, ou `xdg-open
www/index.html`) - aucun serveur necessaire, la page se recharge
elle-meme toutes les 2 minutes pour rester a jour (l'appel a l'API,
lui, n'est fait que toutes les 10 min par le timer - voir
[Installation](#installation)).

Voir [README.infra.md](README.infra.md#zone-standard-et-zone-alerte)
pour le detail du calcul des zones affichees sur les graphes.

### 3. Widget KDE Plasma

Sous KDE Plasma 6, `install.sh` installe aussi un widget "Quota Claude" a
ajouter a la barre des taches (clic droit sur la barre > Ajouter ou gerer
des composants graphiques). Dans la barre : un mini-graphe par quota (5h
et Fable si l'abonnement en a un, 7j) sur sa periode en cours, avec le %
colore et un fond rouge pale en zone alerte ; le survol donne le detail
(heure de sortie de zone alerte, resets). Au clic : la vue compacte du
dashboard dans un popup.

## Fonctionnalites et composants

- Collecte automatique en arriere-plan (1 timer systemd user, aucun
  cout en token) de l'usage 5h/7j et du plafond Fable 7j.
- Suivi du plan d'abonnement : les % sont relatifs au quota du plan, donc
  un passage Pro <-> Max coupe la courbe et affiche un marqueur plutot que
  de laisser croire a une chute de consommation.
- Dashboard statique et autonome (pas de serveur, donnees embarquees
  dans le HTML a chaque regeneration).
- Widget KDE Plasma 6 pour la barre des taches, avec la vue compacte du
  dashboard au clic.
- Skill Claude Code (`/quota-zone-gate`, a activer volontairement) qui
  verifie le quota avant une tache non urgente/lourde et, si besoin, la
  decale avec un seul reveil a l'heure de sortie de zone alerte (le
  plafond Fable ne bloque que les taches Fable).
- Scripts d'installation, de mise a jour et de desinstallation
  idempotents (`uninstall.sh --purge` pour aussi supprimer les donnees
  collectees).

Detail de l'implementation (ou tourne chaque composant, ce qu'il fait,
diagramme du flux de donnees, format des CSV, limites connues) dans
[README.infra.md](README.infra.md).

## Licence

[MIT](LICENSE).
