
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select, update

from services.gateway.app.core.database import AsyncSessionLocal
from services.gateway.app.models.team import Team, BudgetReservation


class BudgetExceededError(Exception):
    pass


class BudgetReservationError(Exception):
    pass


async def reserve_budget(
    team_id: str,
    amount_inr: Decimal,
) -> str:
    if amount_inr <= 0:
        raise ValueError("Reservation amount must be positive")

    reservation_id = str(uuid4())
    amount = float(amount_inr)

    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(
                update(Team)
                .where(
                    Team.id == team_id,
                    Team.spent_inr
                    + Team.reserved_inr
                    + amount
                    <= Team.budget_inr,
                )
                .values(
                    reserved_inr=Team.reserved_inr + amount
                )
                .returning(Team.id)
            )

            if result.scalar_one_or_none() is None:
                exists = await db.scalar(
                    select(Team.id).where(Team.id == team_id)
                )

                await db.rollback()

                if exists is None:
                    raise ValueError("Team not found")

                raise BudgetExceededError("Team budget exceeded")

            reservation = BudgetReservation(
                id=reservation_id,
                team_id=team_id,
                amount_inr=amount,
                status="reserved",
            )

            db.add(reservation)
            await db.commit()

            return reservation_id

        except Exception:
            await db.rollback()
            raise


async def settle_budget(
    reservation_id: str,
    actual_cost_inr: Decimal,
) -> Decimal:
    if actual_cost_inr < 0:
        raise ValueError("Actual cost cannot be negative")

    actual_cost = Decimal(str(actual_cost_inr))

    async with AsyncSessionLocal() as db:
        try:
            # Claim the reservation exactly once.
            result = await db.execute(
                update(BudgetReservation)
                .where(
                    BudgetReservation.id == reservation_id,
                    BudgetReservation.status == "reserved",
                )
                .values(status="settling")
                .returning(
                    BudgetReservation.team_id,
                    BudgetReservation.amount_inr,
                )
            )

            reservation = result.one_or_none()

            if reservation is None:
                raise BudgetReservationError(
                    "Reservation not found or already processed"
                )

            team_id, reserved_amount = reservation

            reserved_cost = Decimal(str(reserved_amount))

            # Record the actual provider expense, even if it
            # exceeds the original reservation.
            result = await db.execute(
                update(Team)
                .where(Team.id == team_id)
                .values(
                    spent_inr=(
                        Team.spent_inr + float(actual_cost)
                    ),
                    reserved_inr=(
                        Team.reserved_inr - float(reserved_cost)
                    ),
                )
                .returning(Team.spent_inr)
            )

            new_spend = result.scalar_one_or_none()

            if new_spend is None:
                raise ValueError("Team not found")

            final_status = (
                "settled_overage"
                if actual_cost > reserved_cost
                else "settled"
            )

            await db.execute(
                update(BudgetReservation)
                .where(
                    BudgetReservation.id == reservation_id,
                    BudgetReservation.status == "settling",
                )
                .values(status=final_status)
            )

            await db.commit()

            return Decimal(str(new_spend))

        except Exception:
            await db.rollback()
            raise


async def release_budget(reservation_id: str) -> None:
    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(
                update(BudgetReservation)
                .where(
                    BudgetReservation.id == reservation_id,
                    BudgetReservation.status == "reserved",
                )
                .values(status="released")
                .returning(
                    BudgetReservation.team_id,
                    BudgetReservation.amount_inr,
                )
            )

            reservation = result.one_or_none()

            if reservation is None:
                raise BudgetReservationError(
                    "Reservation not found or already processed"
                )

            team_id, reserved_amount = reservation

            result = await db.execute(
                update(Team)
                .where(Team.id == team_id)
                .values(
                    reserved_inr=(
                        Team.reserved_inr - reserved_amount
                    )
                )
            )

            if result.rowcount != 1:
                raise ValueError("Team not found")

            await db.commit()

        except Exception:
            await db.rollback()
            raise
