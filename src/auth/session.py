from typing import Optional, Dict, Any


class Session:
    _instance = None

    def __init__(self):
        self.user_id: Optional[int] = None
        self.username: Optional[str] = None
        self.full_name: Optional[str] = None
        self.role_name: Optional[str] = None
        self.is_admin: bool = False
        self.permissions: Dict[str, bool] = {}
        self.employee_id: Optional[int] = None

    @classmethod
    def get(cls):
        if cls._instance is None:
            cls._instance = Session()
        return cls._instance

    def set_user(self, user):
        self.user_id = user.id
        self.username = user.username
        self.full_name = user.full_name
        self.role_name = user.role.name if user.role else "Sem Cargo"
        self.is_admin = (self.role_name == "Administrador")
        self.permissions = user.role.permissions if user.role else {}
        self.employee_id = user.employee.id if user.employee else None

    def clear(self):
        self.user_id = None
        self.username = None
        self.full_name = None
        self.role_name = None
        self.is_admin = False
        self.permissions = {}
        self.employee_id = None

    def is_authenticated(self) -> bool:
        return self.user_id is not None

    def has_permission(self, key: str) -> bool:
        if self.is_admin:
            return True
        return bool(self.permissions.get(key, False))


def current_session() -> Session:
    return Session.get()

