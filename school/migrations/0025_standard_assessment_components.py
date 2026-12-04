from decimal import Decimal

from django.db import migrations


def standardize_assessment_types(apps, schema_editor):
    AssessmentType = apps.get_model('school', 'AssessmentType')
    AssessmentRule = apps.get_model('school', 'AssessmentRule')
    db_alias = schema_editor.connection.alias

    for legacy, standard in [('Coursework', 'Exercise'), ('Final exam', 'Final Exam')]:
        old = AssessmentType.objects.using(db_alias).filter(name=legacy).first()
        if old and not AssessmentType.objects.using(db_alias).filter(name=standard).exists():
            old.name = standard
            old.save(update_fields=['name'])

    maxima = {'Exercise': Decimal('20.00'), 'Midterm': Decimal('30.00'), 'Final Exam': Decimal('50.00')}
    for name, maximum in maxima.items():
        component, _ = AssessmentType.objects.using(db_alias).get_or_create(
            name=name, defaults={'sort_order': list(maxima).index(name) + 1},
        )
        AssessmentRule.objects.using(db_alias).filter(assessment_type=component).update(max_points=maximum)


class Migration(migrations.Migration):
    dependencies = [('school', '0024_studentsemesterreview')]

    operations = [migrations.RunPython(standardize_assessment_types, migrations.RunPython.noop)]
