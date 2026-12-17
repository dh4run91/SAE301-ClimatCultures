-- Migration UNIQUE, après sql/03 déjà chargé. Ne supprime aucune donnée.
ALTER TABLE Session_Visiteur ADD COLUMN id_compte INT NULL,
    ADD CONSTRAINT fk_session_compte FOREIGN KEY (id_compte)
    REFERENCES Compte(id_compte) ON DELETE CASCADE;
CREATE TABLE Auth_Limite (
    cle CHAR(64) PRIMARY KEY,
    expiration DATETIME NOT NULL,
    tentatives INT UNSIGNED NOT NULL,
    INDEX idx_auth_expiration (expiration)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
