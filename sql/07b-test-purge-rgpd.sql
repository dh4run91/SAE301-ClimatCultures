-- =====================================================================
-- SAE 3.01 « Climat & Cultures » - equipe 9
-- Test de la purge RGPD (sql/07-purge-rgpd.sql)
--
-- Prerequis : sql/01, 02, 03 et 06-authentification.sql executes (il faut
-- une commune et une culture dans Dim_Commune et Dim_Culture).
-- Tout le test est annule par le ROLLBACK final : aucune donnee n'est
-- conservee. Les tables sont InnoDB, donc le ROLLBACK les couvre.
--
-- Trois lignes s'affichent. Resultat attendu :
--   avant                  : sessions 2, comptes 1, favoris 2, limites 1
--   apres purge auto       : sessions 1, comptes 1, favoris 1, limites 0
--     (la session expiree, son favori et la limite expiree ont disparu ;
--      le compte reste, car le script ne supprime pas les comptes)
--   apres suppression compte : sessions 0, comptes 0, favoris 0
--     (la suppression du compte emporte sa session et son favori)
-- =====================================================================

SET NAMES utf8mb4;

START TRANSACTION;

-- Une session de visiteur expiree depuis 10 jours, avec un favori
INSERT INTO Session_Visiteur (id_session, date_creation, date_expiration)
VALUES ('00000000-0000-4000-8000-0000000000aa',
        UTC_TIMESTAMP() - INTERVAL 40 DAY, UTC_TIMESTAMP() - INTERVAL 10 DAY);

INSERT INTO Favori (id_session, id_commune, id_culture)
SELECT '00000000-0000-4000-8000-0000000000aa', c.id_commune, u.id_culture
  FROM Dim_Commune c CROSS JOIN Dim_Culture u
 LIMIT 1;

-- Un compte inactif depuis 25 mois, avec une session encore valide
-- et un favori
INSERT INTO Compte (email, mot_de_passe, date_creation, derniere_visite)
VALUES ('test-purge@example.invalid', 'empreinte-factice',
        UTC_TIMESTAMP() - INTERVAL 30 MONTH, UTC_TIMESTAMP() - INTERVAL 25 MONTH);
SET @id_compte_test = LAST_INSERT_ID();

INSERT INTO Session_Visiteur (id_session, date_creation, date_expiration, id_compte)
VALUES ('00000000-0000-4000-8000-0000000000bb',
        UTC_TIMESTAMP() - INTERVAL 1 DAY, UTC_TIMESTAMP() + INTERVAL 29 DAY,
        @id_compte_test);

INSERT INTO Favori (id_compte, id_commune, id_culture)
SELECT @id_compte_test, c.id_commune, u.id_culture
  FROM Dim_Commune c CROSS JOIN Dim_Culture u
 LIMIT 1;

-- Une fenetre de limitation de tentatives deja expiree
INSERT INTO Auth_Limite (cle, expiration, tentatives)
VALUES (REPEAT('f', 64), UTC_TIMESTAMP() - INTERVAL 1 HOUR, 3);

-- Avant la purge
SELECT 'avant' AS moment,
       (SELECT COUNT(*) FROM Session_Visiteur
         WHERE id_session IN ('00000000-0000-4000-8000-0000000000aa',
                              '00000000-0000-4000-8000-0000000000bb')) AS sessions_test,
       (SELECT COUNT(*) FROM Compte WHERE id_compte = @id_compte_test) AS comptes_test,
       (SELECT COUNT(*) FROM Favori
         WHERE id_session = '00000000-0000-4000-8000-0000000000aa'
            OR id_compte = @id_compte_test) AS favoris_test,
       (SELECT COUNT(*) FROM Auth_Limite WHERE cle = REPEAT('f', 64)) AS limites_test;

-- La purge automatique (memes requetes que sql/07-purge-rgpd.sql)
DELETE FROM Session_Visiteur WHERE date_expiration <= UTC_TIMESTAMP();
DELETE FROM Auth_Limite WHERE expiration <= UTC_TIMESTAMP();

SELECT 'apres purge auto' AS moment,
       (SELECT COUNT(*) FROM Session_Visiteur
         WHERE id_session IN ('00000000-0000-4000-8000-0000000000aa',
                              '00000000-0000-4000-8000-0000000000bb')) AS sessions_test,
       (SELECT COUNT(*) FROM Compte WHERE id_compte = @id_compte_test) AS comptes_test,
       (SELECT COUNT(*) FROM Favori
         WHERE id_session = '00000000-0000-4000-8000-0000000000aa'
            OR id_compte = @id_compte_test) AS favoris_test,
       (SELECT COUNT(*) FROM Auth_Limite WHERE cle = REPEAT('f', 64)) AS limites_test;

-- Suppression du compte (comme le bouton « Supprimer mon compte »)
DELETE FROM Compte WHERE id_compte = @id_compte_test;

SELECT 'apres suppression compte' AS moment,
       (SELECT COUNT(*) FROM Session_Visiteur
         WHERE id_session IN ('00000000-0000-4000-8000-0000000000aa',
                              '00000000-0000-4000-8000-0000000000bb')) AS sessions_test,
       (SELECT COUNT(*) FROM Compte WHERE id_compte = @id_compte_test) AS comptes_test,
       (SELECT COUNT(*) FROM Favori
         WHERE id_session = '00000000-0000-4000-8000-0000000000aa'
            OR id_compte = @id_compte_test) AS favoris_test,
       (SELECT COUNT(*) FROM Auth_Limite WHERE cle = REPEAT('f', 64)) AS limites_test;

ROLLBACK;
