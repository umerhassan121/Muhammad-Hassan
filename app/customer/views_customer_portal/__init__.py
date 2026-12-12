"""
Customer Portal Views — COMPLETE PROFESSIONAL VERSION
=======================================================
✅ Cart awareness
✅ Discount calculation
✅ Recently viewed tracking
✅ Live visitor count
✅ OTP countdown
✅ Search optimization with caching
✅ Category & Brand search
✅ Smart Search with Typo Correction
✅ Buy Now + Add to Cart
✅ REAL-TIME Admin Presence for Chat AI
✅ RATE LIMITING for chat
✅ Guest name auto-assign
✅ Attachment support
✅ Race condition safe
✅ Fresh chat threshold
✅ Manual "New Chat" support
✅ CustomerChatbot (NO business data)
✅ PROFESSIONAL DELIVERY SYSTEM:
    ✅ Admin configurable charges
    ✅ City-based pricing
    ✅ Express delivery option
    ✅ Free delivery progress
    ✅ Store pickup option
    ✅ Time estimates
"""

# Compatibility facade: every old name is still importable from the package root
# (urls, tests and other modules keep using `from ..customer import views_customer_portal`).
from .chat import (  # noqa: F401
    FRESH_CHAT_THRESHOLD_MINUTES, _get_or_create_conversation, chat_close, chat_get_messages,
    chat_new, chat_send_message, chat_typing, chat_unread_count,
)
from .delivery import (  # noqa: F401
    AREA_SESSION_KEY, DEFAULT_DELIVERY, calculate_delivery_charges, extract_city_from_address,
    get_delivery_area, get_delivery_options, get_delivery_settings, set_delivery_area,
)
from .search import (  # noqa: F401
    find_typo_correction, get_max_typo_distance, levenshtein_distance,
)
from .helpers import (  # noqa: F401
    _CAT_EMOJI, _alias_product_ids, _category_emoji, _home_categories, _home_masters, _home_tiles,
    _in_wishlist, _price_products, _wishlist_ids, calculate_cart_data, check_otp_verified,
    enrich_recently_viewed_with_prices, get_cart_count_value, get_client_ip, get_empty_customer,
    get_otp_remaining_seconds, get_product_final_price, store_closed_message,
)
from .home import (  # noqa: F401
    _club_cards, _home_nav, _home_reco, _home_reorder, shop_home,
)
from .product import (  # noqa: F401
    product_detail,
)
from .cart import (  # noqa: F401
    add_to_cart, buy_now, cart_view, remove_from_cart, set_delivery_type, update_cart,
)
from .checkout import (  # noqa: F401
    checkout, place_order,
)
from .api import (  # noqa: F401
    get_cart_count, get_live_visitors, get_otp_remaining_api,
)
from .orders import (  # noqa: F401
    _delivery_otp_for, _tip_ctx, cancel_order_customer, change_order_address, my_orders,
    order_detail_customer, order_success_page, track_order, update_delivery_address,
)
from .tracking import (  # noqa: F401
    customer_order_tracking, order_live_location, track_order_public,
)
from .guest_checkout import (  # noqa: F401
    guest_checkout_enabled, guest_checkout_page, place_guest_order,
)
