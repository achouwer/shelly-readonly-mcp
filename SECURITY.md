# Security Policy

## Reporting a vulnerability

Do not open a public issue containing tokens, passwords, private IP inventories,
device identifiers, or exploit details. Use the repository owner's private
security reporting channel when available.

## Important limitations

- A Home Assistant long-lived token is a bearer credential and is not made
  read-only by this project.
- The token inherits the permissions of the Home Assistant user that created it.
- Use a dedicated non-administrator, local-only user and revoke the token if the
  Docker host or secret file may have been compromised.
- This server is designed for trusted local networks. It does not implement MCP
  authentication and must not be exposed directly to the internet.
- Read-only device configuration can still contain sensitive network metadata;
  known secrets are redacted, but operators should review output before sharing.

## Secret handling

- Keep the token outside the repository with mode `600`.
- Mount it through Docker Compose secrets.
- Never store it in `.env`, Compose YAML, images, logs, issue reports, or cache.
- Rotate and revoke tokens through the Home Assistant user profile.
