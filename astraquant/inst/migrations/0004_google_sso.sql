-- Module 1: Google sign-in (OpenID Connect). Users are linked to a Google account by verified email.
ALTER TABLE users ADD COLUMN email TEXT;
CREATE UNIQUE INDEX ux_users_email ON users(email COLLATE NOCASE) WHERE email IS NOT NULL;
CREATE TABLE oauth_states (
  state TEXT PRIMARY KEY, nonce TEXT NOT NULL, code_verifier TEXT NOT NULL, redirect_uri TEXT NOT NULL,
  created_at TEXT NOT NULL, ip TEXT
);
