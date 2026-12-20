# Identité visuelle (#145)

Les couleurs, rayons, espacements et l'ombre sont définis une seule fois, dans `:root` de `static/css/style.css`.

| Jeton | Rôle |
|---|---|
| `--bg`, `--panel`, `--panel-2`, `--dark` | fonds |
| `--line` | bordures |
| `--text`, `--muted` | textes |
| `--lime`, `--lime-hover`, `--green` | accent et actions |
| `--good`, `--warning`, `--danger`, `--info` | états et séries de graphiques |
| `--radius-s`, `--radius-m`, `--radius-pill`, `--space-*`, `--shadow` | formes et espacements |

Les feuilles de page (`climat`, `evaluation`, `region`, `explorer`) gardent leurs variables locales (`--eval-lime`…), qui pointent maintenant sur ces jetons. Pour changer une couleur du site, on modifie `style.css`.

Contrôle : axe-core, 0 violation sur accueil, analyser, connexion, inscription, informations et évaluation (1280 px).
