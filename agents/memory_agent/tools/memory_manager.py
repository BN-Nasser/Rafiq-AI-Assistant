from agents.memory_agent.tools.memory_core_mixin import MemoryCoreMixin
from agents.memory_agent.tools.memory_storage_mixin import MemoryStorageMixin
from agents.memory_agent.tools.memory_buffer_mixin import MemoryBufferMixin
from agents.memory_agent.tools.memory_recall_mixin import MemoryRecallMixin
from agents.memory_agent.tools.memory_extraction_mixin import MemoryExtractionMixin
from agents.memory_agent.tools.memory_maintenance_mixin import MemoryMaintenanceMixin
from agents.memory_agent.tools.memory_types import MemoryContext, MODEL_CONTEXT_LIMITS


class MemoryManager(
    MemoryCoreMixin,
    MemoryStorageMixin,
    MemoryBufferMixin,
    MemoryRecallMixin,
    MemoryExtractionMixin,
    MemoryMaintenanceMixin,
):
    """Thin compatibility facade that composes the memory subsystems."""


__all__ = ["MemoryManager", "MemoryContext", "MODEL_CONTEXT_LIMITS"]
