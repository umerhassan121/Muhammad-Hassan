#!/bin/sh
# Salesman Route Step 8: aakhri jaanch ek hi command mein. Project folder (jahan manage.py hai) se chalayein:
#   sh scripts/salesman_check.sh
# Kuch fail ho to wahin ruk jata hai (set -e).
set -e
echo "== 1) Django check"
python manage.py check
echo "== 2) Koi migration missing to nahi"
python manage.py makemigrations --check --dry-run
echo "== 3) Pure tests (Django ke baghair)"
for t in test_salesman_access_pure test_salesman_orders_pure test_order_approval_pure test_challan_rules_pure \
         test_wholesale_pricing_pure test_credit_pure test_salesman_i18n_pure test_salesman_auto_approve_pure test_salesman_commission_pure test_salesman_checkin_pure test_urls_package_pure; do
    python -I tests/$t.py
done
echo "== 4) Salesman Django tests"
python manage.py test app.tests_suite.tests_salesman_routes app.tests_suite.tests_salesman_access \
    app.tests_suite.tests_salesman_orders app.tests_suite.tests_salesman_pages app.tests_suite.tests_salesman_approval \
    app.tests_suite.tests_salesman_challan app.tests_suite.tests_salesman_report app.tests_suite.tests_salesman_e2e \
    app.tests_suite.tests_salesman_collections app.tests_suite.tests_salesman_auto_approve \
    app.tests_suite.tests_salesman_checkin
echo "== 5) Wholesale / retail Django tests (regression)"
python manage.py test app.tests_suite.tests_order_cancel_reservation app.tests_suite.tests_wholesale_customer \
    app.tests_suite.tests_order_approval app.tests_suite.tests_wholesale_portal app.tests_suite.tests_challan_delivery \
    app.tests_suite.tests_partial_invoice app.tests_suite.tests_overdue_khata app.tests_suite.tests_wholesale_e2e \
    app.tests_suite.tests_retail_regression
echo "== 6) Poora test suite"
python manage.py test
echo "SAB THEEK: Salesman jaanch pass."
