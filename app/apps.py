from django.apps import AppConfig


class AppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'app'

    def ready(self):
        from django.db.models.signals import post_migrate
        from app.ledger.auto_setup import after_migrate
        post_migrate.connect(after_migrate, sender=self, dispatch_uid='ledger_auto_setup')
        import app.signals
        import app.security.signals_security  
        import app.ledger.signals_gl
        import app.customer.offers_signals
        import app.signals_income_repay
        import app.customer.stock_alerts
        import app.customer.wishlist_alerts
        import app.customer.order_status_emails   # customer ko order status email
        import app.customer.rider_push_signals    # rider ko push (order ready / assign)
        import app.customer.vendor_push_signals   # vendor ko push (stock kam / khatam)
        import app.customer.customer_push_signals # customer ko push (accept / reject / ready / rider / delivered)
        import app.customer.category_signals      # nayi Category -> master category (Gemini / keywords)
        from app.image_tools import connect_signals as _img_signals
        _img_signals()
