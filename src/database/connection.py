from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.engine import Engine
from src.config import DB_URL, DEFAULT_ROLES
from src.database.models import Base, Role, ServiceCatalog, SystemSetting

# Configure SQLite engine with foreign keys enabled
engine = create_engine(DB_URL, echo=False, connect_args={"check_same_thread": False})

@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)


@contextmanager
def get_db():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def has_admin_user() -> bool:
    """Check if at least one active administrator user exists in database."""
    from src.database.models import User
    try:
        with get_db() as session:
            admin_role = session.query(Role).filter_by(name="Administrador").first()
            if not admin_role:
                return False
            count = session.query(User).filter(
                User.role_id == admin_role.id,
                User.active == True
            ).count()
            return count > 0
    except Exception:
        return False


def check_migrations():
    """Ensure SQLite schema has newest columns without losing existing records."""
    from sqlalchemy import text
    with engine.connect() as conn:
        try:
            res = conn.execute(text("PRAGMA table_info(clients)")).fetchall()
            col_names = [row[1] for row in res]
            if col_names and "photo_path" not in col_names:
                conn.execute(text("ALTER TABLE clients ADD COLUMN photo_path VARCHAR(500)"))
                conn.commit()
        except Exception:
            pass

        try:
            res = conn.execute(text("PRAGMA table_info(jewelries)")).fetchall()
            col_names = [row[1] for row in res]
            if col_names and "photo_path" not in col_names:
                conn.execute(text("ALTER TABLE jewelries ADD COLUMN photo_path VARCHAR(500)"))
                conn.commit()
        except Exception:
            pass

        try:
            res = conn.execute(text("PRAGMA table_info(users)")).fetchall()
            col_names = [row[1] for row in res]
            if col_names:
                if "approval_status" not in col_names:
                    conn.execute(text("ALTER TABLE users ADD COLUMN approval_status VARCHAR(30) DEFAULT 'APPROVED'"))
                    conn.commit()
                if "approval_notes" not in col_names:
                    conn.execute(text("ALTER TABLE users ADD COLUMN approval_notes TEXT"))
                    conn.commit()
                if "requested_role" not in col_names:
                    conn.execute(text("ALTER TABLE users ADD COLUMN requested_role VARCHAR(80)"))
                    conn.commit()
        except Exception:
            pass


def init_db():
    Base.metadata.create_all(bind=engine)
    check_migrations()
    
    with get_db() as session:
        # 1. Initialize Default Roles
        for role_data in DEFAULT_ROLES:
            existing = session.query(Role).filter_by(name=role_data["name"]).first()
            if not existing:
                r = Role(
                    name=role_data["name"],
                    description=role_data["description"],
                    is_system=role_data["is_system"]
                )
                r.permissions = role_data["permissions"]
                session.add(r)
        
        # 2. Initialize Default Service Catalog if empty
        if session.query(ServiceCatalog).count() == 0:
            default_services = [
                {
                    "name": "Tatuagem Comercial / Flash",
                    "category": "Tatuagem",
                    "description": "Tatuagem até 7cm com traço fino ou preenchimento básico",
                    "default_price": 250.0,
                    "estimated_duration_min": 60,
                    "default_commission_rate": 50.0,
                    "enabled_roles": "Tatuador"
                },
                {
                    "name": "Tatuagem Personalizada Média",
                    "category": "Tatuagem",
                    "description": "Criação exclusiva com sombreamento ou cores até 15cm",
                    "default_price": 600.0,
                    "estimated_duration_min": 150,
                    "default_commission_rate": 50.0,
                    "enabled_roles": "Tatuador"
                },
                {
                    "name": "Sessão de Fechamento",
                    "category": "Tatuagem",
                    "description": "Sessão completa (4 a 5 horas) para grandes projetos e fechamentos",
                    "default_price": 1200.0,
                    "estimated_duration_min": 300,
                    "default_commission_rate": 50.0,
                    "enabled_roles": "Tatuador"
                },
                {
                    "name": "Retoque de Tatuagem",
                    "category": "Retoque",
                    "description": "Retoque de pigmento e ajuste de traços pós-cicatrização",
                    "default_price": 100.0,
                    "estimated_duration_min": 45,
                    "default_commission_rate": 50.0,
                    "enabled_roles": "Tatuador"
                },
                {
                    "name": "Perfuração de Lóbulo / Hélice (Orelha)",
                    "category": "Piercing",
                    "description": "Perfuração asséptica com agulha descartável/cateter e aplicação",
                    "default_price": 90.0,
                    "estimated_duration_min": 30,
                    "default_commission_rate": 45.0,
                    "enabled_roles": "Piercer"
                },
                {
                    "name": "Perfuração Nostril / Septo (Nariz)",
                    "category": "Piercing",
                    "description": "Perfuração nasal e colocação de joia básica inicial",
                    "default_price": 100.0,
                    "estimated_duration_min": 30,
                    "default_commission_rate": 45.0,
                    "enabled_roles": "Piercer"
                },
                {
                    "name": "Perfuração Umbigo / Mamilo",
                    "category": "Piercing",
                    "description": "Perfuração corporal com técnica asséptica e materiais biocompatíveis",
                    "default_price": 120.0,
                    "estimated_duration_min": 40,
                    "default_commission_rate": 45.0,
                    "enabled_roles": "Piercer"
                },
                {
                    "name": "Troca de Joia e Assepsia",
                    "category": "Troca de joia",
                    "description": "Higienização, esterilização e substituição da joia do cliente",
                    "default_price": 40.0,
                    "estimated_duration_min": 20,
                    "default_commission_rate": 40.0,
                    "enabled_roles": "Piercer"
                },
            ]
            for s in default_services:
                session.add(ServiceCatalog(**s))

        # 3. Initialize default system settings
        settings_defaults = {
            "studio_name": "Tatoolog Tattoo & Piercing Studio",
            "studio_cnpj": "00.000.000/0001-00",
            "studio_phone": "(11) 99999-8888",
            "studio_address": "Rua das Artes, 100 - Centro",
            "studio_email": "contato@tatoologstudio.com.br",
            "backup_auto_enabled": "true",
            "backup_days_interval": "7",
            "max_login_attempts": "5",
            "lockout_minutes": "15"
        }
        for k, v in settings_defaults.items():
            if not session.query(SystemSetting).filter_by(key=k).first():
                session.add(SystemSetting(key=k, value=v))
