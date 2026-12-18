# Conception RGPD

SAÉ 3.01 « Climat & Cultures », équipe 9.
BUT Informatique, IUT de Créteil-Vitry, site de Vitry-sur-Seine.
Version 3, 18 décembre 2026, jalon 4. Mise à jour pour dire ce qui est
réellement en place dans le code (issue #100 fusionnée) et ce qui reste
seulement prévu (issue #107).

## 1. Le constat de départ

**Le cœur de notre application ne traite aucune donnée personnelle.**

Les projections climatiques viennent d'Open-Meteo, les seuils agronomiques
d'instituts techniques, les communes de l'API Géo. Ce sont des données
publiques de référence. Un indicateur comme « 1 jour de gel au débourrement
sur la vigne à Reims entre 2041 et 2050 » ne concerne personne en particulier :
il est identique pour tous les visiteurs.

Le RGPD n'entre donc en jeu que sur une partie périphérique : les comptes
utilisateurs et la session de connexion qui leur est liée, les favoris
(table prévue, interface pas encore développée), la limitation des
tentatives de connexion, ainsi que les journaux techniques du serveur.

**État au jalon 4.** Les comptes, la connexion, la modification d'adresse,
l'export JSON et la suppression de compte sont codés (`dev/auth.py`,
`dev/comptes.py`). Le tableau de la section 6 donne l'état de chaque droit.
Les mesures qui ne sont pas encore codées sont signalées « prévu » dans ce
document : elles ne doivent pas être présentées comme réalisées.

## 2. Une erreur de conception que nous corrigeons

Notre premier document de modélisation prévoyait une colonne `id_session`
dans `Fact_Indicateur`, « pour isoler les données de chaque visiteur ».

C'était une erreur, pour trois raisons :

- Les faits sont **partagés**. Le nombre de jours de gel à Reims ne dépend
  pas de qui regarde l'écran.
- Dupliquer la table de faits par visiteur multiplierait son volume par le
  nombre d'utilisateurs, alors que nous disposons de 100 Mo sur AlwaysData.
- Marquer une donnée publique d'un identifiant de session la ferait entrer
  dans le champ du RGPD sans aucune nécessité. C'est l'inverse de la
  minimisation.

`Fact_Indicateur` ne contient donc **aucun identifiant de personne**. Les
données personnelles vivent dans des tables séparées, décrites plus bas.

## 3. Les données que nous traitons

| Donnée | Finalité | Base légale | Conservation |
|---|---|---|---|
| Identifiant de session (UUID aléatoire), lié à un compte | Maintenir la connexion d'une personne qui a un compte | Intérêt légitime ; cookie strictement nécessaire au service demandé, exempté de consentement (art. 82 de la loi Informatique et Libertés) | 30 jours après sa création, ou jusqu'à la déconnexion |
| Adresse réseau pseudonymisée (empreinte HMAC-SHA-256 calculée avec le secret de l'application, jamais l'adresse IP brute) | Limiter à 10 le nombre de tentatives de connexion par fenêtre de 15 minutes (sécurité) | Intérêt légitime | Une fenêtre de 15 minutes ; les fenêtres expirées sont supprimées à la tentative suivante et par le script de purge |
| Identifiant de session pour un visiteur sans compte, et favoris liés à cette session | Retenir les filtres et les favoris sans créer de compte | Intérêt légitime | **Prévu, non réalisé** : aujourd'hui, un visiteur sans compte ne reçoit aucune ligne `Session_Visiteur`. Durée prévue : 30 jours |
| Adresse e-mail | Identifier un compte persistant | Exécution du contrat (conditions d'utilisation acceptées à l'inscription) | Jusqu'à suppression du compte |
| Mot de passe (empreinte) | Authentifier | Exécution du contrat | Jusqu'à suppression du compte |
| Favoris liés à un compte (commune, culture) | Retrouver ses analyses | Exécution du contrat | Jusqu'à suppression du compte |
| Date de dernière visite (`derniere_visite`) | Détecter et purger les comptes inactifs | Intérêt légitime | Jusqu'à suppression du compte, au plus 24 mois d'inactivité |
| Adresse IP (journaux du serveur) | Sécurité et diagnostic technique | Intérêt légitime | Durée fixée par l'hébergeur : [à vérifier chez AlwaysData] |

**L'identifiant de session est une donnée pseudonymisée.** Il ne permet pas
de nous identifier directement, mais il est rattaché à un navigateur : il
relève donc du RGPD (considérant 30), même s'il ne porte aucune information
en lui-même.

Le compte est **facultatif**. L'application est entièrement utilisable sans
en créer un : c'est l'application du principe de minimisation.

**Cookie.** L'application pose un cookie signé, `HttpOnly`, `SameSite=Lax`
(et `Secure` en production), qui contient l'identifiant de session et un
jeton de protection contre les attaques CSRF, jamais d'adresse e-mail ni de
mot de passe. Il est posé à la connexion, et dès l'affichage du formulaire
de connexion ou d'inscription pour le jeton CSRF. Ce sont des cookies
strictement nécessaires au service demandé : ils ne demandent pas de
consentement, et nous n'affichons donc pas de bandeau de cookies.
Aucun cookie de mesure d'audience ni de publicité n'est posé.

**Consentement à l'inscription.** La personne coche une case « conditions
d'utilisation » avant de créer son compte ; le serveur refuse l'inscription
sinon (`templates/auth.html`, `dev/auth.py`). Cette case porte sur les
conditions d'usage du projet, elle ne remplace pas la page d'information de
la section 8, qui reste à réaliser.

## 4. Ce que nous ne collectons pas

Et c'est volontaire, chaque ligne étant une décision :

- Pas de nom, prénom, adresse postale ni téléphone.
- Pas de géolocalisation. L'utilisateur choisit une commune dans une liste
  de seize, il ne partage jamais sa position.
- Pas de cookie publicitaire ni de traceur tiers. Aucun outil de mesure
  d'audience externe.
- Pas d'exploitation des adresses IP. Nous ne stockons jamais l'adresse IP
  brute : seule son empreinte pseudonymisée sert, pendant 15 minutes, à
  limiter les tentatives de connexion (voir le tableau de la section 3).
  L'adresse figure aussi dans les journaux techniques tenus par
  l'hébergeur, ce qui reste un traitement ; nous ne l'utilisons à aucune
  autre fin que la sécurité et le diagnostic.
- Pas de données agricoles réelles. L'utilisateur ne déclare ni sa parcelle,
  ni son exploitation, ni ses rendements.

## 5. Structure retenue

Le script complet, avec les index utiles à la purge, est
`sql/03-tables-rgpd.sql`. Il s'exécute après `01-creation-base.sql`.

Depuis l'issue #100, `sql/06-authentification.sql` complète cette structure :
il ajoute à `Session_Visiteur` une colonne `id_compte` (clé étrangère
facultative, `ON DELETE CASCADE`) et crée la table `Auth_Limite`
(clé pseudonymisée, expiration, nombre de tentatives). Supprimer un compte
supprime donc aussi ses sessions et ses favoris. Le schéma ci-dessous est
celui de `03` ; il ne montre pas ces deux ajouts.

```sql
CREATE TABLE Session_Visiteur (
    id_session      CHAR(36)  NOT NULL,   -- UUID v4, donnee pseudonymisee
    date_creation   DATETIME  NOT NULL,
    date_expiration DATETIME  NOT NULL,   -- creation + 30 jours
    PRIMARY KEY (id_session)
);

CREATE TABLE Compte (
    id_compte       INT AUTO_INCREMENT,
    email           VARCHAR(255) NOT NULL UNIQUE,
    mot_de_passe    VARCHAR(255) NOT NULL,  -- empreinte bcrypt, jamais le clair
    date_creation   DATETIME     NOT NULL,
    derniere_visite DATETIME     NULL,
    PRIMARY KEY (id_compte)
);

CREATE TABLE Favori (
    id_favori   INT AUTO_INCREMENT,
    id_compte   INT         NULL,
    id_session  CHAR(36)    NULL,
    id_commune  CHAR(5)     NOT NULL,
    id_culture  VARCHAR(20) NOT NULL,
    PRIMARY KEY (id_favori),
    FOREIGN KEY (id_compte)  REFERENCES Compte (id_compte)        ON DELETE CASCADE,
    FOREIGN KEY (id_session) REFERENCES Session_Visiteur (id_session) ON DELETE CASCADE,
    FOREIGN KEY (id_commune) REFERENCES Dim_Commune (id_commune),
    FOREIGN KEY (id_culture) REFERENCES Dim_Culture (id_culture),
    -- un favori appartient a un compte OU a une session, jamais aux deux ni a aucun
    CHECK ((id_compte IS NULL) <> (id_session IS NULL))
);
```

Les `ON DELETE CASCADE` ne sont pas un détail technique : ils réalisent le
droit à l'effacement. Supprimer un compte supprime ses favoris dans la même
transaction, sans script de nettoyage à lancer à la main. De même, la purge
d'une session expirée emporte les favoris qui lui sont liés.

La contrainte `CHECK` garantit qu'aucun favori ne reste orphelin, donc
qu'aucune donnée n'échappe à la purge. Elle est appliquée à partir de
MySQL 8.0.16 ; les versions antérieures l'ignorent sans erreur.

## 6. Les droits des personnes

| Droit | Mise en œuvre | État au jalon 4 |
|---|---|---|
| Accès | La page `/compte` affiche l'e-mail, la date de création et la date de dernière visite | Réalisé |
| Rectification | L'adresse e-mail est modifiable depuis la même page, après vérification du mot de passe | Réalisé |
| Effacement | Un bouton « Supprimer mon compte » (route `/compte/supprimer`), après confirmation et vérification du mot de passe ; effet immédiat, sessions et favoris supprimés en cascade | Réalisé. Pour une demande hors interface : requête documentée dans `sql/07-purge-rgpd.sql` |
| Limitation | Sur demande à l'adresse de contact : le compte est gelé (plus d'utilisation des données) le temps de traiter une contestation | Prévu, procédure manuelle, non codé |
| Portabilité | Export JSON (`/compte/export`) : e-mail, date de création, date de dernière visite et favoris, sans l'empreinte du mot de passe | Réalisé |
| Opposition | Aucun cookie de suivi n'est posé. Les seuls cookies sont strictement nécessaires à la connexion et au formulaire | Sans objet pour le moment |
| Réclamation | Toute personne peut saisir la CNIL (cnil.fr) si elle estime que ses droits ne sont pas respectés | Information à afficher dans la page de la section 8 |

