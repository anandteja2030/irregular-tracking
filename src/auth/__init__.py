"""Authentication, role-based permissions and operator audit (Stage 11).

No plaintext password is stored or logged. Accounts live in the same SQLite
database as the analysis records; secrets come from environment variables or
are generated once at first start, never from source code.
"""
