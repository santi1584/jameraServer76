-- 0 keeps the configured legacy PasswordType, including hash-looking literal passwords.
-- 1 holds an Argon2id encoding in the existing 255-character password column.
ALTER TABLE accounts
    ADD COLUMN IF NOT EXISTS password_scheme TINYINT UNSIGNED NOT NULL DEFAULT 0;
