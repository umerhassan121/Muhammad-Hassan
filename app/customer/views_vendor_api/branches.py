"""Step 9 (Part 4): branches list, nayi branch aur store switch (naya token). Rules web wale."""
from django.http import JsonResponse

from ..views_vendor_branches import _create_branch
from .core import _data, _err, _store_token, vendor_api


def _stores(request, profile):
    rec = request.vendor_staff
    if rec:
        return [rec.store] + list(rec.extra_stores.exclude(pk=rec.store_id))
    main = profile.parent if profile.parent_id else profile
    return [main] + list(main.branches.all())


@vendor_api(['GET', 'POST'])
def api_branches(request, profile):
    stores = _stores(request, profile)
    if request.method == 'POST':
        d = _data(request)
        if d.get('action') == 'switch':
            target = next((s for s in stores if str(s.pk) == str(d.get('id'))), None)
            if target is None:
                return _err('You do not have permission for this store.', 403, code='role')
            rec = request.vendor_staff
            if rec:
                token = _store_token(target, rec.user, {'sid': rec.pk})
            else:
                main = stores[0]
                token = _store_token(target, main.user, {'own': main.pk} if target.pk != main.pk else {})
            return JsonResponse({'ok': True, 'token': token})
        if d.get('action') != 'add' or request.vendor_staff:
            return _err('Invalid action.', 403)
        request.POST = d          # web wala _create_branch request.POST parhta hai
        error = _create_branch(request, stores[0])
        if error:
            return _err(error)
        stores = _stores(request, profile)
    return JsonResponse({'ok': True, 'can_add': request.vendor_staff is None, 'stores': [
        {'id': s.pk, 'name': s.business_name, 'city': s.city or '', 'active': s.pk == profile.pk} for s in stores]})
