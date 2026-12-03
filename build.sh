#!/usr/bin/env bash
set -o errexit
pip install -r requirements.txt
# Generates migrations on first deploy if none are committed (commit them afterwards).
python manage.py makemigrations planner --noinput
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py seed_demo
