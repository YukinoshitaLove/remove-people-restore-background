# Security policy

## Supported version

Security fixes target the latest tagged release.

## Reporting a vulnerability

Before publishing the repository, enable GitHub private vulnerability reporting under **Settings → Security → Code security and analysis**. Report suspected path traversal, unsafe overwrite, secret leakage, archive ambiguity, dependency, or pixel-lock bypass issues through that private channel.

Do not include real user photographs, credentials, or other sensitive artifacts in a public issue. Provide a minimal synthetic reproducer and the affected version or commit.

## Scope boundaries

The included privacy-indicator scan is defense in depth, not a general secret detector. Reviewers must still inspect release and run archives before redistribution.
