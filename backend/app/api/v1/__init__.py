from fastapi import APIRouter

from app.api.v1 import auth, imports, organization, public, quality, results, surveys, universities, users

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(universities.router)
api_router.include_router(organization.router)
api_router.include_router(quality.router)
api_router.include_router(imports.router)
api_router.include_router(surveys.router)
api_router.include_router(results.router)
api_router.include_router(public.router)
