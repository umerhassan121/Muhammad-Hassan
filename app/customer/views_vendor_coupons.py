"""Vendor portal: apne store ke coupons (list, naya, on/off, delete). Model: app.models.Coupon (store = VendorProfile)."""
from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..decorators import vendor_login_required
from ..models import Coupon
from .vendor_access import get_vendor_profile

MAX_COUPONS = 50


class VendorCouponForm(forms.ModelForm):
    class Meta:
        model = Coupon
        fields = ['code', 'title', 'discount_type', 'value', 'max_discount', 'min_order', 'usage_limit',
                  'per_customer_limit', 'starts_on', 'ends_on', 'first_order_only', 'show_on_store']
        widgets = {'starts_on': forms.DateInput(attrs={'type': 'date'}),
                   'ends_on': forms.DateInput(attrs={'type': 'date'})}

    def clean_code(self):
        code = (self.cleaned_data.get('code') or '').strip().upper().replace(' ', '')
        if Coupon.objects.filter(code=code).exists():
            raise forms.ValidationError('Yeh code pehle se maujood hai.')
        return code

    def clean(self):
        d = super().clean()
        value = d.get('value')
        if value is not None and value <= 0:
            self.add_error('value', 'Value 0 se zyada honi chahiye.')
        elif value is not None and d.get('discount_type') == Coupon.TYPE_PERCENT and value > 100:
            self.add_error('value', 'Percent 100 se zyada nahi ho sakta.')
        for name in ('min_order', 'max_discount'):
            if d.get(name) is not None and d[name] < 0:
                self.add_error(name, 'Minus raqam nahi chalti.')
        if d.get('starts_on') and d.get('ends_on') and d['ends_on'] < d['starts_on']:
            self.add_error('ends_on', 'Khatam hone ki tareekh shuru se pehle hai.')
        return d


@vendor_login_required
def vendor_coupons(request):
    profile = get_vendor_profile(request.user)
    if not profile.is_approved:
        messages.error(request, 'Aap ka account abhi approve nahi hua.')
        return redirect('vendor_dashboard')
    form = VendorCouponForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if Coupon.objects.filter(store=profile).count() >= MAX_COUPONS:
            messages.error(request, 'Coupons ki hadd poori ho gayi. Purane delete karein.')
        else:
            coupon = form.save(commit=False)
            coupon.store = profile
            coupon.save()
            messages.success(request, f'Coupon {coupon.code} ban gaya.')
        return redirect('vendor_coupons')
    return render(request, 'customer_portal/vendor/coupons.html', {
        'form': form, 'coupons': Coupon.objects.filter(store=profile)})


@vendor_login_required
@require_POST
def vendor_coupon_toggle(request, pk):
    coupon = get_object_or_404(Coupon, pk=pk, store=get_vendor_profile(request.user))
    coupon.is_active = not coupon.is_active
    coupon.save(update_fields=['is_active'])
    return redirect('vendor_coupons')


@vendor_login_required
@require_POST
def vendor_coupon_delete(request, pk):
    coupon = get_object_or_404(Coupon, pk=pk, store=get_vendor_profile(request.user))
    if coupon.redemptions.exists():
        coupon.is_active = False
        coupon.save(update_fields=['is_active'])
        messages.info(request, f'{coupon.code} istemal ho chuka hai, is liye sirf band kiya.')
    else:
        coupon.delete()
        messages.success(request, 'Coupon delete ho gaya.')
    return redirect('vendor_coupons')
