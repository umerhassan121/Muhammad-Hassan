#!/bin/sh
# Wholesale Step 9: aakhri jaanch ek hi command mein. Project folder (jahan manage.py hai) se chalayein:
#   sh scripts/wholesale_step9_check.sh
# Kuch fail ho to wahin ruk jata hai (set -e).
set -e
echo "== 1) Django check"
python manage.py check
echo "== 2) Koi migration missing to nahi"
python manage.py makemigrations --check --dry-run
echo "== 3) Pure tests (Django ke baghair)"
for t in test_order_status_rules_pure test_wholesale_pricing_pure test_credit_pure test_order_approval_pure \
         test_challan_rules_pure test_invoicing_rules_pure test_due_rules_pure test_wholesale_security_static; do
    python -I tests/$t.py
done
echo "== 4) Wholesale Django tests"
python manage.py test app.tests_suite.tests_order_cancel_reservation app.tests_suite.tests_wholesale_customer \
    app.tests_suite.tests_order_approval app.tests_suite.tests_wholesale_portal app.tests_suite.tests_challan_delivery \
    app.tests_suite.tests_partial_invoice app.tests_suite.tests_overdue_khata app.tests_suite.tests_wholesale_e2e \
    app.tests_suite.tests_retail_regression
echo "== 5) Poora test suite"
python manage.py test
echo "SAB THEEK: Step 9 jaanch pass."
