import logging
import os
import sys
from datetime import datetime

# Ensure logs directory exists
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "rafiq.log")

class AgentFilter(logging.Filter):
    """Ensures 'agent' field exists in all log records."""
    def filter(self, record):
        if not hasattr(record, 'agent'):
            record.agent = "System"
        return True

class RafiqLogger:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RafiqLogger, cls).__new__(cls)
            cls._instance._setup()
        return cls._instance

    def _setup(self):
        self.logger = logging.getLogger("Rafiq")
        self.logger.setLevel(logging.DEBUG)
        
        # Prevent duplicate handlers
        if self.logger.handlers:
            return

        # Formatter: [Timestamp] [Level] [Agent] Message
        fmt = logging.Formatter('[%(asctime)s] [%(levelname)s] [%(agent)s] %(message)s', 
                                datefmt='%H:%M:%S')

        # Filter
        agent_filter = AgentFilter()

        # Console Handler
        console = logging.StreamHandler(sys.stdout)
        console.addFilter(agent_filter)
        console.setFormatter(fmt)
        console.setLevel(logging.INFO)
        self.logger.addHandler(console)

        # File Handler
        file_handler = logging.FileHandler(LOG_FILE, encoding='utf-8')
        file_handler.addFilter(agent_filter)
        file_handler.setFormatter(fmt)
        file_handler.setLevel(logging.DEBUG)
        self.logger.addHandler(file_handler)

    def log(self, agent_name, message, level="INFO"):
        level = level.upper()
        numeric_level = getattr(logging, level, logging.INFO)
        self.logger.log(numeric_level, message, extra={'agent': agent_name})

# Singleton helper
_rafiq_logger = RafiqLogger()

def log(agent_name, message, level="INFO"):
    _rafiq_logger.log(agent_name, message, level)
