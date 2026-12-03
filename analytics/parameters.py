"""Parse dashboard query parameters (no HTTP response logic)."""

from school.models import Subject
from school.views.access import resolve_academic_term


def parse_threshold(raw, default: float, lo: float = 0.0, hi: float = 100.0) -> float:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def resolve_term_from_get(get):
    return resolve_academic_term(get.get('term'))


def selected_subject_ids_from_getlist(getlist, *, is_submitted: bool = False):
    raw_subjects = getlist('subject')
    if raw_subjects:
        ids = []
        for x in raw_subjects:
            try:
                ids.append(int(x))
            except (TypeError, ValueError):
                continue
        return ids
    if is_submitted:
        return []
    return list(Subject.objects.values_list('pk', flat=True))
