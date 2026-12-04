# GETMAN V1 Installation

## Environment

- Ubuntu 24.04
- Python 3.12
- MySQL 8.0
- Separate project directory: ~/getman

## Installation

Run:

    cd ~/getman
    bash install.sh

## Verification

Run:

    bash verify_install.sh

## Development server

Run:

    bash run_dev.sh

Then check:

    curl http://127.0.0.1:8100/api/health

## Database safety

Migration files are drafts.

Do not execute SQL migrations against production.

Use a separately approved isolated development database.

Do not copy GASMAN production secrets into GETMAN.
