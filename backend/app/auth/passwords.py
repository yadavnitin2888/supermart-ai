from passlib.context import CryptContext

_context = CryptContext(schemes=["bcrypt"])


def hash_password(password: str) -> str:
    return _context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _context.verify(password, hashed)