Les demandes qui ne passent pas par l'interface, par exemple quand
l'utilisateur ne peut plus se connecter, sont adressées à
[adresse de contact à compléter]. Nous y répondons dans un délai d'**un mois**,
comme le prévoit l'article 12.

Un visiteur sans compte n'a pas de démarche à faire. Effacer le cookie rend sa
session inutilisable : personne ne peut plus la relier à lui. La ligne
correspondante et ses favoris restent sur le serveur jusqu'à leur expiration,
puis sont supprimés automatiquement, au plus tard 30 jours après la création
de la session.

## 7. Mesures techniques

**Mots de passe.** Empreinte bcrypt avec sel, jamais de stockage en clair,
jamais de chiffrement réversible.

**Secrets.** Aucun identifiant de connexion dans le dépôt. Le fichier `.env`
est dans `.gitignore` depuis le jalon 0, et `.env.example` ne contient que
des noms de variables sans valeur.

**Transport.** HTTPS sur AlwaysData.

**Accès à la base.** AlwaysData interdit les connexions distantes à MySQL
sur le plan gratuit. Cette contrainte, qui nous gêne en développement, est
aussi une protection : la base n'est joignable que depuis le serveur.

**Purge.** Le script `sql/07-purge-rgpd.sql` est écrit, avec un test
`sql/07b-test-purge-rgpd.sql` annulé par un `ROLLBACK`. Il utilise
`UTC_TIMESTAMP()`, car l'application enregistre ses dates en UTC.

