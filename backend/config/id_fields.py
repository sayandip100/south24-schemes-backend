from rest_framework import serializers

from .public_ids import decrypt_id, encrypt_id


class EncryptedIDField(serializers.Field):
    default_error_messages = {"invalid": "Provide a valid encrypted identifier returned by the API."}

    def __init__(self, resource, **kwargs):
        self.resource = resource
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        try:
            return decrypt_id(data, self.resource)
        except ValueError:
            self.fail("invalid")

    def to_representation(self, value):
        return encrypt_id(value, self.resource)
