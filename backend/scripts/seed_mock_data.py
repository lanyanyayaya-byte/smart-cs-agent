from __future__ import annotations

import asyncio
from app.database import AsyncSessionLocal, init_db
from app.services.seed import seed_database_if_empty


async def _main() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        seeded = await seed_database_if_empty(db)
        print("Seed completed (newly seeded):" if seeded else "Database already seeded.")


if __name__ == "__main__":
    asyncio.run(_main())
