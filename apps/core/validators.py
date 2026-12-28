from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


MAX_PRIVATE_DOCUMENT_SIZE = 10 * 1024 * 1024
MAX_IMAGE_SIZE = 5 * 1024 * 1024


def validate_document_upload(upload):
    if upload.size > MAX_PRIVATE_DOCUMENT_SIZE:
        raise ValidationError(_('Documents must be 10 MB or smaller.'))


def validate_image_upload(upload):
    if upload.size > MAX_IMAGE_SIZE:
        raise ValidationError(_('Images must be 5 MB or smaller.'))
