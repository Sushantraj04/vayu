import uuid
from datetime import datetime, timezone
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.core.security import get_password_hash, RolePermissions
from backend.app.models.user import User
from backend.app.models.station import Station
from backend.app.models.reading import StationReading
from backend.app.models.weather import WeatherSnapshot
from backend.app.models.hotspot import Hotspot


async def auto_seed_if_needed(session: AsyncSession) -> None:
    """
    Checks if the database is initialized with corridor stations.
    If empty (e.g. fresh ephemeral serverless deployment on Vercel),
    automatically populates default accounts, corridor stations, and telemetry.
    """
    try:
        stmt = select(func.count(Station.id))
        count = (await session.execute(stmt)).scalar() or 0
        if count > 0:
            return  # Already seeded
            
        logger.info("[Bootstrap] Empty database detected. Seeding corridor stations & accounts...")
        
        # 1. Seed Accounts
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

        # 2. Seed Corridor Stations & Initial Readings
        corridors_cfg = settings.get_corridors_config()
        now = datetime.now(timezone.utc)
        
        baseline_telemetry = {
            "Delhi-NCR": {"pm25": 451.0, "pm10": 55.5, "aqi": 481, "cat": "Severe", "wind_spd": 9.5, "wind_dir": 310.0, "blh": 180.0},
            "Ludhiana": {"pm25": 92.0, "pm10": 145.0, "aqi": 207, "cat": "Poor", "wind_spd": 14.2, "wind_dir": 305.0, "blh": 420.0},
            "Ambala": {"pm25": 115.0, "pm10": 178.0, "aqi": 283, "cat": "Poor", "wind_spd": 11.0, "wind_dir": 315.0, "blh": 360.0},
            "Agra": {"pm25": 165.0, "pm10": 240.0, "aqi": 335, "cat": "Very Poor", "wind_spd": 8.0, "wind_dir": 290.0, "blh": 250.0},
            "Kanpur": {"pm25": 195.0, "pm10": 290.0, "aqi": 358, "cat": "Very Poor", "wind_spd": 7.5, "wind_dir": 285.0, "blh": 220.0},
            "Lucknow": {"pm25": 142.0, "pm10": 210.0, "aqi": 317, "cat": "Very Poor", "wind_spd": 6.8, "wind_dir": 280.0, "blh": 290.0},
        }

        for c in corridors_cfg.get("corridors", []):
            for node in c.get("nodes", []):
                city_name = node["city"]
                ext_id = f"stn_{city_name.lower().replace(' ', '_').replace('-', '_')}"
                
                stn = Station(
                    external_id=ext_id,
                    name=f"{city_name} Central Reference Station",
                    city=city_name,
                    state=node.get("state", "India"),
                    latitude=node["lat"],
                    longitude=node["lon"],
                    elevation_m=node.get("elevation_m", 200.0),
                    is_active=True,
                    data_source="OpenAQ CPCB Reference",
                    is_stale=False,
                    last_sync=now
                )
                session.add(stn)
                await session.flush()
                
                # Attach PM2.5 and PM10 reading
                b = baseline_telemetry.get(city_name, {"pm25": 85.0, "pm10": 130.0, "aqi": 185, "cat": "Moderate", "wind_spd": 10.0, "wind_dir": 300.0, "blh": 350.0})
                
                r_pm25 = StationReading(
                    station_id=stn.id,
                    parameter="pm25",
                    value=b["pm25"],
                    unit="ug/m3",
                    timestamp=now,
                    data_origin="MEASURED",
                    aqi_value=b["aqi"],
                    aqi_category=b["cat"],
                    is_anomaly=False
                )
                r_pm10 = StationReading(
                    station_id=stn.id,
                    parameter="pm10",
                    value=b["pm10"],
                    unit="ug/m3",
                    timestamp=now,
                    data_origin="MEASURED",
                    aqi_value=b["aqi"],
                    aqi_category=b["cat"],
                    is_anomaly=False
                )
                session.add(r_pm25)
                session.add(r_pm10)
                
                # Weather snapshot
                ws = WeatherSnapshot(
                    station_id=stn.id,
                    city=city_name,
                    latitude=node["lat"],
                    longitude=node["lon"],
                    temperature_2m_c=24.5,
                    relative_humidity_2m_pct=62.0,
                    wind_speed_10m_kmh=b["wind_spd"],
                    wind_direction_10m_deg=b["wind_dir"],
                    surface_pressure_hpa=1012.0,
                    boundary_layer_height_m=b["blh"],
                    timestamp=now
                )
                session.add(ws)

        await session.commit()
        logger.info("[Bootstrap] Seeding completed successfully.")
    except Exception as e:
        logger.error(f"[Bootstrap Error] Auto-seeding failed: {e}")
        await session.rollback()
