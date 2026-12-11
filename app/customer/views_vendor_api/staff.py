"""Step 9 (Part 3B): owner app se staff sambhale. Rules web wali `views_vendor_staff` ke. Naye staff main store par."""
from django.contrib.auth.models import User
from django.db import transaction
from django.http import JsonResponse

from ...models import VendorStaff
from ..views_customer_auth import is_valid_phone, normalize_phone
from ..views_vendor_staff import MAX_STAFF, _owner_staff, _phone_taken, _pw_error
from .core import _data, _err, vendor_api


@vendor_api(['GET', 'POST'])
def api_staff(request, profile):
    if request.method == 'POST':
        d = _data(request)
        action = d.get('action')
        password = str(d.get('password') or '')
        if action == 'add':
            name = str(d.get('name') or '').strip()[:80]
            raw = str(d.get('phone') or '').strip()[:20]
            role = d.get('role')
            if len(name) < 2 or not is_valid_phone(raw) or role not in dict(VendorStaff.ROLE_CHOICES):
                return _err('Enter a name, a valid phone and a role.')
            phone = normalize_phone(raw)
            if _phone_taken(phone):
                return _err('This phone number is already in use.')
            err = _pw_error(password, (name, phone))
            if err:
                return _err(str(err))
            if _owner_staff(profile).count() >= MAX_STAFF:
                return _err(f'At most {MAX_STAFF} staff members.')
            with transaction.atomic():
                user = User.objects.create_user(username=f'vstaff_{profile.pk}_{phone.lstrip("+")}',
                                                password=password, first_name=name)
                VendorStaff.objects.create(store=profile, user=user, name=name, phone=phone, role=role)
        else:
            try:
                rec = _owner_staff(profile).filter(pk=int(d.get('id'))).first()
            except (TypeError, ValueError):
                rec = None
            if rec is None:
                return _err('Staff member not found.', 404, code='not_found')
            if action == 'toggle':
                rec.is_active = not rec.is_active
                rec.save(update_fields=['is_active'])
            elif action == 'role' and d.get('role') in dict(VendorStaff.ROLE_CHOICES):
                rec.role = d.get('role')
                rec.save(update_fields=['role'])
            elif action == 'password':
                err = _pw_error(password, (rec.name, rec.phone))
                if err:
                    return _err(str(err))
                rec.user.set_password(password)
                rec.user.save(update_fields=['password'])
                rec.push_tokens.all().delete()
            elif action == 'delete':
                with transaction.atomic():
                    user = rec.user
                    rec.delete()
                    user.delete()
            else:
                return _err('Invalid action.')
    return JsonResponse({'ok': True, 'staff': [
        {'id': r.pk, 'name': r.name, 'phone': r.phone, 'role': r.role, 'active': r.is_active}
        for r in _owner_staff(profile)]})
