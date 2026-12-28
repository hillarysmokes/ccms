from django.utils.text import slugify


def unique_slug(instance, value, field_name='slug'):
    field = instance._meta.get_field(field_name)
    base = slugify(value) or instance._meta.model_name
    max_length = field.max_length or len(base)
    number = 1

    while True:
        suffix = '' if number == 1 else f'-{number}'
        candidate = f'{base[:max_length - len(suffix)]}{suffix}'
        queryset = instance.__class__._default_manager.filter(
            **{field_name: candidate}
        )
        if instance.pk:
            queryset = queryset.exclude(pk=instance.pk)
        if not queryset.exists():
            return candidate
        number += 1
