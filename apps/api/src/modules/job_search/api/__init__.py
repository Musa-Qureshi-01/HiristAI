from fastapi import APIRouter

from . import admin_routes, candidate_routes, company_routes

router = APIRouter()
router.include_router(candidate_routes.router)
router.include_router(admin_routes.router)
router.include_router(company_routes.router)
