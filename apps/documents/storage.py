from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateDocumentStorage(FileSystemStorage):
    def __init__(self, location=None, base_url=None, **kwargs):
        super().__init__(
            location=location or settings.PRIVATE_MEDIA_ROOT,
            base_url=base_url,
            **kwargs,
        )

    def url(self, name):
        raise ValueError('Private documents must be served through an access-checked view.')


private_document_storage = PrivateDocumentStorage()
