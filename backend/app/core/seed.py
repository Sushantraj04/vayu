from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.security import get_password_hash, RolePermissions
from backend.app.models.user import User
from backend.app.models.station import Station


async def auto_seed_if_needed(session: AsyncSession) -> None:
    """Register the corridor locations. Only ingestion may populate readings."""
    if await session.scalar(select(Station.id).limit(1)):
        return

    if settings.ENVIRONMENT == "development" and not await session.scalar(select(User.id).limit(1)):
        users_to_seed = [
            {
                "email": "admin@vayu-net.org",
                "password": "AdminPassword123!",
                "full_name": "System Administrator",
                "role": RolePermissions.ADMIN,
            },
            {
                "email": "authority@vayu-net.org",
                "password": "AuthorityPassword123!",
                "full_name": "Air Quality Emergency Authority",
                "role": RolePermissions.AUTHORITY,
            },
            {
                "email": "analyst@vayu-net.org",
                "password": "AnalystPassword123!",
                "full_name": "Atmospheric Modeler",
                "role": RolePermissions.ANALYST,
            }
        ]

        for u in users_to_seed:
            user = User(
                email=u["email"],
                hashed_password=get_password_hash(u["password"]),
                full_name=u["full_name"],
                role=u["role"],
                is_active=True
            )
            session.add(user)

    for corridor in settings.get_corridors_config()["corridors"]:
        for node in corridor["nodes"]:
            city = node["city"]
            session.add(Station(
                external_id=f"stn_{city.lower().replace(' ', '_').replace('-', '_')}",
                name=f"{city} Central Reference Station",
                city=city,
                state=node["state"],
                latitude=node["lat"],
                longitude=node["lon"],
                elevation_m=node.get("elevation_m"),
                is_active=True,
                data_source="Awaiting first sync",
                is_stale=True,
            ))

    await session.commit()
