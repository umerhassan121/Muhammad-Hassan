from django.db import connection
c = connection.cursor()
print('DB:', connection.settings_dict['NAME'])
need = {
 'app_vendorprofile': [('is_dark_store', 'bool NOT NULL DEFAULT 0')],
 'app_product': [('gst_rate', 'decimal NULL')],
 'app_saleorderitem': [('gst_rate', 'decimal NOT NULL DEFAULT 0')],
 'app_saleorder': [('gst_amount', 'decimal NOT NULL DEFAULT 0')],
}
for t, cols in need.items():
    c.execute(f'PRAGMA table_info({t})')
    have = [r[1] for r in c.fetchall()]
    for name, ddl in cols:
        if name in have:
            print('ok    ', t, name)
        else:
            c.execute(f'ALTER TABLE {t} ADD COLUMN {name} {ddl}')
            print('ADDED ', t, name)
