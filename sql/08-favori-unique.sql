-- Issue #140 : un compte ne peut pas enregistrer deux fois la meme analyse.
-- A importer UNE SEULE FOIS dans la base (phpMyAdmin, onglet Importer).
-- Retour en arriere : ALTER TABLE Favori DROP INDEX uq_favori_compte;
SET NAMES utf8mb4;

-- Garde le favori le plus ancien si des doublons existent deja.
DELETE f1 FROM Favori f1
JOIN Favori f2 ON f1.id_compte = f2.id_compte
              AND f1.id_commune = f2.id_commune
              AND f1.id_culture = f2.id_culture
              AND f1.id_favori > f2.id_favori;

-- Les favoris d'une session (id_compte NULL) ne sont pas concernes : NULL n'est jamais egal a NULL.
ALTER TABLE Favori
    ADD UNIQUE KEY uq_favori_compte (id_compte, id_commune, id_culture);
