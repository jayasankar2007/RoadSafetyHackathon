
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.database.base import Base
from app.consultations.models import Consultation, OnCallRoster, RetainedWatch
from app.referrals.models import Referral
from app.notifications.models import Notification
from app.sync.models import SyncOperation
from app.audit.models import AuditLog

# Import all models so Alembic can discover their tables
from app.users.models import User, Role, UserRole
from app.organizations.models import (
    District,
    Hospital,
    HospitalMembership,
    DistrictMembership,
)

from app.clinical.models import (
    Patient,
    ClinicalCase,
    ClinicalObservation,
)

from app.decision_support.models import (
    DecisionRule,
    DecisionEvaluation,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option(
    "sqlalchemy.url",
    settings.database_url.render_as_string(hide_password=False).replace("%", "%%"),
)

target_metadata = Base.metadata


def run_migrations_offline():
    url = settings.database_url.render_as_string(hide_password=False)

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
