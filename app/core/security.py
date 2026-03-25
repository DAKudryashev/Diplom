import secrets


def generate_device_token() -> str:
    """32-bit token for device auth"""
    return secrets.token_urlsafe(32)