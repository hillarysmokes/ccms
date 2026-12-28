from django.db import migrations


def preserve_inactive_students(apps, schema_editor):
    Student = apps.get_model('admissions', 'Student')
    database = schema_editor.connection.alias
    Student.objects.using(database).filter(active=False).update(status='suspended')


class Migration(migrations.Migration):

    dependencies = [
        ('admissions', '0003_alter_student_photograph'),
    ]

    operations = [
        migrations.RunPython(preserve_inactive_students, migrations.RunPython.noop),
    ]
