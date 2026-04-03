"""Parse dashboard query parameters (no HTTP response logic)."""

from school.models import AcademicTerm, Subject


def parse_threshold(raw, default: float, lo: float = 0.0, hi: float = 100.0) -> float:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def resolve_term_from_get(get):
    raw = get.get('term')
    if not raw:
        return None
    return AcademicTerm.objects.filter(pk=raw).first()


def selected_subject_ids_from_getlist(getlist):
    raw_subjects = getlist('subject')
    if raw_subjects:
        try:
            return [int(x) for x in raw_subjects]
        except ValueError:
            return []
    return list(Subject.objects.values_list('pk', flat=True))
