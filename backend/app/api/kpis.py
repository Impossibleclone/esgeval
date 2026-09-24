"""KPI registry metadata — used by the frontend and third-party integrators."""

from fastapi import APIRouter

from app.services.kpi_registry import public_kpi_list

router = APIRouter(tags=["kpis"])


@router.get("/kpis")
async def get_kpis():
    """The full E/S/G KPI registry (labels, units, pillars, weights)."""
    return {
        "count": len(public_kpi_list()),
        "pillar_weights": {"E": 0.40, "S": 0.30, "G": 0.30},
        "kpis": public_kpi_list(),
    }