- **Fait par le script :** suppression des sessions dont `date_expiration`
  est dépassée (leurs favoris partent en cascade) et des fenêtres de
  limitation de tentatives expirées.
- **Comptes inactifs depuis plus de 24 mois :** le script ne fait que les
  lister. La suppression doit suivre un e-mail d'avertissement resté sans
  reconnexion pendant 30 jours. Cet e-mail n'est **pas réalisé** : aucun
  compte n'est supprimé automatiquement.
- **Planification :** la tâche planifiée AlwaysData qui lancerait le script
  chaque nuit **n'est pas encore configurée**. Elle reste à créer après
  validation par l'équipe.
- **Test :** `sql/07b-test-purge-rgpd.sql` a été exécuté le 18 décembre 2026
  par Seb sur une base locale MySQL 9.7.4 (Wamp), sans erreur SQL. Les
  compteurs affichés sont conformes à l'attendu (sessions, comptes, favoris,
  limites : 2/1/2/1 avant la purge, 1/1/1/0 après la purge automatique,
  0/0/0/0 après la suppression du compte), et le `ROLLBACK` laisse les
  tables vides. Il n'a pas encore été exécuté sur la base d'AlwaysData.

## 8. Mentions à afficher

Deux pages, prévues dans les maquettes sous « Mentions légales » et
« Données personnelles ». **Elles ne sont pas encore réalisées** : le
contact à afficher est à valider avec l'équipe. Contenu prévu :

