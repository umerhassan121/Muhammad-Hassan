"""search - part of views_customer_portal (split from the old single file; logic unchanged)."""

from django.core.cache import cache


def levenshtein_distance(a, b):
    if len(a) == 0:
        return len(b)
    if len(b) == 0:
        return len(a)
    
    previous_row = list(range(len(b) + 1))
    
    for i, ca in enumerate(a, 1):
        current_row = [i]
        for j, cb in enumerate(b, 1):
            insertions = previous_row[j] + 1
            deletions = current_row[j - 1] + 1
            substitutions = previous_row[j - 1] + (ca != cb)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    
    return previous_row[-1]


def get_max_typo_distance(length):
    if length <= 4:
        return 1
    elif length <= 7:
        return 2
    elif length <= 10:
        return 3
    else:
        return max(3, int(length * 0.3))


def find_typo_correction(query, max_suggestions=3):
    from ...models import Product
    
    if not query or len(query) < 3:
        return query, None
    
    query_lower = query.lower().strip()
    
    cache_key = 'all_product_words'
    all_words = cache.get(cache_key)
    
    if all_words is None:
        all_words_set = set()
        products = Product.objects.filter(is_active=True).select_related(
            'category', 'brand'
        ).values('name', 'category__name', 'brand__name')[:500]
        
        for p in products:
            for field in ['name', 'category__name', 'brand__name']:
                text = p.get(field, '') or ''
                for word in text.lower().split():
                    word = word.strip('.,-_/()[]:;!?')
                    if len(word) >= 2:
                        all_words_set.add(word)
        
        all_words = list(all_words_set)
        cache.set(cache_key, all_words, 3600)
    
    if query_lower in all_words:
        return query, None
    
    max_distance = get_max_typo_distance(len(query_lower))
    best_match = None
    best_distance = float('inf')
    
    for word in all_words:
        if abs(len(word) - len(query_lower)) > max_distance:
            continue
        
        is_prefix_match = word.startswith(query_lower[:min(3, len(query_lower))])
        distance = levenshtein_distance(query_lower, word)
        adjusted_distance = distance - 0.5 if is_prefix_match else distance
        
        if adjusted_distance < best_distance and distance <= max_distance:
            best_distance = adjusted_distance
            best_match = word
    
    if not best_match:
        for word in all_words:
            if word in query_lower or query_lower in word:
                if len(word) <= len(query_lower) + 2:
                    best_match = word
                    break
    
    if best_match:
        return best_match, query
    return query, None
