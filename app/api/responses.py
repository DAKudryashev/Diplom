from fastapi import status

# Успешные ответы
OK = {status.HTTP_200_OK: {"description": "Successful operation"}}
CREATED = {status.HTTP_201_CREATED: {"description": "Resource created"}}
NO_CONTENT = {status.HTTP_204_NO_CONTENT: {"description": "Operation successful, no content"}}

# Клиентские ошибки
BAD_REQUEST = {status.HTTP_400_BAD_REQUEST: {"description": "Bad request"}}
UNAUTHORIZED = {status.HTTP_401_UNAUTHORIZED: {"description": "Invalid credentials"}}
FORBIDDEN = {status.HTTP_403_FORBIDDEN: {"description": "Access forbidden"}}
NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"description": "Resource not found"}}
CONFLICT = {status.HTTP_409_CONFLICT: {"description": "Conflict"}}
VALIDATION_ERROR = {status.HTTP_422_UNPROCESSABLE_ENTITY: {"description": "Validation error"}}

# Серверные ошибки
INTERNAL_ERROR = {status.HTTP_500_INTERNAL_SERVER_ERROR: {"description": "Unexpected storage configuration"}}