- Le responsable du traitement. Dans ce cadre pédagogique, c'est
  l'établissement : l'Université Paris-Est Créteil (UPEC), dont dépend
  l'IUT de Créteil-Vitry (BUT Informatique, site de Vitry-sur-Seine).
  L'équipe projet en est le contact.
- L'hébergeur, obligatoire au titre de la LCEN : AlwaysData, avec sa raison
  sociale et son adresse.
- Quelles données, pour quoi, sur quelle base légale et combien de temps : ce
  que reprend le tableau de la section 3.
- Le cookie de session, sa finalité et sa durée.
- Comment exercer ses droits, l'adresse de contact, le délai de réponse et la
  possibilité de saisir la CNIL.
- L'attribution **CC BY 4.0** des données Open-Meteo, qui relève du droit
  d'auteur et non du RGPD, mais qui a sa place sur la même page.

## 9. Limite assumée

Ce document décrit une conception, dont une partie est maintenant codée (voir
la section 6), mais pas un traitement en production. Le projet est
pédagogique, il n'y a ni utilisateurs réels, ni registre des traitements au
sens de l'article 30, ni analyse d'impact.

Restent à faire, ou à confirmer, avant toute mise en service :

- l'e-mail d'avertissement avant la suppression d'un compte inactif ;
- la tâche planifiée de purge sur AlwaysData, et l'exécution du test de
  `sql/07b-test-purge-rgpd.sql` sur la base d'AlwaysData (il a été exécuté
  sur une base locale) ;
- les pages « Mentions légales » et « Données personnelles », avec le
  contact à valider ;
- la durée de conservation des journaux de l'hébergeur et l'adresse réelle
  vue par l'application sur AlwaysData (`remote_addr`), dont dépend la
  limitation des tentatives.

Si l'application devait être mise en service, trois points demanderaient un
examen :

- **La durée de conservation des comptes inactifs.** Les 24 mois retenus
  suivent les pratiques courantes, mais ils seraient à justifier.
- **L'hébergeur comme sous-traitant.** AlwaysData traite des données pour
  notre compte : c'est un sous-traitant au sens de l'article 28. Il faudrait
  vérifier que ses conditions générales contiennent bien les clauses de
  sous-traitance exigées.
- **La localisation des serveurs.** AlwaysData est une société française ;
  le pays d'hébergement des serveurs reste à confirmer :
  [à vérifier chez AlwaysData].
