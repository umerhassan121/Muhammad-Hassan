#!/usr/bin/env bash
# Step 11: apne system par (Django + settings.py ke saath) project root se chalayen.
# Sirf test DB use hoti hai. Live DB par migrate MAT chalayen jab tak backup na ho.
set -u
echo "== 1. check";                       python manage.py check
echo "== 2. makemigrations --check";      python manage.py makemigrations --check --dry-run   # abhi 0141 nahi bani, to yeh "changes detected" dikhayega
echo "== 3. Step 11 smoke (test DB)";     python manage.py test app.tests_suite.tests_step11_smoke -v 2
echo "== 4. A ka purana baseline";        python manage.py test tests -v 1
echo "== 5. Naye B tests";                python manage.py test app.tests_suite -v 1
