"""Step 9 (Part 3A): app mein staff ke role. Jo API yahan nahi likhi wo staff ke liye band (naya endpoint khud khul na jaye)."""

MAIN_ONLY = {'api_staff', 'api_profile', 'api_password', 'api_account_delete'}

ORDERS = {
    'api_branches',
    'api_me', 'api_logout', 'api_push_token', 'api_dashboard', 'api_orders', 'api_orders_poll', 'api_order_detail',
    'api_order_track', 'api_assign_rider', 'api_order_action', 'api_pause', 'api_disputes', 'api_dispute_detail',
}
MANAGER = ORDERS | {
    'api_store_open', 'api_order_items', 'api_big_vehicle', 'api_item_schedule', 'api_menu_quality',
    'api_product_options', 'api_support', 'api_support_detail', 'api_deals', 'api_deal_end', 'api_promote',
    'api_performance', 'api_products', 'api_products_quick_update', 'api_product_toggle', 'api_product_form_data',
    'api_product_edit', 'api_create_master', 'api_stock', 'api_stock_adjust', 'api_stock_threshold',
    'api_stock_history', 'api_sales', 'api_sales_statement', 'api_sales_orders', 'api_sales_export',
    'api_rider_cash', 'api_rider_cash_action', 'api_coupons', 'api_coupon_edit', 'api_coupon_toggle',
    'api_coupon_delete', 'api_offers', 'api_offer_products', 'api_offer_edit', 'api_offer_toggle',
    'api_offer_delete', 'api_reviews', 'api_review_reply', 'api_customer_create',
    'api_customer_resend_link',
    'api_counter_sales', 'api_sale_returns', 'api_counter_sale_cancel', 'api_counter_customers', 'api_counter_customer_pay',
}


def api_allowed(role, name):
    if role == 'owner':
        return True
    return name in {'manager': MANAGER, 'orders': ORDERS}.get(role, set())
