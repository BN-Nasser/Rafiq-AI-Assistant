
from fastapi import APIRouter
from .routes import file, email, memory, execution, integration, system, whatsapp, meeting, gamification
from .routes import webhooks, memory_graph, memory_maintenance

# Main Router
router = APIRouter()

# Include Sub-Routers (Modular Design)
router.include_router(file.router)
router.include_router(email.router)
router.include_router(memory.router)
router.include_router(memory_graph.router)
router.include_router(memory_maintenance.router)
router.include_router(execution.router)
router.include_router(integration.router)
router.include_router(system.router)
router.include_router(gamification.router)
router.include_router(whatsapp.router)
router.include_router(webhooks.router)
router.include_router(meeting.router)

# Note: The main FastAPI app in graph/main.py imports this 'router'
# and mounts it. All logic has been migrated to the services layer 
# and modular route files for better scalability and maintainability.
