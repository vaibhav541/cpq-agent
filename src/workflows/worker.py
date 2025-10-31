"""
Temporal worker for CPQ workflows.

Run this script to start a Temporal worker that can execute
the QuoteWorkflow and its activities.

Usage:
    python src/workflows/worker.py
"""
import asyncio
import logging
from temporalio.client import Client
from temporalio.worker import Worker

from src.workflows.quote_workflow import QuoteWorkflow
from src.workflows.activities import (
    collect_requirements_activity,
    select_config_activity,
    validate_activity,
    price_and_bom_activity,
    generate_canvas_activity,
    persist_activity
)


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    """
    Main worker function.
    
    Connects to Temporal server and starts a worker that
    can execute QuoteWorkflow and all its activities.
    """
    # Connect to Temporal server
    logger.info("Connecting to Temporal server at localhost:7233...")
    client = await Client.connect("localhost:7233")
    
    logger.info("Starting CPQ worker...")
    
    # Create worker
    worker = Worker(
        client,
        task_queue="cpq-agents",
        workflows=[QuoteWorkflow],
        activities=[
            collect_requirements_activity,
            select_config_activity,
            validate_activity,
            price_and_bom_activity,
            generate_canvas_activity,
            persist_activity
        ]
    )
    
    logger.info("Worker started and listening on task queue 'cpq-agents'")
    logger.info("Press Ctrl+C to stop the worker")
    
    # Run worker
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
