-- =====================================================================
-- SAE 3.01 « Climat & Cultures » - equipe 9
-- Insertion des faits dans Fact_Indicateur.
--
-- Genere le 2026-11-30 par : python faits.py --sql
-- Ne pas modifier a la main : relancer la commande.
--
-- Ordre de chargement : 01-creation-base.sql, 02-insertion-dimensions.sql,
-- 03-tables-rgpd.sql, 04-agregation-region.sql, puis ce fichier.
-- Rejouable : le DELETE efface d'abord les faits des memes selections.
-- NULL = non calculable, jamais 0 par defaut.
-- =====================================================================

SET NAMES utf8mb4;

START TRANSACTION;

DELETE FROM Fact_Indicateur WHERE id_commune = '51454' AND id_culture = 'MAIS_GRAIN' AND id_horizon = 'PROJ_2041_2050';
DELETE FROM Fact_Indicateur WHERE id_commune = '51454' AND id_culture = 'VIGNE' AND id_horizon = 'PROJ_2041_2050';

INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'gdd', 2165.1, 'degres-jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'gel', 0.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'stress_thermique', 3.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'bilan_hydrique', -148.2, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'precipitations', 534.1, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'et0_hargreaves', 682.2, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'gdd', 2305.9, 'degres-jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'gel', 0.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'stress_thermique', 0.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'bilan_hydrique', -302.2, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'precipitations', 396.6, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'MAIS_GRAIN', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'et0_hargreaves', 698.8, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'gdd', 1295.9, 'degres-jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'gel', 1.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'gel_dormance', NULL, 'jours', NULL, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'stress_thermique', 3.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'bilan_hydrique', -148.2, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'precipitations', 534.1, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'MRI_AGCM3_2_S', 'et0_hargreaves', 682.2, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'gdd', 1431.7, 'degres-jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'gel', 0.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'gel_dormance', NULL, 'jours', NULL, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'stress_thermique', 0.0, 'jours', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'bilan_hydrique', -302.2, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'precipitations', 396.6, 'mm', 1, '2026-11-30');
INSERT INTO Fact_Indicateur (id_commune, id_culture, id_horizon, id_modele, indicateur, valeur, unite, nb_annees, date_calcul) VALUES ('51454', 'VIGNE', 'PROJ_2041_2050', 'CMCC_CM2_VHR4', 'et0_hargreaves', 698.8, 'mm', 1, '2026-11-30');

COMMIT;
