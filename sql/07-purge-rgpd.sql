-- =====================================================================
-- SAE 3.01 « Climat & Cultures » - equipe 9
-- Purge RGPD : duree de conservation et effacement
--
-- Applique la section 7 de docs/CONCEPTION-RGPD.md.
-- A executer apres sql/03 et sql/06-authentification.sql.
-- Pour verifier le comportement sans toucher aux vraies donnees :
-- sql/07b-test-purge-rgpd.sql (tout est annule par un ROLLBACK).
--
-- Les dates de l'application sont enregistrees en UTC (dev/comptes.py,
-- fonction maintenant()). Ce script utilise donc UTC_TIMESTAMP() et non
-- NOW(), qui suit le fuseau du serveur.
--
-- CE QUE LE SCRIPT FAIT SEUL
--   1. supprime les sessions expirees (30 jours) ; leurs favoris partent
--      avec elles (ON DELETE CASCADE) ;
--   2. supprime les fenetres de limitation de tentatives expirees
--      (table Auth_Limite, cle pseudonymisee).
--
-- CE QUE LE SCRIPT NE FAIT PAS
--   Il ne supprime PAS les comptes inactifs. Le document de conception
--   prevoit un e-mail d'avertissement, puis 30 jours sans reconnexion,
--   avant toute suppression. Cet e-mail n'est pas realise, et
--   docs/authentification-j4.md demande de ne pas supprimer de compte
--   automatiquement sans cette procedure. Le script se contente donc de
--   LISTER les comptes concernes (identifiant et dates, sans e-mail).
-- =====================================================================

SET NAMES utf8mb4;

START TRANSACTION;

-- Ce qui va etre purge (a lire dans le journal de la tache planifiee)
SELECT COUNT(*) AS sessions_expirees
  FROM Session_Visiteur
 WHERE date_expiration <= UTC_TIMESTAMP();

SELECT COUNT(*) AS limites_expirees
  FROM Auth_Limite
 WHERE expiration <= UTC_TIMESTAMP();

-- 1. Sessions expirees (leurs favoris partent en cascade)
DELETE FROM Session_Visiteur
 WHERE date_expiration <= UTC_TIMESTAMP();

-- 2. Fenetres de limitation expirees
DELETE FROM Auth_Limite
 WHERE expiration <= UTC_TIMESTAMP();

COMMIT;


-- ---------------------------------------------------------------------
-- Comptes inactifs depuis plus de 24 mois : LISTE SEULEMENT.
-- Un compte jamais reconnecte est compte depuis sa creation.
-- Aucun e-mail n'est affiche : pour prevenir la personne, lire l'adresse
-- a la main (phpMyAdmin) avec cet identifiant.
-- ---------------------------------------------------------------------
SELECT id_compte, date_creation, derniere_visite
  FROM Compte
 WHERE COALESCE(derniere_visite, date_creation)
       < UTC_TIMESTAMP() - INTERVAL 24 MONTH
 ORDER BY id_compte;


-- ---------------------------------------------------------------------
-- Suppression d'un compte, apres avertissement ou sur demande.
-- Depuis l'interface, la personne le fait elle-meme avec « Supprimer mon
-- compte » (route /compte/supprimer). Cette requete sert aux demandes
-- qui ne passent pas par l'interface. Remplacer le numero.
-- Les sessions et les favoris du compte partent en cascade.
--
--   SET @id_compte = 123;
--   DELETE FROM Compte WHERE id_compte = @id_compte;
--
-- Verification : ces deux requetes doivent renvoyer 0 ligne.
--   SELECT * FROM Favori WHERE id_compte = @id_compte;
--   SELECT * FROM Session_Visiteur WHERE id_compte = @id_compte;
-- ---------------------------------------------------------------------
