"""Step 9 (Part 2): Vendor documents. Rules web wali `views_vendor_documents` / `vendor_docs` hi hain. Koi migration nahi."""
import logging
import mimetypes

from django.db import transaction
from django.http import FileResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone

from ...models import VendorDocument
from .. import vendor_docs
from ..vendor_access import role_can_open, vendor_role
from ..views_rider_onboarding import NUMBER_RE, _clean_doc_file, _parse_date
from ..views_vendor_documents import legal_profile
from .core import _err, vendor_api

logger = logging.getLogger(__name__)


def _denied(profile):
    if role_can_open(vendor_role(profile.user) or 'owner', 'vendor_documents'):
        return None
    return _err('Documents sirf owner dekh sakta hai.', 403, code='role')


def _payload(store, message=''):
    docs = {d.kind: d for d in store.documents.all()}
    today = timezone.localdate()
    items = []
    for kind, label, needs_exp, needs_num, required in vendor_docs.KINDS:
        d = docs.get(kind)
        items.append({
            'kind': kind, 'label': label, 'needs_exp': needs_exp, 'needs_num': needs_num, 'required': required,
            'id': d.pk if d else 0, 'status': d.status if d else '', 'number': (d.number or '') if d else '',
            'expiry': d.expiry.isoformat() if d and d.expiry else '',
            'expired': bool(d and d.expiry and d.expiry < today),
            'reason': (d.reject_reason or '') if d else '',
            'is_pdf': bool(d and d.file.name.lower().endswith('.pdf')),
        })
    return JsonResponse({'ok': True, 'items': items, 'message': message})


@vendor_api(['GET', 'POST'])
def api_documents(request, profile):
    denied = _denied(profile)
    if denied:
        return denied
    store = legal_profile(profile)
    if request.method == 'GET':
        return _payload(store)
    kind = request.POST.get('kind', '')
    label = vendor_docs.KIND_LABELS.get(kind)
    number = (request.POST.get('number') or '').strip()
    expiry = _parse_date(request.POST.get('expiry'))
    if not label:
        return _err('Document ki qisam ghalat hai.')
    if kind in vendor_docs.NEEDS_NUMBER and not NUMBER_RE.match(number):
        return _err(f'{label}: number likhein (3-40 harf ya hindse).')
    if kind in vendor_docs.NEEDS_EXPIRY and (not expiry or expiry <= timezone.localdate()):
        return _err(f'{label}: aage ki expiry date chunein.')
    try:
        f = _clean_doc_file(request.FILES.get('image'))
    except ValueError as exc:
        return _err(str(exc))
    number = number if kind in vendor_docs.NEEDS_NUMBER else ''
    expiry = expiry if kind in vendor_docs.NEEDS_EXPIRY else None
    with transaction.atomic():
        doc = VendorDocument.objects.select_for_update().filter(store=store, kind=kind).first()
        if doc:
            old_storage, old_name = doc.file.storage, doc.file.name
            doc.file, doc.number, doc.expiry = f, number, expiry
            doc.status, doc.reject_reason, doc.reviewed_by, doc.reviewed_at = 'pending', '', None, None
            doc.save()
            transaction.on_commit(lambda: old_storage.delete(old_name))
        else:
            VendorDocument.objects.create(store=store, kind=kind, file=f, number=number, expiry=expiry)
    try:
        from ...utils.admin_alerts import notify_admins
        notify_admins('vendor_docs_uploaded', {'business': store.business_name, 'document': label, 'store_id': store.pk},
                      link=reverse('vendor_documents_review', args=[store.pk]))
    except Exception:
        logger.exception('document upload: admin alert failed (store=%s)', store.pk)
    return _payload(store, f'{label} upload ho gaya. Team review karegi.')


@vendor_api(['GET'])
def api_document_file(request, profile, pk):
    denied = _denied(profile)
    if denied:
        return denied
    doc = legal_profile(profile).documents.filter(pk=pk).first()
    if doc is None:
        return _err('Document nahi mila.', 404, code='not_found')
    try:
        fh = doc.file.open('rb')
    except Exception:
        return _err('File nahi mili.', 404, code='not_found')
    return FileResponse(fh, content_type=mimetypes.guess_type(doc.file.name)[0] or 'application/octet-stream')
