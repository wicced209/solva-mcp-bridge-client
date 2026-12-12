# Security Policy

## The one rule that matters most

**Nobody maintaining this project will ever ask you for a seed phrase,
private key, password, or recovery code — not in an issue, not in a pull
request, not by email, not in chat.** Anyone who asks is not us. Never
paste a credential into an issue, a log, a screenshot, or a support
request, and never commit one to a repository.

## How credentials work here

- The compatibility bridge has no accounts and no API keys. Free tools need
  no credential at all.
- Paid tools use x402: the signed payment is the credential. These examples
  ship no signer and no key handling, so they cannot spend anything.
- If you extend the example to pay, read any payer credential from an
  environment variable at runtime only (see `.env.example`), sign locally
  with your own audited x402 library, and send only the signed payment
  header to the bridge. Keep `.env` files out of version control; the
  included `.gitignore` already excludes them.
- Verify the challenge before signing: check the amount, asset, network,
  and pay-to address in the challenge against the price stated in
  `tools/list`. An unpaid call is never charged, so there is no urgency to
  sign anything you have not checked.

## Scope

This repository is client-side example code only. It contains no
server-side source, no ledger data, no keys, and nothing about the private
Module Context Protocol beyond the statement that the bridge is a
compatibility surface into it.

## Reporting a vulnerability

If you find a security problem in this example code, please report it
privately to the repository owner through the hosting platform's private
vulnerability reporting, if enabled, rather than opening a public issue
with exploit details. Do not include any credential or seed material in a
report — a description of the flaw is enough.
