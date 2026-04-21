from datetime import datetime

from sqlalchemy import BigInteger, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from hyperion.db import Base


class User(Base):
    """Authoritative record of every Steam account that has logged into Hyperion.

    Referenced from SECURITY.md §4.4 (authorization boundary) and §5.4
    (GDPR DELETE /me cascade root). `steam_id` is the natural primary key
    (Steam IDs are 64-bit integers); no surrogate UUID.
    """

    __tablename__ = "users"

    steam_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_login_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
