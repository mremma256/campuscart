#!/usr/bin/env bash
# Build script for Render: install packages, collect static files, run migrations.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

# Load or refresh the demo users and listings (safe to run on every deploy).
python manage.py seed_demo

# Housekeeping: cancel unpaid orders and remind people about slow hand-overs.
python manage.py settle_payments
python manage.py cancel_unpaid_orders
python manage.py remind_handovers
