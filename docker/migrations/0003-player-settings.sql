-- A BLOB with a byte-length check also rejects oversized writes in non-strict mode.
CREATE TABLE IF NOT EXISTS jamera_account_settings (
    account_id INT UNSIGNED NOT NULL PRIMARY KEY,
    document BLOB NOT NULL,
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    CONSTRAINT jamera_account_settings_size CHECK (OCTET_LENGTH(document) <= 4096),
    CONSTRAINT jamera_account_settings_owner FOREIGN KEY (account_id)
        REFERENCES accounts(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS jamera_character_settings (
    character_id INT UNSIGNED NOT NULL PRIMARY KEY,
    document BLOB NOT NULL,
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    CONSTRAINT jamera_character_settings_size CHECK (OCTET_LENGTH(document) <= 4096),
    CONSTRAINT jamera_character_settings_owner FOREIGN KEY (character_id)
        REFERENCES players(id) ON DELETE CASCADE
) ENGINE=InnoDB;
