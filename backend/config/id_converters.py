from .public_ids import TOKEN_PATTERN, decrypt_id, encrypt_id


class EncryptedIDConverter:
    regex = TOKEN_PATTERN
    resource = "record"

    def to_python(self, value):
        return decrypt_id(value, self.resource)

    def to_url(self, value):
        if isinstance(value, str):
            decrypt_id(value, self.resource)
            return value
        return encrypt_id(value, self.resource)


class SchemeIDConverter(EncryptedIDConverter):
    resource = "scheme"


class ProjectIDConverter(EncryptedIDConverter):
    resource = "project"


class EntryIDConverter(EncryptedIDConverter):
    resource = "entry"


class VersionIDConverter(EncryptedIDConverter):
    resource = "form_version"


class PeriodIDConverter(EncryptedIDConverter):
    resource = "period"


class DepartmentIDConverter(EncryptedIDConverter):
    resource = "department"


class UnitIDConverter(EncryptedIDConverter):
    resource = "unit"


class UserIDConverter(EncryptedIDConverter):
    resource = "user"


class AssignmentIDConverter(EncryptedIDConverter):
    resource = "assignment"


class TemplateIDConverter(EncryptedIDConverter):
    resource = "template"


class FieldIDConverter(EncryptedIDConverter):
    resource = "field"
