
import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from services.gateway.app.core.database import AsyncSessionLocal
from services.gateway.app.core.budget_tracker import (
    BudgetExceededError,
    BudgetReservationError,
    reserve_budget,
    settle_budget,
    release_budget,
)
from services.gateway.app.models.team import (
    Team,
    BudgetReservation,
)


async def create_test_team(budget=100):
    team_id = str(uuid4())

    async with AsyncSessionLocal() as db:
        team = Team(
            id=team_id,
            name=f"budget-test-{team_id}",
            rpm_limit=60,
            budget_inr=budget,
            spent_inr=0,
            reserved_inr=0,
            blocked_topics=[],
            routing_policy="quality",
        )
        db.add(team)
        await db.commit()

    return team_id


async def cleanup_test_team(team_id):
    async with AsyncSessionLocal() as db:
        await db.execute(
            select(BudgetReservation).where(
                BudgetReservation.team_id == team_id
            )
        )

        reservations = (
            await db.scalars(
                select(BudgetReservation).where(
                    BudgetReservation.team_id == team_id
                )
            )
        ).all()

        for reservation in reservations:
            await db.delete(reservation)

        team = await db.get(Team, team_id)

        if team:
            await db.delete(team)

        await db.commit()


@pytest.mark.asyncio
async def test_reserve_and_settle_budget():
    team_id = await create_test_team()

    try:
        reservation_id = await reserve_budget(
            team_id,
            Decimal("20"),
        )

        await settle_budget(
            reservation_id,
            Decimal("12.50"),
        )

        async with AsyncSessionLocal() as db:
            team = await db.get(Team, team_id)

            assert Decimal(str(team.spent_inr)) == Decimal("12.5")
            assert Decimal(str(team.reserved_inr)) == Decimal("0")

    finally:
        await cleanup_test_team(team_id)


@pytest.mark.asyncio
async def test_release_budget():
    team_id = await create_test_team()

    try:
        reservation_id = await reserve_budget(
            team_id,
            Decimal("30"),
        )

        await release_budget(reservation_id)

        async with AsyncSessionLocal() as db:
            team = await db.get(Team, team_id)

            assert Decimal(str(team.spent_inr)) == Decimal("0")
            assert Decimal(str(team.reserved_inr)) == Decimal("0")

    finally:
        await cleanup_test_team(team_id)


@pytest.mark.asyncio
async def test_rejects_reservation_over_budget():
    team_id = await create_test_team(budget=10)

    try:
        with pytest.raises(BudgetExceededError):
            await reserve_budget(
                team_id,
                Decimal("11"),
            )

        async with AsyncSessionLocal() as db:
            team = await db.get(Team, team_id)

            assert team.reserved_inr == 0
            assert team.spent_inr == 0

    finally:
        await cleanup_test_team(team_id)


@pytest.mark.asyncio
async def test_concurrent_reservations_cannot_overspend():
    team_id = await create_test_team(budget=10)

    try:
        async def attempt_reservation():
            try:
                return await reserve_budget(
                    team_id,
                    Decimal("7"),
                )
            except BudgetExceededError:
                return None

        results = await asyncio.gather(
            attempt_reservation(),
            attempt_reservation(),
        )

        successful_reservations = [
            item for item in results if item is not None
        ]

        assert len(successful_reservations) == 1

        async with AsyncSessionLocal() as db:
            team = await db.get(Team, team_id)

            assert Decimal(str(team.reserved_inr)) == Decimal("7")
            assert Decimal(str(team.spent_inr)) == Decimal("0")

    finally:
        await cleanup_test_team(team_id)


@pytest.mark.asyncio
async def test_reservation_cannot_be_processed_twice():
    team_id = await create_test_team()

    try:
        reservation_id = await reserve_budget(
            team_id,
            Decimal("10"),
        )

        await release_budget(reservation_id)

        with pytest.raises(BudgetReservationError):
            await release_budget(reservation_id)

    finally:
        await cleanup_test_team(team_id)



@pytest.mark.asyncio
async def test_records_actual_cost_above_reservation():
    team_id = await create_test_team()

    try:
        reservation_id = await reserve_budget(
            team_id,
            Decimal("10"),
        )

        new_spend = await settle_budget(
            reservation_id,
            Decimal("15"),
        )

        assert new_spend == Decimal("15")

        async with AsyncSessionLocal() as db:
            team = await db.get(Team, team_id)
            reservation = await db.get(
                BudgetReservation,
                reservation_id,
            )

            assert team.spent_inr == 15.0
            assert team.reserved_inr == 0.0
            assert reservation.status == "settled_overage"

    finally:
        await cleanup_test_team(team_id)

