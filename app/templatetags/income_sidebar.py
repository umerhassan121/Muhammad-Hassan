"""Income Sources sidebar: live tree of the active sources (Service > Labour > Sabzi / Grocery ...).

Usage in sidebar.html:
    {% load income_sidebar %}
    {% income_sidebar_tree as isrc %}
    {% for s in isrc %} ... {{ s.name }} {{ s.depth }} {{ s.indent }} {{ s.pk }} {{ s.has_children }} {% endfor %}

One query. Never breaks the page: on any error it returns an empty list.
"""
from django import template

register = template.Library()

MAX_ROWS = 40   # keep the sidebar short; the Sources Dashboard shows everything


@register.simple_tag
def income_sidebar_tree():
    try:
        from app.models import IncomeSource
        from app.utils import income_tree as tree

        rows = {s.id: s for s in IncomeSource.objects.filter(is_active=True).only('id', 'name', 'parent_id', 'link_type')}
        # A child whose parent is inactive would be hidden by flatten_tree, so treat it as top level.
        pairs = ((s.id, s.parent_id if s.parent_id in rows else None) for s in rows.values())
        children_map = tree.build_children_map(pairs)
        names = {sid: s.name for sid, s in rows.items()}
        out = []
        for sid, depth in tree.flatten_tree(children_map, names)[:MAX_ROWS]:
            s = rows[sid]
            out.append({
                'pk': sid, 'name': s.name, 'depth': depth, 'indent': min(depth, 4) * 12,
                'has_children': bool(children_map.get(sid)),
                'auto': s.link_type != 'manual',
            })
        return out
    except Exception:
        return []
