"""Salesman item 3: Admin ka wasooli verify page (pending wasooliyan, Verify / Reject, rasid)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ...i18n.server_t import tr
from ...models import CompanyInfo
from ...models.trade.routes import SalesmanCollection
from ...security.permissions import perm_required
from ...utils.salesman_collections import CollectionError, reject_collection, verify_collection

PERM = 'verify_salesman_collections'
STATUSES = ('pending', 'verified', 'rejected')


@login_required
@perm_required(PERM)
def collections_admin(request):
    status = request.GET.get('status', 'pending')
    qs = SalesmanCollection.objects.select_related('customer', 'salesman', 'verified_by')
    if status in STATUSES:
        qs = qs.filter(status=status)
    else:
        status = 'all'
    page = Paginator(qs.order_by('-created_at', '-id'), 25).get_page(request.GET.get('page', 1))
    company = CompanyInfo.objects.first()
    counts = {s: SalesmanCollection.objects.filter(status=s).count() for s in STATUSES}
    return render(request, 'salesman/admin_collections.html', {
        'company_name': company.name if company else 'ERP System',
        'page_obj': page, 'status': status, 'counts': counts})


@login_required
@perm_required(PERM)
@require_POST
def collection_verify(request, pk):
    collection = get_object_or_404(SalesmanCollection, pk=pk)
    try:
        verify_collection(collection, request.user)
        messages.success(request, tr(request, 'Collection {} verified, ledger updated.'.format(collection.receipt_no)))
    except CollectionError as exc:
        messages.error(request, tr(request, str(exc)))
    return redirect('sm_collections_admin')


@login_required
@perm_required(PERM)
@require_POST
def collection_reject(request, pk):
    collection = get_object_or_404(SalesmanCollection, pk=pk)
    try:
        reject_collection(collection, request.user, request.POST.get('reason', ''))
        messages.success(request, tr(request, 'Collection {} rejected.'.format(collection.receipt_no)))
    except CollectionError as exc:
        messages.error(request, tr(request, str(exc)))
    return redirect('sm_collections_admin')


@login_required
@perm_required(PERM)
def collection_receipt_admin(request, pk):
    from django.urls import reverse
    collection = get_object_or_404(
        SalesmanCollection.objects.select_related('customer', 'salesman', 'route'), pk=pk)
    company = CompanyInfo.objects.first()
    return render(request, 'salesman/collection_receipt.html', {
        'c': collection, 'company': company, 'company_name': company.name if company else '',
        'back_url': reverse('sm_collections_admin')})
