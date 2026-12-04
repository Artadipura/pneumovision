"""Client-facing input errors. Messages are shown to users, so they are in Indonesian."""


class InputError(Exception):
    status_code: int = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class PayloadTooLargeError(InputError):
    status_code = 413


class UnsupportedMediaTypeError(InputError):
    status_code = 415


class UnprocessableImageError(InputError):
    status_code = 422


class InvalidUploadError(InputError):
    status_code = 422
