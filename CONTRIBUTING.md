# Contributing

Contributions are welcome, especially additional read-only device parsing,
tests, and documentation.

## Safety requirements

- Do not add switching, control, service-call, raw RPC, arbitrary URL, or
  arbitrary Home Assistant command functionality.
- New device operations must be exact, documented read methods and must be
  covered by tests proving denied requests never reach the transport.
- Never commit real tokens, credentials, device inventories, MAC addresses,
  hostnames, or private deployment details.
- Preserve recursive secret redaction and response-size limits.

## Testing

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```
